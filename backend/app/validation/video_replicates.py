"""Whole-body keypoints in pixels with test-time-augmented replicates, for the two-view protocol.

The person detector runs once per frame. RTMW then runs on the original crop and on augmented
crops (mirrored image, rescaled and shifted boxes); each augmentation yields one replicate track.
Their spread measures how much the detector's answer depends on incidental input changes while
the signer moves. That is a lower bound on detector noise, which is how the protocol uses it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from .fbx_motion import CASE_JOINTS
from .mixed_effects import ValidationError
from .multiview import View
from .fingers import FINGER_JOINTS
from .orientation import ORIENTATION_JOINTS
from .trials import sha256


def save_cache(path: Path, **arrays) -> None:
    """Write an .npz cache atomically: jobs share one cache folder, so a reader must never see a
    half-written file, and two jobs saving the same video both leave a complete one."""
    import os
    import tempfile

    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as stream:
            np.savez_compressed(stream, **arrays)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def find_cache(cache_dir: str | Path | None, stem: str, suffix: str) -> Path | None:
    """The cache file for `suffix` (content-hash key + extension), whatever the video was called.

    The key already identifies the video's bytes, so a copy uploaded under another name reuses it.
    """
    if not cache_dir:
        return None
    exact = Path(cache_dir) / f"{stem}.{suffix}"
    if exact.is_file():
        return exact
    named = sorted(Path(cache_dir).glob(f"*.{suffix}"))
    return named[0] if named else exact

# COCO-WholeBody indices. The *_index joint is the centroid of the index, middle, ring and pinky
# MCPs (left hand 91 + 5/9/13/17, right 112 + ...), matching fbx_motion.knuckle_centre: averaging
# four knuckles steadies the short wrist-to-hand segment the wrist angle depends on.
KNUCKLES = {"left_index": (96, 100, 104, 108), "right_index": (117, 121, 125, 129)}
WHOLEBODY = {
    "left_shoulder": (5,), "right_shoulder": (6,), "left_elbow": (7,), "right_elbow": (8,),
    "left_wrist": (9,), "right_wrist": (10,), "left_hip": (11,), "right_hip": (12,),
    **KNUCKLES,
    # Single MCPs for the palm frame of the SO(3) orientation measures (orientation.py).
    "left_index_mcp": (96,), "left_pinky_mcp": (108,), "right_index_mcp": (117,), "right_pinky_mcp": (129,),
}
MIRROR = {name: name.replace("left", "@").replace("right", "left").replace("@", "right") for name in WHOLEBODY}
# (mirror, box scale, horizontal shift as a fraction of box width). The first entry is the
# primary measurement; the rest are replicates.
AUGMENTATIONS = (
    (False, 1.00, 0.00),
    (True, 1.00, 0.00),
    (False, 0.92, 0.00),
    (False, 1.08, 0.00),
    (False, 1.00, -0.04),
    (False, 1.00, 0.04),
)
CACHE_VERSION = 4  # 2: knuckle centre instead of the index MCP; 3: + index/pinky MCPs; 4: + hand crops
# Fingers come from a dedicated hand model on a crop around each hand: RTMW sees the whole body at
# 384x288, where a hand is a few dozen pixels and finger keypoints are far noisier.
HAND_MODEL = (
    "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/"
    "rtmpose-m_simcc-hand5_pt-aic-coco_210e-256x256-74fb594_20230320.zip"
)
HAND_START = {"left": 91, "right": 112}  # first COCO-WholeBody index of each hand's 21 points
HAND_BOX_EXPAND = 1.6  # crop side as a multiple of the RTMW hand box, so spread fingers stay inside
MIN_HAND_BOX_PX = 48.0
ALL_JOINTS = (*ORIENTATION_JOINTS, *FINGER_JOINTS)
assert len(set(ALL_JOINTS)) == len(ALL_JOINTS), "joint names must be unique"


def _box(box: np.ndarray, scale: float, shift: float, width: int, height: int) -> np.ndarray:
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2 + shift * (x1 - x0), (y0 + y1) / 2
    hw, hh = scale * (x1 - x0) / 2, scale * (y1 - y0) / 2
    return np.array([max(0, cx - hw), max(0, cy - hh), min(width, cx + hw), min(height, cy + hh)])


def _hand_box(hand_xy: np.ndarray, scale: float, shift: float, width: int, height: int) -> np.ndarray | None:
    """Square crop around one hand from RTMW's 21 points, jittered like the body box; None if unusable."""
    inside = np.isfinite(hand_xy).all(1) & (hand_xy[:, 0] >= 0) & (hand_xy[:, 0] <= width) & (hand_xy[:, 1] >= 0) & (hand_xy[:, 1] <= height)
    if inside.sum() < 10:
        return None
    x0, y0 = hand_xy[inside].min(0)
    x1, y1 = hand_xy[inside].max(0)
    side = max(HAND_BOX_EXPAND * max(x1 - x0, y1 - y0), MIN_HAND_BOX_PX) * scale
    cx, cy = (x0 + x1) / 2 + shift * side, (y0 + y1) / 2
    box = np.array([max(0, cx - side / 2), max(0, cy - side / 2), min(width, cx + side / 2), min(height, cy + side / 2)])
    return box if min(box[2] - box[0], box[3] - box[1]) >= MIN_HAND_BOX_PX / 2 else None


def _hand_estimator():
    from rtmlib import RTMPose

    try:
        return RTMPose(HAND_MODEL, model_input_size=(256, 256), backend="onnxruntime", device="cpu")
    except Exception as exc:  # model download or ONNX failure
        raise ValidationError(f"The RTMPose hand model could not load: {exc}") from exc


def _estimator():
    try:
        from rtmlib import Wholebody
    except ImportError as exc:
        raise ValidationError(
            "Video extraction requires rtmlib and onnxruntime (requirements-validation-video.txt)."
        ) from exc
    try:
        return Wholebody(mode="performance", to_openpose=False, backend="onnxruntime", device="cpu")
    except Exception as exc:  # model download or ONNX failure
        raise ValidationError(f"RTMW models could not load: {exc}") from exc


def extract_replicated_views(
    video: str | Path,
    *,
    replicates: int = len(AUGMENTATIONS) - 1,
    cache_dir: str | Path | None = None,
    progress=None,
) -> tuple[View, tuple[View, ...], dict]:
    """Primary View, replicate Views and video metadata, all in pixels on the decoder clock."""
    import cv2

    video = Path(video)
    if not video.is_file():
        raise ValidationError(f"{video} does not exist.")
    augmentations = AUGMENTATIONS[: replicates + 1]
    digest = sha256(video)
    key = hashlib.sha256(json.dumps([CACHE_VERSION, digest, augmentations]).encode()).hexdigest()[:16]
    cache = find_cache(cache_dir, video.stem, f"{key}.npz")
    if cache and cache.is_file():
        data = np.load(cache, allow_pickle=False)
        return _views(data["times"], data["uv"], data["confidence"], tuple(data["size"]), json.loads(str(data["meta"])))

    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise ValidationError(f"Could not decode {video.name}.")
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if not np.isfinite(fps) or fps <= 0 or width <= 0 or height <= 0:
        capture.release()
        raise ValidationError(f"{video.name}: invalid frame rate or size.")
    model = _estimator()
    hand_model = _hand_estimator()
    names = ALL_JOINTS
    body = len(ORIENTATION_JOINTS)
    times, uv, confidence = [], [], []
    previous = -1.0
    try:
        frame_index = 0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            clock = float(capture.get(cv2.CAP_PROP_POS_MSEC)) / 1000.0
            if not np.isfinite(clock) or clock <= previous:
                clock = frame_index / fps
            previous = clock
            times.append(clock)
            points = np.full((len(augmentations), len(names), 2), np.nan)
            scores = np.zeros((len(augmentations), len(names)))
            boxes = np.asarray(model.det_model(frame), dtype=float).reshape(-1, 4)
            if len(boxes):
                # The signer is the largest detected person.
                box = boxes[np.argmax((boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1]))]
                mirrored = frame[:, ::-1]
                for a, (mirror, scale, shift) in enumerate(augmentations):
                    if mirror:
                        flipped = np.array([width - box[2], box[1], width - box[0], box[3]])
                        kp, sc = model.pose_model(np.ascontiguousarray(mirrored), bboxes=[_box(flipped, scale, shift, width, height)])
                        kp = kp[0].copy()
                        kp[:, 0] = width - kp[:, 0]
                        lookup = {name: WHOLEBODY[MIRROR[name]] for name in ORIENTATION_JOINTS}
                    else:
                        kp, sc = model.pose_model(frame, bboxes=[_box(box, scale, shift, width, height)])
                        kp = kp[0]
                        lookup = WHOLEBODY
                    for position, side in enumerate(("left", "right")):
                        # In the mirrored image RTMW labels the signer's right hand as its left.
                        start = HAND_START[("right", "left")[position] if mirror else side]
                        hand_box = _hand_box(kp[start : start + 21], scale, shift, width, height)
                        if hand_box is None:
                            continue
                        if mirror:
                            flipped_hand = np.array([width - hand_box[2], hand_box[1], width - hand_box[0], hand_box[3]])
                            hk, hs = hand_model(np.ascontiguousarray(mirrored), bboxes=[flipped_hand])
                            hk = hk[0].copy()
                            hk[:, 0] = width - hk[:, 0]
                        else:
                            hk, hs = hand_model(frame, bboxes=[hand_box])
                            hk = hk[0]
                        inside = (hk[:, 0] >= 0) & (hk[:, 0] <= width) & (hk[:, 1] >= 0) & (hk[:, 1] <= height)
                        columns = slice(body + 21 * position, body + 21 * (position + 1))
                        points[a, columns] = np.where(inside[:, None], hk, np.nan)
                        scores[a, columns] = np.where(inside, np.clip(hs[0], 0, 1), 0.0)
                    for j, name in enumerate(ORIENTATION_JOINTS):
                        ids = list(lookup[name])
                        xy = kp[ids]
                        inside = (xy[:, 0] >= 0) & (xy[:, 0] <= width) & (xy[:, 1] >= 0) & (xy[:, 1] <= height)
                        if np.isfinite(xy).all() and inside.all():
                            points[a, j] = xy.mean(axis=0)
                            scores[a, j] = float(np.clip(np.mean(sc[0][ids]), 0, 1))
            uv.append(points)
            confidence.append(scores)
            frame_index += 1
            if progress and frame_index % 10 == 0:
                progress(frame_index, total)
    finally:
        capture.release()
    if len(times) < 10:
        raise ValidationError(f"{video.name}: fewer than ten frames decoded.")
    times = np.array(times)
    uv = np.stack(uv, axis=1)  # augmentations x frames x joints x 2
    confidence = np.stack(confidence, axis=1)
    meta = {
        "video": video.name, "video_sha256": digest, "frame_rate": fps, "frames": int(len(times)),
        "width": width, "height": height, "pose_model": "rtmlib RTMW (performance)",
        "augmentations": [list(a) for a in augmentations], "joint_names": list(names),
        "hand_point": "knuckle_centre", "hand_model": "rtmlib RTMPose-m hand5 256x256 on hand crops",
    }
    if cache:
        save_cache(cache, times=times, uv=uv, confidence=confidence, size=np.array([width, height]), meta=json.dumps(meta))
    return _views(times, uv, confidence, (width, height), meta)


def _views(times, uv, confidence, size, meta):
    # Detector score is not on the 0-1 confidence scale the triangulation gates use; RTMW
    # SimCC scores for visible joints sit around 0.3-1.0, so rescale by a robust maximum.
    # Scaled on the core joints only, so adding joints never changes their confidences.
    core = confidence[0][:, : len(CASE_JOINTS)]
    scale = max(float(np.nanpercentile(core[core > 0], 95)) if (core > 0).any() else 1.0, 1e-6)
    normalised = np.clip(confidence / scale, 0, 1)
    # The hand model's scores have their own scale, so finger columns are normalised on their own.
    body = len(ORIENTATION_JOINTS)
    if confidence.shape[-1] > body:
        hands = confidence[0][:, body:]
        hand_scale = max(float(np.nanpercentile(hands[hands > 0], 95)) if (hands > 0).any() else 1.0, 1e-6)
        normalised[..., body:] = np.clip(confidence[..., body:] / hand_scale, 0, 1)
    views = [View(times, uv[a], normalised[a], tuple(int(v) for v in size)) for a in range(len(uv))]
    return views[0], tuple(views[1:]), meta
