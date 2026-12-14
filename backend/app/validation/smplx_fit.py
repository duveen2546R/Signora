"""SMPL-X body fitted to both camera views at once: anatomical joint centres for the video.

Free triangulation takes each keypoint as given, and the keypoints are landmarks on the body's
surface, not joint centres: on sign 2 the video's shoulder points sat ~0.35 shoulder widths above
the suit's shoulder joints, which turned into a 29 deg abduction error with the arm raised, and the
side view never saw the left hip. Fitting one SMPL-X body to the 2D keypoints of both views
- keeps one body shape (bone lengths, shoulder and hip width) for the whole take and plausible poses;
- matches each keypoint to what it marks: the shoulder keypoint to a vertex on top of the shoulder
  (chosen from the template: the highest vertex above the shoulder joint), the others to joints;
- returns the model's *joint centres* (glenohumeral shoulder, hip joint centre, ...), which is what
  the suit's skeleton uses; a joint one view cannot see is completed by the model, not measured.

Optimisation (torch, Adam), per take: a global scale (the reconstruction's units are arbitrary),
shape (10 betas) and, per frame, root orientation, translation and the upper-body joints (spine,
neck, collars, shoulders, elbows, wrists); legs stay at rest. Loss: confidence-weighted Geman-McClure
reprojection error in both views, plus priors on pose, shape and frame-to-frame motion.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .fbx_motion import CASE_JOINTS
from .mixed_effects import ValidationError

MODEL_FILE = Path(__file__).resolve().parents[2] / "data" / "smplx" / "SMPLX_NEUTRAL.npz"
# SMPL-X joint indices (smplx.joint_names.JOINT_NAMES).
JOINTS = {"pelvis": 0, "left_hip": 1, "right_hip": 2, "left_shoulder": 16, "right_shoulder": 17, "left_elbow": 18,
          "right_elbow": 19, "left_wrist": 20, "right_wrist": 21}
KNUCKLES = {"left": (25, 28, 34, 31), "right": (40, 43, 49, 46)}  # index1, middle1, ring1, pinky1
# body_pose rows (21 joints after the pelvis) that are fitted: spine1-3, neck, collars, head, shoulders, elbows, wrists.
UPPER = (2, 5, 8, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20)
ROBUST_PX = 20.0


@dataclass
class Fit:
    joints: np.ndarray  # (frames, CASE_JOINTS, 3) anatomical joint centres, reconstruction units
    reprojection_px: dict  # per view and joint, median over frames
    scale: float
    history: list  # (step, total loss, data term) every 50 steps: convergence check


def _top_of_shoulder(model) -> dict[str, int]:
    """The template vertex that marks the top of each shoulder, where pose models put 'shoulder'."""
    import torch

    with torch.no_grad():
        batch = model.batch_size  # the model's other default parameters have this batch size
        out = model(betas=torch.zeros(batch, model.num_betas), body_pose=torch.zeros(batch, 63), return_verts=True)
    vertices, joints = out.vertices[0].numpy(), out.joints[0].numpy()
    picks = {}
    for side in ("left", "right"):
        joint = joints[JOINTS[f"{side}_shoulder"]]
        near = (np.abs(vertices[:, 0] - joint[0]) < 0.03) & (np.abs(vertices[:, 2] - joint[2]) < 0.04)
        candidates = np.flatnonzero(near)
        if not len(candidates):
            raise ValidationError("No SMPL-X vertex found above the shoulder joint.")
        picks[side] = int(candidates[np.argmax(vertices[candidates, 1])])
    return picks


def _initial_rotation(xyz: np.ndarray) -> np.ndarray:
    """Rotation taking the SMPL-X canonical frame (x to the body's left, y up, z forward) to the video's."""
    index = {name: k for k, name in enumerate(CASE_JOINTS)}
    left, right = np.nanmedian(xyz[:, index["left_shoulder"]], 0), np.nanmedian(xyz[:, index["right_shoulder"]], 0)
    hips = np.nanmedian(np.nanmean(np.stack([xyz[:, index["left_hip"]], xyz[:, index["right_hip"]]]), 0), 0)
    x = (left - right) / np.linalg.norm(left - right)
    up = (left + right) / 2 - hips
    y = up - (up @ x) * x
    y /= np.linalg.norm(y)
    return np.stack([x, y, np.cross(x, y)], axis=1)


def fit_take(
    cameras, uv: np.ndarray, confidence: np.ndarray, init_xyz: np.ndarray, *,
    iterations: int = 400, warm: dict | None = None, model_file: Path = MODEL_FILE, seed: int = 0,
    jitter_deg: float = 0.0, lr: float = 0.02, shoulder_landmark: str = "surface",
) -> tuple[Fit, dict]:
    """Fit SMPL-X to (2 views, frames, CASE_JOINTS, 2) keypoints; returns the fit and its parameters.

    `init_xyz` (frames, CASE_JOINTS, 3) is the free triangulation, used only to start: the body's
    orientation, position and size. `warm` restarts from a previous fit's parameters (Monte Carlo).
    `jitter_deg` turns the initial body by a random rotation (restarts, to test for local minima).
    The learning rate decays on a cosine to 5% so the fit settles instead of oscillating.
    `shoulder_landmark` "surface" matches the shoulder keypoint to the top-of-shoulder vertex (real
    detectors), "joint" to the joint centre (simulated keypoints, which sit on the joints).
    """
    import torch
    import smplx
    from scipy.spatial.transform import Rotation

    if not Path(model_file).is_file():
        raise ValidationError(f"SMPL-X model not found at {model_file} (download it from smpl-x.is.tue.mpg.de).")
    torch.manual_seed(seed)
    frames = uv.shape[1]
    model = smplx.SMPLX(str(model_file), use_pca=False, batch_size=frames, num_betas=10, num_expression_coeffs=10)
    shoulder_vertex = _top_of_shoulder(model)
    index = {name: k for k, name in enumerate(CASE_JOINTS)}

    if warm is None:
        rotation = _initial_rotation(init_xyz)
        if jitter_deg:
            turn = np.random.default_rng(seed).normal(size=3)
            rotation = Rotation.from_rotvec(np.radians(jitter_deg) * turn / np.linalg.norm(turn)).as_matrix() @ rotation
        width_video = np.nanmedian(np.linalg.norm(init_xyz[:, index["left_shoulder"]] - init_xyz[:, index["right_shoulder"]], axis=1))
        with torch.no_grad():
            rest = model(betas=torch.zeros(frames, 10), return_verts=True)
        width_model = float(np.linalg.norm(rest.joints[0, 16].numpy() - rest.joints[0, 17].numpy()))
        scale0 = width_video / width_model
        centre_video = np.nanmean(init_xyz[:, [index["left_shoulder"], index["right_shoulder"]]], axis=1)
        filled = np.where(np.isfinite(centre_video).all(1, keepdims=True), centre_video, np.nanmedian(centre_video, 0))
        params = {
            "log_scale": np.log(scale0), "betas": np.zeros(10),
            "orient": np.repeat(Rotation.from_matrix(rotation).as_rotvec()[None], frames, 0),
            "pose": np.zeros((frames, 21, 3)),
        }
        # Arms hanging rather than the T-pose: shoulders turned down ~65 deg.
        params["pose"][:, 15, 2] = -1.1
        params["pose"][:, 16, 2] = 1.1
        # SMPL-X rotates about the pelvis joint, not the origin: place the posed body, then shift it.
        with torch.no_grad():
            posed = model(betas=torch.zeros(frames, 10), global_orient=torch.tensor(params["orient"], dtype=torch.float32),
                          body_pose=torch.tensor(params["pose"].reshape(frames, 63), dtype=torch.float32))
        params["transl"] = filled - scale0 * posed.joints[:, [16, 17]].mean(1).numpy()
    else:
        params = {key: np.array(value, copy=True) for key, value in warm.items()}

    t = {key: torch.tensor(np.asarray(value), dtype=torch.float32, requires_grad=True) for key, value in params.items()}
    upper_mask = torch.zeros(21, 1)
    upper_mask[list(UPPER)] = 1.0
    target = torch.tensor(np.nan_to_num(uv), dtype=torch.float32)
    weight = torch.tensor(np.where(np.isfinite(uv).all(-1), np.clip(confidence, 0, 1), 0.0), dtype=torch.float32)
    Ks = [torch.tensor(c.K, dtype=torch.float32) for c in cameras]
    Rs = [torch.tensor(c.R, dtype=torch.float32) for c in cameras]
    ts = [torch.tensor(c.t, dtype=torch.float32) for c in cameras]

    def shoulders(joints, vertices):
        if shoulder_landmark == "joint":
            return joints[:, JOINTS["left_shoulder"]], joints[:, JOINTS["right_shoulder"]]
        return vertices[:, shoulder_vertex["left"]], vertices[:, shoulder_vertex["right"]]

    def points():
        pose = t["pose"] * upper_mask
        out = model(betas=t["betas"][None].expand(frames, 10), global_orient=t["orient"], body_pose=pose.reshape(frames, 63),
                    return_verts=True)
        scale = torch.exp(t["log_scale"])
        joints, vertices = out.joints, out.vertices
        knuckles = {side: joints[:, list(ids)].mean(1) for side, ids in KNUCKLES.items()}
        # Model points matched to each keypoint (shoulders: the top-of-shoulder vertex).
        matched = torch.stack([
            *shoulders(joints, vertices),
            joints[:, JOINTS["left_hip"]], joints[:, JOINTS["right_hip"]],
            joints[:, JOINTS["left_wrist"]], joints[:, JOINTS["right_wrist"]],
            joints[:, JOINTS["left_elbow"]], joints[:, JOINTS["right_elbow"]],
            knuckles["left"], knuckles["right"],
        ], dim=1)
        centres = torch.stack([
            joints[:, JOINTS["left_shoulder"]], joints[:, JOINTS["right_shoulder"]],
            joints[:, JOINTS["left_hip"]], joints[:, JOINTS["right_hip"]],
            joints[:, JOINTS["left_wrist"]], joints[:, JOINTS["right_wrist"]],
            joints[:, JOINTS["left_elbow"]], joints[:, JOINTS["right_elbow"]],
            knuckles["left"], knuckles["right"],
        ], dim=1)
        shift = t["transl"][:, None]
        return scale * matched + shift, scale * centres + shift

    def project(xyz, v):
        camera = xyz @ Rs[v].T + ts[v]
        image = camera @ Ks[v].T
        return image[..., :2] / image[..., 2:3].clamp(min=1e-6)

    optimiser = torch.optim.Adam(t.values(), lr=lr)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, max(iterations, 1), eta_min=0.05 * lr)
    history = []
    for step in range(iterations):
        # Geman-McClure saturates beyond its scale, so start wide (coarse placement) and narrow it.
        robust = max(ROBUST_PX, 200.0 * (1 - 2 * step / max(iterations, 1))) if warm is None else ROBUST_PX
        optimiser.zero_grad()
        matched, _ = points()
        data = 0.0
        for v in range(2):
            residual = project(matched, v) - target[v]
            squared = (residual**2).sum(-1)
            data = data + (weight[v] * robust**2 * squared / (squared + robust**2)).sum()
        data = data / max(float(weight.sum()), 1.0) / ROBUST_PX**2
        motion = ((matched[1:] - matched[:-1]) ** 2).sum(-1).mean() / torch.exp(t["log_scale"]) ** 2
        pose_prior = (t["pose"] * upper_mask).pow(2).mean()
        loss = data + 0.5 * motion * 1e2 + 1e-3 * pose_prior + 1e-3 * t["betas"].pow(2).mean()
        loss.backward()
        optimiser.step()
        schedule.step()
        if step % 50 == 0 or step == iterations - 1:
            history.append((step, float(loss), float(data)))

    with torch.no_grad():
        matched, centres = points()
        report = {}
        for v, label in enumerate(("front", "side")):
            error = (project(matched, v) - target[v]).norm(dim=-1).numpy()
            seen = weight[v].numpy() > 0.3
            report[label] = {name: float(np.median(error[seen[:, k], k])) if seen[:, k].any() else None for k, name in enumerate(CASE_JOINTS)}
    final = {key: value.detach().numpy().copy() for key, value in t.items()}
    return Fit(joints=centres.numpy().astype(float), reprojection_px=report, scale=float(np.exp(final["log_scale"])),
               history=history), final
