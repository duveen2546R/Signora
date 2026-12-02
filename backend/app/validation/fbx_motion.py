"""Read canonical upper-body joints from audited FBX skeleton layouts."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import os
import subprocess
import sys
import tempfile

import numpy as np

from .mixed_effects import ValidationError

JOINTS = (
    "left_shoulder",
    "right_shoulder",
    "left_hip",
    "right_hip",
    "left_wrist",
    "right_wrist",
)
CASE_JOINTS = (*JOINTS, "left_elbow", "right_elbow", "left_index", "right_index")
HAND_BONES = tuple(
    f"{side}Hand{finger}{joint}"
    for side in ("Left", "Right")
    for finger in ("Thumb", "Index", "Middle", "Ring", "Pinky")
    for joint in range(1, 5)
)
EXTRA_BONES = ("Neck", "Head", "HeadTop_End", *HAND_BONES)
BASE = {
    "left_shoulder": "LeftArm",
    "right_shoulder": "RightArm",
    "left_wrist": "LeftHand",
    "right_wrist": "RightHand",
}
PROFILES = {
    # Audited action.fbx: 30 FPS, mixamorig namespace, LeftUpLeg/RightUpLeg hips.
    "mixamo_30": (30.0, {**BASE, "left_hip": "LeftUpLeg", "right_hip": "RightUpLeg"}),
    "rokoko_mixamo_60": (
        60.0,
        {**BASE, "left_hip": "LeftUpLeg", "right_hip": "RightUpLeg"},
    ),
    "newton_30": (30.0, {**BASE, "left_hip": "LeftThigh", "right_hip": "RightThigh"}),
    "blender_25": (25.0, {**BASE, "left_hip": "LeftUpLeg", "right_hip": "RightUpLeg"}),
}


@dataclass(frozen=True)
class Motion:
    path: Path
    profile: str
    fps: float
    times: np.ndarray
    joints: np.ndarray  # (frames, six joints, xyz), left-handed Y-up, metres
    extras: np.ndarray | None = None  # optional audited nodes; missing nodes are NaN
    hand_point: str = "index_mcp"  # what the *_index columns hold; see knuckle_centre()


KNUCKLE_FINGERS = ("Index", "Middle", "Ring", "Pinky")


def knuckle_centre(motion: Motion) -> Motion:
    """Replace each *_index column with the mean of the index-to-pinky MCP joints.

    The single-take wrist angle needs a hand direction. One knuckle 3-4 cm from the wrist turns a
    few pixels of keypoint error into degrees; the four-knuckle centroid averages that noise and
    is defined identically on the video side (video_replicates.KNUCKLES). Needs include_extras.
    """
    if motion.hand_point == "knuckle_centre":
        return motion
    if motion.extras is None or motion.joints.shape[1] != len(CASE_JOINTS):
        raise ValidationError(f"{motion.path.name}: load with include_extras=True for the knuckle centre.")
    joints = motion.joints.copy()
    for side in ("Left", "Right"):
        columns = [EXTRA_BONES.index(f"{side}Hand{finger}1") for finger in KNUCKLE_FINGERS]
        points = motion.extras[:, columns]
        if not np.isfinite(points).all():
            raise ValidationError(f"{motion.path.name}: {side.lower()} finger knuckle bones are missing.")
        joints[:, CASE_JOINTS.index(f"{side.lower()}_index")] = points.mean(axis=1)
    return replace(motion, joints=joints, hand_point="knuckle_centre")


def mcp_points(motion: Motion) -> np.ndarray:
    """(frames, 4, 3) index and pinky MCPs per side, in orientation.MCP_JOINTS order.

    The palm frame needs the knuckle line, which the knuckle centre averages away.
    """
    if motion.extras is None:
        raise ValidationError(f"{motion.path.name}: load with include_extras=True for the hand MCPs.")
    columns = [EXTRA_BONES.index(f"{side}Hand{finger}1") for side in ("Left", "Right") for finger in ("Index", "Pinky")]
    return motion.extras[:, columns]


def finger_points(motion: Motion, side: str) -> np.ndarray:
    """(frames, 21, 3) one hand in the COCO-WholeBody hand layout (fingers.py).

    The wrist is the hand bone; each finger is its four Mixamo bones from base to end (thumb CMC,
    MCP, IP, tip; other fingers MCP, PIP, DIP, tip), the same order the hand keypoint model uses.
    """
    if motion.extras is None:
        raise ValidationError(f"{motion.path.name}: load with include_extras=True for the fingers.")
    prefix = f"{side.title()}Hand"
    columns = [EXTRA_BONES.index(f"{prefix}{finger}{joint}") for finger in ("Thumb", "Index", "Middle", "Ring", "Pinky")
               for joint in range(1, 5)]
    wrist = motion.joints[:, CASE_JOINTS.index(f"{side}_wrist")][:, None]
    points = np.concatenate([wrist, motion.extras[:, columns]], axis=1)
    if not np.isfinite(points).all():
        raise ValidationError(f"{motion.path.name}: {side} finger bones are missing.")
    return points


def _clean(name: str) -> str:
    return name.rsplit("|", 1)[-1].rsplit(":", 1)[-1]


def load_motion(
    path: str | Path, *, include_elbows: bool = False, include_extras: bool = False
) -> Motion:
    """Copy native data in an isolated process (ufbx 0.0.5 has owner-lifetime faults).

    The worker retains native owners until its arrays are flushed, then exits without
    running faulty wrapper destructors. Native failures become ordinary validation errors.
    """
    path = Path(path).resolve()
    with tempfile.TemporaryDirectory(prefix="signsure-fbx-") as directory:
        output = Path(directory) / "motion.npz"
        environment = os.environ.copy()
        root = str(Path(__file__).resolve().parents[2])
        environment["PYTHONPATH"] = (
            root + os.pathsep + environment.get("PYTHONPATH", "")
        )
        try:
            process = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "app.validation.fbx_worker",
                    str(path),
                    str(output),
                    "extras"
                    if include_extras
                    else "elbows"
                    if include_elbows
                    else "legacy",
                ],
                capture_output=True,
                text=True,
                env=environment,
                timeout=180,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValidationError(
                f"{path.name}: FBX sampling exceeded 180 seconds."
            ) from exc
        if process.returncode or not output.is_file():
            raise ValidationError(
                f"{path.name}: FBX worker failed ({process.returncode}): {process.stderr.strip()[-2000:]}"
            )
        with np.load(output, allow_pickle=False) as data:
            return Motion(
                path,
                str(data["profile"]),
                float(data["fps"]),
                data["times"].copy(),
                data["joints"].copy(),
                data["extras"].copy() if "extras" in data else None,
            )


_NATIVE_OWNERS = []  # Worker only: retain wrapper parents through os._exit().


def _load_native(
    path: str | Path, *, include_elbows: bool = False, include_extras: bool = False
) -> Motion:
    try:
        import ufbx
    except ImportError as exc:
        raise ValidationError(
            "Install backend requirements for FBX validation."
        ) from exc
    path = Path(path)
    try:
        scene = ufbx.load_file(
            str(path),
            target_axes=ufbx.axes_left_handed_y_up,
            target_unit_meters=1.0,
            space_conversion=ufbx.SpaceConversion.TRANSFORM_ROOT,
            ignore_embedded=True,
            load_external_files=False,
        )
    except Exception as exc:
        raise ValidationError(f"Cannot parse {path.name}: {exc}") from exc
    include_elbows = include_elbows or include_extras
    fps = float(scene.settings.frames_per_second)
    native = scene.nodes
    nodes = [native[index] for index in range(len(native))]
    _NATIVE_OWNERS.extend((scene, native, nodes))
    indices: dict[str, list[int]] = {}
    for index, node in enumerate(nodes):
        indices.setdefault(_clean(node.name), []).append(index)
    matches = [
        (name, mapping)
        for name, (expected_fps, mapping) in PROFILES.items()
        if abs(fps - expected_fps) < 0.01
        and all(len(indices.get(bone, [])) == 1 for bone in mapping.values())
    ]
    if len(matches) != 1:
        raise ValidationError(
            f"{path.name}: unsupported or ambiguous skeleton at {fps:g} FPS. "
            "Use an audited profile for this exact export."
        )
    profile, mapping = matches[0]
    if include_elbows:
        mapping = {
            **mapping,
            "left_elbow": "LeftForeArm",
            "right_elbow": "RightForeArm",
        }
        if any(len(indices.get(bone, [])) != 1 for bone in mapping.values()):
            raise ValidationError(f"{path.name}: missing or ambiguous elbow bones.")
        mapping = {**mapping, "left_index": "LeftHandIndex1", "right_index": "RightHandIndex1"}
    stacks = scene.anim_stacks
    if len(stacks) != 1:
        raise ValidationError(f"{path.name}: exactly one animation stack is required.")
    stack = stacks[0]
    animation = stack.anim
    _NATIVE_OWNERS.extend((stacks, stack, animation))
    duration = float(stack.time_end - stack.time_begin)
    if not np.isfinite(duration) or duration <= 0:
        raise ValidationError(f"{path.name}: empty or invalid animation duration.")
    times = np.arange(int(round(duration * fps)) + 1, dtype=float) / fps
    # Do not sample beyond the declared FBX take endpoint due to rounding.
    times = times[times <= duration + 1e-6]
    times = np.minimum(times, duration)
    joints = CASE_JOINTS if include_elbows else JOINTS
    result = np.full((len(times), len(joints), 3), np.nan, dtype=float)
    # Fingerless exports can still support body scoring; their palm and hand
    # domains remain inconclusive rather than rejecting the entire recording.
    indexes = [
        indices[mapping[key]][0] if len(indices.get(mapping[key], [])) == 1 else None
        for key in joints
    ]
    extra_indexes = (
        [
            indices[name][0] if len(indices.get(name, [])) == 1 else None
            for name in EXTRA_BONES
        ]
        if include_extras
        else []
    )
    extras = np.full((len(times), len(extra_indexes), 3), np.nan)
    for frame, time in enumerate(times):
        evaluated = ufbx.evaluate_scene(
            scene, animation, float(stack.time_begin + time)
        )
        evaluated_list = evaluated.nodes
        sampled_nodes = [evaluated_list[index] if index is not None else None for index in indexes]
        matrices = [node.node_to_world if node is not None else None for node in sampled_nodes]
        points = [matrix.c3 if matrix is not None else None for matrix in matrices]
        _NATIVE_OWNERS.extend(
            (evaluated, evaluated_list, sampled_nodes, matrices, points)
        )
        for joint, index in enumerate(indexes):
            point = points[joint]
            if point is None:
                continue
            result[frame, joint] = (point.x, point.y, point.z)
        for joint, index in enumerate(extra_indexes):
            if index is not None:
                node = evaluated_list[index]
                matrix = node.node_to_world
                point = matrix.c3
                _NATIVE_OWNERS.extend((node, matrix, point))
                extras[frame, joint] = (point.x, point.y, point.z)
    if not np.isfinite(result[:, :8 if include_elbows else 6]).all():
        raise ValidationError(f"{path.name}: joint positions contain invalid values.")

    # Auto-align the skeleton to face +Z (camera) based on the median shoulder vector.
    shoulder_vecs = result[:, 0] - result[:, 1]
    median_vec = np.median(shoulder_vecs, axis=0)
    theta = np.arctan2(median_vec[2], median_vec[0])


    if abs(theta) > 1e-3:
        c, s = np.cos(theta), np.sin(theta)
        ry = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
        result = result @ ry.T
        if include_extras:
            valid_mask = np.isfinite(extras).all(axis=2)
            extras[valid_mask] = extras[valid_mask] @ ry.T
    shoulder = np.linalg.norm(result[:, 0] - result[:, 1], axis=1)
    if np.median(shoulder) < 0.05 or np.median(shoulder) > 1.5:
        raise ValidationError(
            f"{path.name}: shoulder width is implausible after metre conversion."
        )
    return Motion(path, profile, fps, times, result, extras if include_extras else None)
