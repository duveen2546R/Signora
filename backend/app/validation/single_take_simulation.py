"""Synthetic two-view recordings of a known FBX take, for checking the single-take protocol.

The "video truth" is the FBX skeleton plus a fixed joint-centre mismatch and an optional injected
elbow-flexion error. Two virtual phones film it at 0 deg and an oblique angle with their own clock
offsets, a misreported focal length, temporally correlated keypoint noise and dropouts. The same
phones can also film a noise recording (still hold, then slow movement) and pose-model replicates.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .angles3d import joint_angles
from .fbx_motion import CASE_JOINTS, Motion, finger_points, knuckle_centre, mcp_points
from .fingers import BASE, FINGER_JOINTS
from .conditional_equivalence import ar1_noise
from .multiview import Camera, View, intrinsics, lowpass, trim_glitches
from .orientation import ORIENTATION_JOINTS, segment_frames


@dataclass(frozen=True)
class Scenario:
    oblique_deg: float = 35.0
    distance_m: float = 3.0
    focal_px: float = 1500.0
    focal_error: float = 0.05  # metadata focal is off by this fraction
    size: tuple[int, int] = (1920, 1080)
    fps: float = 30.0
    second_view_delay_s: float = 0.137
    video_lead_s: float = 0.41  # phones start recording before the suit take
    noise_px: float = 3.0
    noise_ar: float = 0.7  # detector jitter is correlated frame to frame
    motion_noise_factor: float = 1.0  # detector noise while moving relative to holding still
    dropout: float = 0.02
    joint_offset_m: float = 0.01
    hold_s: float = 0.6
    replicate_noise_fraction: float = 0.5  # TTA jitter relative to detector noise
    finger_noise_px: float | None = None  # hand-crop finger points; None: same as noise_px


@dataclass(frozen=True)
class SimulatedTake:
    first: View
    second: View
    K1: np.ndarray
    K2: np.ndarray
    motion: Motion  # padded FBX
    truth: np.ndarray  # what the phones saw, on the FBX clock
    replicates: tuple[tuple[View, View], ...] = ()

    def true_difference(self, window: slice) -> dict[str, np.ndarray]:
        """Video-truth minus FBX angles, filtered exactly as the pipeline filters both."""
        video = joint_angles(lowpass(self.truth, self.motion.fps))
        fbx = joint_angles(lowpass(self.motion.joints, self.motion.fps))
        return {name: video[name][window] - fbx[name][window] for name in video}


def padded(motion: Motion, hold_s: float) -> Motion:
    """Rest-pose holds around the take, as a real recording would have.

    Export glitch frames at the ends are trimmed first, or the holds would trap them mid-take.
    """
    motion, _ = trim_glitches(knuckle_centre(motion))
    count = int(round(hold_s * motion.fps))

    def held(values):
        return np.concatenate([np.repeat(values[:1], count, 0), values, np.repeat(values[-1:], count, 0)])

    joints = held(motion.joints)
    extras = None if motion.extras is None else held(motion.extras)
    return replace(motion, joints=joints, extras=extras, times=np.arange(len(joints)) / motion.fps)


def look_at(eye: np.ndarray, target: np.ndarray, K: np.ndarray) -> Camera:
    forward = (target - eye) / np.linalg.norm(target - eye)
    right = np.cross(forward, [0.0, 1.0, 0.0])
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    R = np.stack([right, down, forward])
    return Camera(K, R, -R @ eye)


FULL_JOINTS = (*ORIENTATION_JOINTS, *FINGER_JOINTS)


def _hand_columns(xyz: np.ndarray, side: str) -> list[int]:
    """Knuckle centre plus, when present, the index and pinky MCPs and the 21 finger points."""
    columns = [CASE_JOINTS.index(f"{side}_index")]
    if xyz.shape[1] >= len(ORIENTATION_JOINTS):
        columns += [ORIENTATION_JOINTS.index(f"{side}_{name}_mcp") for name in ("index", "pinky")]
    if xyz.shape[1] == len(FULL_JOINTS):
        start = len(ORIENTATION_JOINTS) + 21 * ("left", "right").index(side)
        columns += list(range(start, start + 21))
    return columns


def inject_finger_curl(xyz: np.ndarray, side: str, finger: str, delta_deg: np.ndarray) -> np.ndarray:
    """Bend one finger further at its base joint by `delta_deg` (the points beyond it rotate about it).

    The rotation is in the plane of the metacarpal and the whole finger (MCP -> tip), so the
    finger's flexion (fingers.py) grows by exactly `delta_deg`. For the thumb the base joint is the
    MCP and its metacarpal runs from the CMC.
    """
    if xyz.shape[1] != len(FULL_JOINTS):
        raise ValueError("Finger errors need the finger points (simulate with finger_keypoints=True).")
    out = xyz.copy()
    start = len(ORIENTATION_JOINTS) + 21 * ("left", "right").index(side)
    base = start + BASE[finger] + (1 if finger == "thumb" else 0)
    before = start + BASE[finger] if finger == "thumb" else start  # thumb CMC, else the wrist
    tip = start + BASE[finger] + 3
    previous = np.array([1.0, 0.0, 0.0])
    for frame, angle in enumerate(np.broadcast_to(np.radians(delta_deg), len(xyz))):
        proximal = xyz[frame, base] - xyz[frame, before]
        distal = xyz[frame, tip] - xyz[frame, base]
        axis = np.cross(proximal, distal)
        if np.linalg.norm(axis) < 1e-6 * np.linalg.norm(proximal) * np.linalg.norm(distal):
            axis = previous  # a straight finger: keep the last bending plane
        axis = axis / np.linalg.norm(axis)
        previous = axis
        c, s = np.cos(angle), np.sin(angle)
        for joint in range(base + 1, tip + 1):
            v = xyz[frame, joint] - xyz[frame, base]
            out[frame, joint] = xyz[frame, base] + v * c + np.cross(axis, v) * s + axis * (axis @ v) * (1 - c)
    return out


def inject_flexion(xyz: np.ndarray, side: str, delta_deg: np.ndarray) -> np.ndarray:
    """Rotate the forearm (wrist and hand points) about the elbow so flexion grows by `delta_deg`."""
    out = xyz.copy()
    shoulder, elbow, wrist = (CASE_JOINTS.index(f"{side}_{joint}") for joint in ("shoulder", "elbow", "wrist"))
    previous = np.array([1.0, 0.0, 0.0])
    for frame, angle in enumerate(np.broadcast_to(np.radians(delta_deg), len(xyz))):
        upper = xyz[frame, elbow] - xyz[frame, shoulder]
        lower = xyz[frame, wrist] - xyz[frame, elbow]
        axis = np.cross(upper, lower)
        if np.linalg.norm(axis) < 1e-6 * np.linalg.norm(upper) * np.linalg.norm(lower):
            axis = previous
        axis = axis / np.linalg.norm(axis)
        previous = axis
        c, s = np.cos(angle), np.sin(angle)
        for joint in (wrist, *_hand_columns(xyz, side)):
            v = xyz[frame, joint] - xyz[frame, elbow]
            rotated = v * c + np.cross(axis, v) * s + axis * (axis @ v) * (1 - c)
            out[frame, joint] = xyz[frame, elbow] + rotated
    return out


def inject_hand_rotation(xyz: np.ndarray, side: str, rotvec_deg: np.ndarray) -> np.ndarray:
    """Rotate the hand points about the wrist by per-frame rotation vectors in the trunk frame.

    The axis is expressed in the body's own frame (lateral, up, anterior), so the same injection
    means the same anatomical error whatever the FBX's global orientation.
    """
    from scipy.spatial.transform import Rotation

    out = xyz.copy()
    wrist = CASE_JOINTS.index(f"{side}_wrist")
    trunk = segment_frames(xyz[:, : len(ORIENTATION_JOINTS)], ORIENTATION_JOINTS)["trunk"] if xyz.shape[1] >= len(ORIENTATION_JOINTS) else None
    if trunk is None:
        raise ValueError("Hand rotations need the hand MCPs (simulate with hand_keypoints=True).")
    vectors = np.broadcast_to(np.radians(rotvec_deg), (len(xyz), 3))
    for frame in range(len(xyz)):
        rotation = trunk[frame] @ Rotation.from_rotvec(vectors[frame]).as_matrix() @ trunk[frame].T
        for joint in _hand_columns(xyz, side):
            out[frame, joint] = xyz[frame, wrist] + rotation @ (xyz[frame, joint] - xyz[frame, wrist])
    return out


def time_warp(xyz: np.ndarray, times: np.ndarray, delay_s: np.ndarray) -> np.ndarray:
    """The motion played `delay_s` late (per frame; must keep time monotone): x(t - delay(t))."""
    source = times - np.broadcast_to(delay_s, len(times))
    if np.any(np.diff(source) <= 0):
        raise ValueError("The injected delay must keep time monotone.")
    flat = xyz.reshape(len(times), -1)
    return np.column_stack([np.interp(source, times, column) for column in flat.T]).reshape(xyz.shape)


def phones(motion: Motion, scenario: Scenario) -> tuple[list[Camera], np.ndarray]:
    """True cameras (fixed for every recording in a session) and the reported intrinsics."""
    centre = np.nanmean(motion.joints[:, :4], axis=(0, 1))
    width, height = scenario.size
    K_true = intrinsics(width, height, scenario.focal_px)
    cameras = []
    for angle in (0.0, scenario.oblique_deg):
        a = np.radians(angle)
        # FBX is yaw-aligned to face +Z, so the frontal phone sits on +Z.
        eye = centre + scenario.distance_m * np.array([np.sin(a), 0.0, np.cos(a)])
        cameras.append(look_at(eye, centre, K_true))
    return cameras, intrinsics(width, height, scenario.focal_px * (1 + scenario.focal_error))


def _film(truth, truth_times, cameras, scenario, rng, *, lead_s, noise_scale, replicates=0, joint_scale=None):
    joint_scale = np.ones(truth.shape[1]) if joint_scale is None else joint_scale
    views, extra = [], [[] for _ in range(replicates)]
    for camera, delay in zip(cameras, (0.0, scenario.second_view_delay_s)):
        duration = truth_times[-1] + lead_s - delay + 0.5
        times = np.arange(0.0, duration, 1.0 / scenario.fps)
        source = times - lead_s + delay  # truth clock of each video frame
        xyz = np.stack([
            np.stack([np.interp(source, truth_times, truth[:, j, axis]) for axis in range(3)], -1)
            for j in range(truth.shape[1])
        ], axis=1)
        clean = camera.project(xyz)
        shape = clean.shape[:2] + (2,)
        level = scenario.noise_px * noise_scale(source) * joint_scale[None, :, None]
        observed = clean + ar1_noise(shape, 1.0, scenario.noise_ar, rng) * level
        confidence = np.full(shape[:2], 0.9)
        dropped = rng.random(confidence.shape) < scenario.dropout
        observed[dropped] = np.nan
        confidence[dropped] = 0.0
        views.append(View(times, observed, confidence, scenario.size))
        for store in extra:
            jitter = ar1_noise(
                shape, scenario.noise_px * scenario.replicate_noise_fraction * joint_scale[:, None], scenario.noise_ar, rng
            )
            store.append(View(times, observed + jitter, confidence, scenario.size))
    return views, tuple(tuple(pair) for pair in extra)


def simulate(
    motion: Motion,
    scenario: Scenario = Scenario(),
    *,
    injected: dict[str, np.ndarray | float] | None = None,
    replicates: int = 0,
    seed: int = 0,
    hand_keypoints: bool = False,
    delay_s: np.ndarray | float | None = None,
    hand_rotation: dict[str, np.ndarray] | None = None,
    finger_keypoints: bool = False,
    finger_curl: dict[str, dict[str, np.ndarray | float]] | None = None,
) -> SimulatedTake:
    """The sign take. `injected` maps "left"/"right" to an elbow-flexion error in degrees,
    constant or per frame of the padded take. `hand_keypoints` adds the index and pinky MCPs
    (orientation.ORIENTATION_JOINTS) so the SO(3) measures can run; `delay_s` plays the video
    truth late by a per-frame delay (a timing error) and `hand_rotation` maps a side to per-frame
    rotation vectors (degrees, trunk frame) of the hand about the wrist (an orientation error).
    `finger_keypoints` also adds both hands' 21 finger points (fingers.FINGER_JOINTS, filmed at
    `scenario.finger_noise_px`), and `finger_curl` maps a side to {finger: extra base-joint bend}."""
    rng = np.random.default_rng(seed)
    motion = padded(motion, scenario.hold_s)
    joints = motion.joints
    if hand_keypoints or finger_keypoints:
        joints = np.concatenate([joints, mcp_points(motion)], axis=1)
    if finger_keypoints:
        joints = np.concatenate([joints, finger_points(motion, "left"), finger_points(motion, "right")], axis=1)
    truth = joints + rng.normal(0, scenario.joint_offset_m, joints.shape[1:])
    if delay_s is not None:
        truth = time_warp(truth, motion.times, delay_s)
    for side, delta in (injected or {}).items():
        truth = inject_flexion(truth, side, np.broadcast_to(delta, len(truth)).astype(float))
    for side, rotvec in (hand_rotation or {}).items():
        truth = inject_hand_rotation(truth, side, rotvec)
    for side, curls in (finger_curl or {}).items():
        for finger, delta in curls.items():
            truth = inject_finger_curl(truth, side, finger, np.broadcast_to(delta, len(truth)).astype(float))
    joint_scale = np.ones(truth.shape[1])
    if finger_keypoints and scenario.finger_noise_px is not None:
        joint_scale[len(ORIENTATION_JOINTS):] = scenario.finger_noise_px / scenario.noise_px
    cameras, K = phones(motion, scenario)
    # Detector noise rises only while the signer moves; the rest-pose holds keep the base level,
    # which is exactly the case a still-frame noise estimate cannot see.
    start, stop = scenario.hold_s, motion.times[-1] - scenario.hold_s
    moving = lambda source: np.where(
        (source > start) & (source < stop), scenario.motion_noise_factor, 1.0
    )[:, None, None]
    (first, second), extra = _film(
        truth, motion.times, cameras, scenario, rng,
        lead_s=scenario.video_lead_s, noise_scale=moving, replicates=replicates, joint_scale=joint_scale,
    )
    return SimulatedTake(first, second, K, K.copy(), motion, truth, extra)


def simulate_noise_recording(
    motion: Motion,
    scenario: Scenario = Scenario(),
    *,
    still_s: float = 10.0,
    slow_factor: float = 2.5,
    seed: int = 0,
) -> tuple[View, View]:
    """Same phones, no suit needed: hold the rest pose for `still_s`, then move slowly.

    The hold includes slow postural sway; the moving part is the take replayed `slow_factor`
    times slower, which gives the calibration varied poses.
    """
    rng = np.random.default_rng(seed + 7919)
    motion = padded(motion, scenario.hold_s)
    hold = int(still_s * scenario.fps)
    t = np.arange(hold) / scenario.fps
    sway = 0.003 * np.sin(2 * np.pi * 0.15 * t)[:, None, None] * np.array([1.0, 0.3, 0.5])
    still = motion.joints[:1] + sway
    slow_times = motion.times * slow_factor
    slow = np.stack([
        np.stack([np.interp(np.arange(0, slow_times[-1], 1 / scenario.fps), slow_times, motion.joints[:, j, a])
                  for a in range(3)], -1)
        for j in range(motion.joints.shape[1])
    ], axis=1)
    truth = np.concatenate([still, slow])
    truth_times = np.arange(len(truth)) / scenario.fps
    cameras, _ = phones(motion, scenario)
    noise = lambda source: np.where(source < still_s, 1.0, scenario.motion_noise_factor)[:, None, None]
    (first, second), _ = _film(truth, truth_times, cameras, scenario, rng, lead_s=0.0, noise_scale=noise)
    return first, second
