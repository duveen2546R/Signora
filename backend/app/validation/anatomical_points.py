"""Anatomical elbow centre from SynthPose, for the signing arm.

RTMW's elbow keypoint sits away from the joint centre, and the offset is positional, so its angle
error changes with arm posture and the pre-sign-hold angle offset cannot remove it. SynthPose
(ViTPose-H fine-tuned on synthetic anatomical markers; OpenCapBench, WACV 2025) predicts the
lateral and medial epicondyles; their midpoint is the biomechanical elbow centre. On sign 2 it cut
the right elbow's hold offset from 29 to 17 deg and its RMS from 12.0 to 8.9 deg (exploratory).

Only the signing arm's elbow is replaced: the other arm hangs beside the body, hidden from the side
phone, where SynthPose's guesses failed the hold coverage; its wrist styloids did not triangulate
consistently across the two phones (0% of sign frames passed), so the wrist stays RTMW.
Same person box (YOLOX) and the same six test-time augmentations as video_replicates; cached per
video hash next to the RTMW cache.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from .mixed_effects import ValidationError
from .multiview import View
from .trials import sha256
from .video_replicates import ALL_JOINTS, AUGMENTATIONS, _box, _estimator

MODEL = "yonigozlan/synthpose-vitpose-huge-hf"
CACHE_VERSION = 1
MARKERS = ("lelbow", "melbow")  # lateral, medial epicondyle


def _extract(video: Path, augmentations, progress=None) -> tuple[np.ndarray, np.ndarray]:
    """(augmentations, frames, sides, markers, 2) pixels and (..., sides, markers) scores."""
    import cv2
    import torch

    try:
        from transformers import AutoProcessor, VitPoseForPoseEstimation
    except ImportError as exc:
        raise ValidationError("The SynthPose elbow needs transformers with ViTPose support.") from exc
    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
    processor = AutoProcessor.from_pretrained(MODEL)
    model = VitPoseForPoseEstimation.from_pretrained(MODEL).to(device).eval()
    labels = [model.config.id2label[i] for i in range(len(model.config.id2label))]
    index = {(side, marker): labels.index(f"{side[0]}_{marker}") for side in ("left", "right") for marker in MARKERS}
    detector = _estimator()
    capture = cv2.VideoCapture(str(video))
    width, height = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    points, scores = [], []
    frame_index = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        p = np.full((len(augmentations), 2, len(MARKERS), 2), np.nan)
        s = np.zeros((len(augmentations), 2, len(MARKERS)))
        boxes = np.asarray(detector.det_model(frame), dtype=float).reshape(-1, 4)
        if len(boxes):
            box = boxes[np.argmax((boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1]))]
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            groups = {False: [], True: []}
            for a, (mirror, scale, shift) in enumerate(augmentations):
                source = np.array([width - box[2], box[1], width - box[0], box[3]]) if mirror else box
                x0, y0, x1, y1 = _box(source, scale, shift, width, height)
                groups[mirror].append((a, [x0, y0, x1 - x0, y1 - y0]))
            for mirror, group in groups.items():
                if not group:
                    continue
                image = np.ascontiguousarray(rgb[:, ::-1]) if mirror else rgb
                coco = [[b for _, b in group]]
                inputs = processor(image, boxes=coco, return_tensors="pt").to(device)
                with torch.no_grad():
                    outputs = model(**inputs)
                for (a, _), result in zip(group, processor.post_process_pose_estimation(outputs, boxes=coco)[0]):
                    kp, sc = result["keypoints"].cpu().numpy(), result["scores"].cpu().numpy()
                    for k, side in enumerate(("left", "right")):
                        for m, marker in enumerate(MARKERS):
                            # In the mirrored image the model sees the signer's right side as its left.
                            j = index[(("right", "left")[k] if mirror else side, marker)]
                            x, y = kp[j]
                            p[a, k, m] = (width - x, y) if mirror else (x, y)
                            s[a, k, m] = sc[j]
        points.append(p)
        scores.append(s)
        frame_index += 1
        if progress and frame_index % 30 == 0:
            progress(frame_index, total)
    capture.release()
    return np.stack(points, axis=1), np.stack(scores, axis=1)


def synthpose_elbows(video: str | Path, *, replicates: int, cache_dir: str | Path | None = None, progress=None) -> dict:
    """Elbow centres {"left"|"right": ((augmentations, frames, 2) pixels, (augmentations, frames) scores)}."""
    video = Path(video)
    augmentations = AUGMENTATIONS[: replicates + 1]
    key = hashlib.sha256(json.dumps([CACHE_VERSION, MODEL, sha256(video), augmentations]).encode()).hexdigest()[:16]
    cache = Path(cache_dir) / f"{video.stem}.synthpose.{key}.npz" if cache_dir else None
    if cache and cache.is_file():
        data = np.load(cache)
        points, scores = data["points"], data["scores"]
    else:
        points, scores = _extract(video, augmentations, progress)
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(cache, points=points, scores=scores)
    return {side: (points[:, :, k].mean(axis=2), scores[:, :, k].min(axis=2)) for k, side in enumerate(("left", "right"))}


def apply_elbow(primary: View, replicates: tuple[View, ...], elbows: dict, side: str) -> tuple[View, tuple[View, ...]]:
    """The views with `side`'s elbow moved to the SynthPose epicondyle midpoint.

    Scores are put on the view's own normalised confidence scale (95th percentile -> 1), like the
    RTMW columns, so the triangulation gates treat the new point alike.
    """
    j = ALL_JOINTS.index(f"{side}_elbow")
    points, scores = elbows[side]
    views = (primary, *replicates)
    if points.shape[1] != len(primary.times) or points.shape[0] < len(views):
        raise ValidationError("The SynthPose elbow does not match the RTMW frames; delete the pose cache and re-run.")
    reference = scores[0][scores[0] > 0]
    scale = float(np.nanpercentile(reference, 95)) if reference.size else 1.0
    out = []
    for a, view in enumerate(views):
        uv, confidence = view.uv.copy(), view.confidence.copy()
        uv[:, j] = points[a]
        confidence[:, j] = np.clip(np.nan_to_num(scores[a] / max(scale, 1e-6)), 0, 1)
        out.append(replace(view, uv=uv, confidence=confidence))
    return out[0], tuple(out[1:])
