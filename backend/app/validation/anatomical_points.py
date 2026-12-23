"""Anatomical elbow and shoulder centres from SynthPose.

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

Shoulders: RTMW's shoulder keypoint is the top of the shoulder, not the glenohumeral joint centre
the suit skeleton rotates about (sign 2: ~0.35 shoulder widths above it), so shoulder angles read
about half the real elevation and the error changes with arm height. SynthPose's acromion markers
(`lshoulder`, `rshoulder`) are a well-defined surface landmark; `shoulder_centres` then moves each
one down the trunk axis by a fixed share of the shoulder width, a regression-style joint-centre
offset of the kind used in clinical upper-limb models (e.g. Rab et al., Gait & Posture 2002). The
share is a provisional setting, not fitted to any take.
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
from .video_replicates import ALL_JOINTS, AUGMENTATIONS, _box, _estimator, find_cache, save_cache

MODEL = "yonigozlan/synthpose-vitpose-huge-hf"
CACHE_VERSION = 1
MARKERS = ("lelbow", "melbow")  # lateral, medial epicondyle
SHOULDER_MARKERS = ("shoulder",)  # acromion
SHOULDER_CACHE_VERSION = 1
SHOULDER_CENTRE_FRACTION = 0.17  # joint centre below the acromion, as a share of the shoulder width


def _elbow_label(side: str, marker: str) -> str:
    return f"{side[0]}_{marker}"


def _shoulder_label(side: str, marker: str) -> str:
    return f"{side[0]}{marker}"


def _extract(video: Path, augmentations, progress=None, markers=MARKERS, label=_elbow_label) -> tuple[np.ndarray, np.ndarray]:
    """(augmentations, frames, sides, markers, 2) pixels and (..., sides, markers) scores."""
    import cv2
    import torch

    try:
        from transformers import AutoProcessor, VitPoseForPoseEstimation
    except ImportError as exc:
        raise ValidationError("SynthPose needs transformers with ViTPose support.") from exc
    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
    processor = AutoProcessor.from_pretrained(MODEL)
    model = VitPoseForPoseEstimation.from_pretrained(MODEL).to(device).eval()
    labels = [model.config.id2label[i] for i in range(len(model.config.id2label))]
    index = {(side, marker): labels.index(label(side, marker)) for side in ("left", "right") for marker in markers}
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
        p = np.full((len(augmentations), 2, len(markers), 2), np.nan)
        s = np.zeros((len(augmentations), 2, len(markers)))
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
                        for m, marker in enumerate(markers):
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


ARM_MARKERS = (*MARKERS, *SHOULDER_MARKERS)  # one SynthPose pass returns every marker
ARMS_CACHE_VERSION = 1
_RECENT: dict[str, tuple[np.ndarray, np.ndarray]] = {}  # this process's last passes, when no cache folder is given


def _arm_label(side: str, marker: str) -> str:
    return _shoulder_label(side, marker) if marker in SHOULDER_MARKERS else _elbow_label(side, marker)


def _load(cache: Path | None):
    if cache and cache.is_file():
        data = np.load(cache)
        return data["points"], data["scores"]
    return None


def synthpose_arms(video: str | Path, *, replicates: int, cache_dir: str | Path | None = None, progress=None):
    """Epicondyles and acromion of both arms from ONE SynthPose pass.

    The model predicts all of its markers for every frame anyway; running it once per landmark
    doubled the slowest step (~35 min per sign on Apple MPS). Returns (augmentations, frames,
    sides, ARM_MARKERS, 2) pixels and (..., sides, markers) scores.
    """
    video = Path(video)
    augmentations = AUGMENTATIONS[: replicates + 1]
    digest = sha256(video)
    key = hashlib.sha256(json.dumps(["arms", ARMS_CACHE_VERSION, MODEL, digest, augmentations]).encode()).hexdigest()[:16]
    if key in _RECENT:
        return _RECENT[key]
    cache = find_cache(cache_dir, video.stem, f"synthpose-arms.{key}.npz")
    found = _load(cache)
    if found is None:
        found = _extract(video, augmentations, progress, ARM_MARKERS, _arm_label)
        if cache:
            save_cache(cache, points=found[0], scores=found[1])
    while len(_RECENT) >= 4:  # both views of a take and of its repetition
        _RECENT.pop(next(iter(_RECENT)))
    _RECENT[key] = found
    return found


def _legacy(video: Path, replicates: int, cache_dir, prefix: str, parts: list) -> tuple | None:
    """A cache written by the earlier one-landmark passes, so analysed videos are not re-run."""
    augmentations = AUGMENTATIONS[: replicates + 1]
    key = hashlib.sha256(json.dumps([*parts, MODEL, sha256(video), augmentations]).encode()).hexdigest()[:16]
    return _load(find_cache(cache_dir, video.stem, f"{prefix}.{key}.npz"))


def synthpose_elbows(video: str | Path, *, replicates: int, cache_dir: str | Path | None = None, progress=None) -> dict:
    """Elbow centres {"left"|"right": ((augmentations, frames, 2) pixels, (augmentations, frames) scores)}."""
    video = Path(video)
    old = _legacy(video, replicates, cache_dir, "synthpose", [CACHE_VERSION])
    if old is not None:
        points, scores = old
    else:
        points, scores = synthpose_arms(video, replicates=replicates, cache_dir=cache_dir, progress=progress)
        points, scores = points[:, :, :, : len(MARKERS)], scores[:, :, :, : len(MARKERS)]
    return {side: (points[:, :, k].mean(axis=2), scores[:, :, k].min(axis=2)) for k, side in enumerate(("left", "right"))}


def synthpose_shoulders(video: str | Path, *, replicates: int, cache_dir: str | Path | None = None, progress=None) -> dict:
    """Acromion markers {"left"|"right": ((augmentations, frames, 2) pixels, (augmentations, frames) scores)}."""
    video = Path(video)
    old = _legacy(video, replicates, cache_dir, "synthpose-shoulder", ["shoulder", SHOULDER_CACHE_VERSION])
    if old is not None:
        points, scores = old
        column = 0
    else:
        points, scores = synthpose_arms(video, replicates=replicates, cache_dir=cache_dir, progress=progress)
        column = ARM_MARKERS.index(SHOULDER_MARKERS[0])
    return {side: (points[:, :, k, column], scores[:, :, k, column]) for k, side in enumerate(("left", "right"))}


def _replace_column(primary: View, replicates: tuple[View, ...], joint: str, points: np.ndarray, scores: np.ndarray):
    """Views with one keypoint column replaced by SynthPose's.

    Scores are put on the view's own normalised confidence scale (95th percentile -> 1), like the
    RTMW columns, so the triangulation gates treat the new point alike.
    """
    j = ALL_JOINTS.index(joint)
    views = (primary, *replicates)
    if points.shape[1] != len(primary.times) or points.shape[0] < len(views):
        raise ValidationError("The SynthPose points do not match the RTMW frames; delete the pose cache and re-run.")
    reference = scores[0][scores[0] > 0]
    scale = float(np.nanpercentile(reference, 95)) if reference.size else 1.0
    out = []
    for a, view in enumerate(views):
        uv, confidence = view.uv.copy(), view.confidence.copy()
        uv[:, j] = points[a]
        confidence[:, j] = np.clip(np.nan_to_num(scores[a] / max(scale, 1e-6)), 0, 1)
        out.append(replace(view, uv=uv, confidence=confidence))
    return out[0], tuple(out[1:])


def apply_elbow(primary: View, replicates: tuple[View, ...], elbows: dict, side: str) -> tuple[View, tuple[View, ...]]:
    """The views with `side`'s elbow moved to the SynthPose epicondyle midpoint."""
    return _replace_column(primary, replicates, f"{side}_elbow", *elbows[side])


def apply_shoulders(primary: View, replicates: tuple[View, ...], shoulders: dict) -> tuple[View, tuple[View, ...]]:
    """The views with both shoulder keypoints moved to SynthPose's acromion markers.

    Both sides, because the trunk frame and every shoulder angle use the two shoulders together.
    The 3D joint-centre offset is applied after triangulation (`shoulder_centres`).
    """
    for side in ("left", "right"):
        primary, replicates = _replace_column(primary, replicates, f"{side}_shoulder", *shoulders[side])
    return primary, replicates


def shoulder_centres(xyz: np.ndarray, joints: tuple[str, ...], fraction: float = SHOULDER_CENTRE_FRACTION) -> np.ndarray:
    """(frames, joints, 3) with both acromion points moved down the trunk axis to the joint centres.

    Down = from the shoulder midpoint towards the hip midpoint, made perpendicular to the shoulder
    line; the distance is `fraction` of that frame's shoulder width, so it is scale-free and works
    in any frame or handedness. Both shoulders move alike, so the shoulder line (trunk twist) and
    shoulder width are unchanged.
    """
    out = xyz.copy()
    left, right = joints.index("left_shoulder"), joints.index("right_shoulder")
    across = xyz[:, right] - xyz[:, left]
    width = np.linalg.norm(across, axis=-1, keepdims=True)
    lateral = across / np.where(width > 0, width, np.nan)
    hips = (xyz[:, joints.index("left_hip")] + xyz[:, joints.index("right_hip")]) / 2
    down = hips - (xyz[:, left] + xyz[:, right]) / 2
    down = down - np.sum(down * lateral, axis=-1, keepdims=True) * lateral
    down = down / np.linalg.norm(down, axis=-1, keepdims=True)
    # A lost hip must not lose the shoulder too: the trunk barely turns between frames, so a frame
    # without hips takes the down direction of its neighbours (regression: on Three one video copy
    # lost a hip through the whole pre-sign hold, which emptied every shoulder angle of that copy).
    known = np.isfinite(down).all(axis=-1)
    if known.sum() >= 1 and not known.all():
        index = np.arange(len(down))
        for axis in range(down.shape[-1]):
            down[~known, axis] = np.interp(index[~known], index[known], down[known, axis])
        down = down / np.linalg.norm(down, axis=-1, keepdims=True)
    for column in (left, right):
        out[:, column] = xyz[:, column] + fraction * width * down
    return out
