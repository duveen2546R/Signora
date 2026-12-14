"""EXPLORATORY prototype: compare the suit with the video in each camera's image, not in 3D.

The 3D pipeline triangulates two phones into one skeleton. On Hi, Three and Two its failures all
come from that step: a hip hidden from one phone leaves the trunk angles unmeasurable, a hand
mislocated along the epipolar line (invisible to the 15 px reprojection gate with two views)
breaks the right wrist, and board-free self-calibration costs 11-18 px. Here nothing from the video
is reconstructed. For each phone separately:

1. a pinhole camera (rotation, position, focal length) is fitted that projects the suit skeleton
   onto that phone's detected keypoints (robust least squares over the hold and the sign; 7
   parameters against thousands of observations, the 2D analogue of a similarity alignment);
2. the suit is projected into the image and compared with the detected keypoints:
   - joint position error, normalised by the projected trunk height (PCK-style);
   - the image direction of each limb segment (upper arm, forearm, hand), with the direction
     offset measured in the pre-sign hold removed (as the pre-registered angle offset rule does);
   - the 2D elbow angle;
3. each joint and segment is judged only in the views that see it (detector confidence, and the
   segment not foreshortened to a point), so a joint hidden from one phone affects only that phone.

The six test-time augmentations give the measurement spread (min-max over augmentations). Scores
use the same mapping as similarity.py with 15 deg for directions. Nothing here is pre-registered:
results are exploratory and never feed a decision.

usage: image_space_comparison.py RESULTS_DIR SIGNS_DIR [--signs Hi Three Two]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.validation.fbx_motion import CASE_JOINTS, knuckle_centre, load_motion  # noqa: E402
from app.validation.multiview import focal_from_35mm, trim_glitches  # noqa: E402
from app.validation.preflight import find_inputs  # noqa: E402
from app.validation.video_replicates import ALL_JOINTS  # noqa: E402

J = {name: k for k, name in enumerate(CASE_JOINTS)}
FIT_JOINTS = ("left_shoulder", "right_shoulder", "left_hip", "right_hip", "left_elbow", "right_elbow",
              "left_wrist", "right_wrist", "left_index", "right_index")
SEGMENTS = {
    f"{side}_{name}": (f"{side}_{a}", f"{side}_{b}")
    for side in ("left", "right")
    for name, (a, b) in {"upper_arm": ("shoulder", "elbow"), "forearm": ("elbow", "wrist"), "hand": ("wrist", "index")}.items()
}
COMPARED = ("left_elbow", "right_elbow", "left_wrist", "right_wrist", "left_index", "right_index")
MARGIN_DEG = 15.0
MIN_CONFIDENCE = 0.3  # of the view's 95th-percentile detector score
# Sensitivity switches (environment): IMAGE_FIXED_FOCAL=1 fixes the focal length at a 28 mm-equivalent
# phone lens (the fit can otherwise trade focal length against distance); IMAGE_FIT_WITHOUT_RIGHT=1
# fits the camera without the right arm, so the compared signing arm cannot shape the camera.
import os  # noqa: E402

FIXED_FOCAL = os.environ.get("IMAGE_FIXED_FOCAL") == "1"
FIT_WITHOUT_RIGHT = os.environ.get("IMAGE_FIT_WITHOUT_RIGHT") == "1"
MIN_SEGMENT = 0.35  # projected segment shorter than this share of its median length: foreshortened, skipped


def score(rms: float | None, margin: float = MARGIN_DEG) -> float | None:
    return None if rms is None or not np.isfinite(rms) else float(100.0 * 2.0 ** -((rms / margin) ** 2))


def _interp(times: np.ndarray, values: np.ndarray, at: np.ndarray) -> np.ndarray:
    flat = values.reshape(len(times), -1)
    out = np.full((len(at), flat.shape[1]), np.nan)
    for c in range(flat.shape[1]):
        ok = np.isfinite(flat[:, c])
        if ok.sum() >= 2:
            inside = (at >= times[ok][0]) & (at <= times[ok][-1])
            out[inside, c] = np.interp(at[inside], times[ok], flat[ok, c])
    return out.reshape((len(at),) + values.shape[1:])


class Camera:
    def __init__(self, params: np.ndarray, centre: tuple[float, float], mirror: bool):
        self.rvec, self.t, self.f = params[:3], params[3:6], params[6]
        self.centre, self.mirror = centre, mirror

    def project(self, xyz: np.ndarray) -> np.ndarray:
        xyz = xyz * np.array([-1.0, 1.0, 1.0]) if self.mirror else xyz
        cam = xyz @ Rotation.from_rotvec(self.rvec).as_matrix().T + self.t
        with np.errstate(invalid="ignore", divide="ignore"):
            return self.f * cam[..., :2] / cam[..., 2:3] + np.array(self.centre)


def fit_camera(suit: np.ndarray, video: np.ndarray, weight: np.ndarray, size: tuple[int, int]) -> tuple[Camera, float]:
    """Pinhole camera projecting suit points (n, 3) onto video points (n, 2); robust to outliers.

    Image y runs down and the FBX y up, so the camera looks along the suit's -z or +z; both
    handednesses (the FBX may be mirrored) and both facing directions are tried.
    """
    width, height = size
    centre = (width / 2, height / 2)
    ok = np.isfinite(suit).all(-1) & np.isfinite(video).all(-1) & (weight > 0)
    suit, video, weight = suit[ok], video[ok], np.sqrt(weight[ok])
    best = None
    for mirror in (False, True):
        pts = suit * np.array([-1.0, 1.0, 1.0]) if mirror else suit
        mid = pts.mean(0)
        for yaw in np.radians(np.arange(0, 360, 45)):
            # flip y (image down), yaw about the vertical, place the body ~3 m in front
            rot = Rotation.from_euler("y", yaw) * Rotation.from_euler("x", np.pi)
            f0 = focal_from_35mm(28.0, width, height)
            t0 = -rot.apply(mid) + np.array([0, 0, 3.0])
            x0 = np.concatenate([rot.as_rotvec(), t0, [f0]])

            def residual(x):
                cam = pts @ Rotation.from_rotvec(x[:3]).as_matrix().T + x[3:6]
                with np.errstate(invalid="ignore", divide="ignore"):
                    uv = x[6] * cam[:, :2] / cam[:, 2:3] + np.array(centre)
                behind = np.where(cam[:, 2] > 0.1, 0.0, 1e3)
                return np.concatenate([((uv - video) * weight[:, None]).ravel(), behind])

            try:
                fit = least_squares(residual, x0, loss="soft_l1", f_scale=15.0, max_nfev=400,
                                    bounds=([-np.inf] * 6 + [(0.999 if FIXED_FOCAL else 0.3) * f0],
                                            [np.inf] * 6 + [(1.001 if FIXED_FOCAL else 4.0) * f0]))
            except ValueError:
                continue
            camera = Camera(fit.x, centre, mirror)
            error = float(np.nanmedian(np.linalg.norm(camera.project(suit) - video, axis=-1)))
            if best is None or error < best[1]:
                best = (camera, error)
    return best


def _angle(v: np.ndarray) -> np.ndarray:
    return np.degrees(np.arctan2(v[..., 1], v[..., 0]))


def _wrap(a: np.ndarray) -> np.ndarray:
    return (a + 180.0) % 360.0 - 180.0


def compare_view(motion, window: slice, hold: slice, times: np.ndarray, uv: np.ndarray, conf: np.ndarray,
                 shift: float, size: tuple[int, int]) -> dict:
    """All metrics for one phone. uv/conf: (augmentations, video frames, joints[, 2]) on the video clock."""
    fbx_t = motion.times
    core = [ALL_JOINTS.index(name) for name in CASE_JOINTS]
    video = np.stack([_interp(times + shift, uv[a][:, core], fbx_t) for a in range(len(uv))])  # A, F, J, 2
    raw = conf[0][:, core]
    scale = np.nanpercentile(raw[raw > 0], 95)
    seen = _interp(times + shift, conf[0][:, core] / scale, fbx_t) >= MIN_CONFIDENCE  # F, J
    suit = motion.joints
    frames = np.r_[hold.start:hold.stop, window.start:window.stop]
    fit_idx = [J[name] for name in FIT_JOINTS if not (FIT_WITHOUT_RIGHT and name in ("right_elbow", "right_wrist", "right_index"))]
    s = suit[frames][:, fit_idx].reshape(-1, 3)
    v = video[0][frames][:, fit_idx].reshape(-1, 2)
    w = seen[frames][:, fit_idx].reshape(-1).astype(float)
    camera, fit_error = fit_camera(s, v, w, size)
    projected = camera.project(suit)  # F, J, 2
    trunk = np.nanmedian(np.linalg.norm(
        (projected[:, J["left_shoulder"]] + projected[:, J["right_shoulder"]]) / 2
        - (projected[:, J["left_hip"]] + projected[:, J["right_hip"]]) / 2, axis=-1))

    sign = np.arange(window.start, window.stop)
    result = {"camera": {"focal_px": float(camera.f), "mirrored_fbx": camera.mirror, "fit_median_px": fit_error,
                         "trunk_px": float(trunk)}, "joints": {}, "segments": {}, "elbow_angle": {}}
    for name in COMPARED:
        k = J[name]
        ok = seen[sign, k]
        errors = np.linalg.norm(video[:, sign][:, ok, k] - projected[sign][ok, k], axis=-1) / trunk  # A, n
        result["joints"][name] = {
            "visible": float(ok.mean()),
            "median_error_trunk": float(np.nanmedian(errors[0])) if ok.any() else None,
            "pck_0.2": float(np.nanmean(errors[0] < 0.2)) if ok.any() else None,
        }
    for name, (a, b) in SEGMENTS.items():
        ia, ib = J[a], J[b]
        suit_vec = projected[:, ib] - projected[:, ia]
        length = np.linalg.norm(suit_vec, axis=-1)
        usable = seen[:, ia] & seen[:, ib] & (length > MIN_SEGMENT * np.nanmedian(length[sign]))
        diff = _wrap(_angle(video[:, :, ib] - video[:, :, ia]) - _angle(suit_vec)[None])  # A, F
        in_sign, in_hold = usable[sign], usable[hold]
        entry = {"visible": float(in_sign.mean()), "hold_visible": float(in_hold.mean())}
        if in_sign.mean() >= 0.5 and in_hold.sum() >= 10:
            offset = np.array([np.nanmean(diff[x][hold][in_hold]) for x in range(len(diff))])
            corrected = _wrap(diff[:, sign][:, in_sign] - offset[:, None])
            rms = np.sqrt(np.nanmean(corrected**2, axis=1))
            raw_rms = np.sqrt(np.nanmean(diff[:, sign][:, in_sign] ** 2, axis=1))
            entry.update(rms_deg=float(rms[0]), rms_range_deg=[float(rms.min()), float(rms.max())],
                         raw_rms_deg=float(raw_rms[0]), hold_offset_deg=float(offset[0]), score=score(float(rms[0])))
        result["segments"][name] = entry
    for side in ("left", "right"):
        s_, e_, w_ = J[f"{side}_shoulder"], J[f"{side}_elbow"], J[f"{side}_wrist"]

        def inner(p):
            u, v = p[..., s_, :] - p[..., e_, :], p[..., w_, :] - p[..., e_, :]
            return np.abs(_wrap(_angle(u) - _angle(v)))

        diff = inner(video) - inner(projected)[None]
        usable = seen[:, s_] & seen[:, e_] & seen[:, w_]
        in_sign, in_hold = usable[sign], usable[hold]
        entry = {"visible": float(in_sign.mean())}
        if in_sign.mean() >= 0.5 and in_hold.sum() >= 10:
            offset = np.array([np.nanmean(diff[x][hold][in_hold]) for x in range(len(diff))])
            rms = np.sqrt(np.nanmean((diff[:, sign][:, in_sign] - offset[:, None]) ** 2, axis=1))
            entry.update(rms_deg=float(rms[0]), rms_range_deg=[float(rms.min()), float(rms.max())],
                         hold_offset_deg=float(offset[0]), score=score(float(rms[0])))
        result["elbow_angle"][side] = entry
    result["_projected"], result["_video"] = projected, video[0]
    return result


def best_view(views: dict, section: str, name: str) -> dict | None:
    """The view that sees the item longest (ties: lower RMS); the item is judged where it is seen."""
    candidates = [(view, item[section][name]) for view, item in views.items() if item[section][name].get("rms_deg") is not None]
    if not candidates:
        return None
    view, entry = max(candidates, key=lambda c: (round(c[1]["visible"], 1), -c[1]["rms_deg"]))
    return {"view": view, **entry}


def overlay(sign: str, inputs: dict, views: dict, shifts: dict, times: dict, frame_t: float, out: Path) -> None:
    import cv2

    tiles = []
    for view, path in (("front", inputs["front"]), ("side", inputs["side"])):
        i = int(np.argmin(np.abs(times[view] + shifts[view] - frame_t)))
        f = int(np.argmin(np.abs(views[view]["_fbx_times"] - frame_t)))
        cap = cv2.VideoCapture(str(path))
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, img = cap.read()
        cap.release()
        if not ok:
            continue
        for points, colour in ((views[view]["_projected"][f], (0, 0, 255)), (views[view]["_video"][f], (0, 255, 0))):
            for a, b in [("left_shoulder", "right_shoulder"), *SEGMENTS.values()]:
                pa, pb = points[J[a]], points[J[b]]
                if np.isfinite(pa).all() and np.isfinite(pb).all():
                    cv2.line(img, tuple(int(x) for x in pa), tuple(int(x) for x in pb), colour, 6)
        cv2.putText(img, f"{sign} {view}: red = suit projected, green = video", (20, 60), 0, 1.4, (255, 255, 255), 4)
        tiles.append(cv2.resize(img, (540, 960)))
    if tiles:
        cv2.imwrite(str(out), np.hstack(tiles))


def run(sign: str, results: Path, signs: Path) -> dict:
    report = json.loads((results / sign / "single_take_report.json").read_text())
    d = report["diagnostics"]
    inputs = find_inputs(signs / sign)
    motion, _ = trim_glitches(knuckle_centre(load_motion(inputs["fbx"], include_extras=True)))
    fbx_t = motion.times
    window = slice(*[int(np.argmin(np.abs(fbx_t - t))) + k for t, k in zip(d["window_s"], (0, 1))])
    hold = slice(*[int(np.argmin(np.abs(fbx_t - t))) + k for t, k in zip(d["rest_window_s"], (0, 1))])
    shifts = {"front": d["fbx_lag_s"], "side": d["fbx_lag_s"] + d["view_lag_s"]}
    views, times = {}, {}
    for view, path in (("front", inputs["front"]), ("side", inputs["side"])):
        cache = sorted((results / sign / "pose-cache").glob(f"{path.stem}.*.npz"), key=lambda p: p.stat().st_mtime)[-1]
        data = np.load(cache)
        times[view] = data["times"]
        views[view] = compare_view(motion, window, hold, data["times"], data["uv"], data["confidence"],
                                   shifts[view], tuple(int(x) for x in data["size"]))
        views[view]["_fbx_times"] = fbx_t
    out = results / sign / "image-space"
    out.mkdir(exist_ok=True)
    overlay(sign, inputs, views, shifts, times, float(np.mean(d["window_s"])), out / "overlay.jpg")
    combined = {"segments": {n: best_view(views, "segments", n) for n in SEGMENTS},
                "elbow_angle": {s: best_view(views, "elbow_angle", s) for s in ("left", "right")}}
    clean = {view: {k: v for k, v in item.items() if not k.startswith("_")} for view, item in views.items()}
    summary = {"sign": sign, "exploratory": True, "margin_deg": MARGIN_DEG, "views": clean, "combined": combined,
               "sync": "lags from the 3D run's diagnostics (fbx_lag_s, view_lag_s)"}
    (out / "image_space.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results", type=Path)
    parser.add_argument("signs", type=Path)
    parser.add_argument("--signs", dest="names", nargs="+")
    args = parser.parse_args()
    names = args.names or sorted(p.name for p in args.results.iterdir() if (p / "single_take_report.json").is_file())
    fmt = lambda v, p=1: "—" if v is None else f"{v:.{p}f}"  # noqa: E731
    for sign in names:
        summary = run(sign, args.results, args.signs)
        print(f"\n== {sign} (EXPLORATORY image-space comparison)")
        for view, item in summary["views"].items():
            c = item["camera"]
            print(f"  {view}: camera fit median {c['fit_median_px']:.1f} px, focal {c['focal_px']:.0f} px, trunk {c['trunk_px']:.0f} px")
        print("  segment direction (best view): RMS after hold offset [aug range], raw, score")
        for name, e in summary["combined"]["segments"].items():
            if e is None:
                print(f"    {name:16s} not seen well enough in either view")
                continue
            print(f"    {name:16s} {e['view']:5s} {fmt(e['rms_deg'])}° [{fmt(e['rms_range_deg'][0])}–{fmt(e['rms_range_deg'][1])}] "
                  f"raw {fmt(e['raw_rms_deg'])}° hold offset {fmt(e['hold_offset_deg'])}° score {fmt(e['score'], 0)}% seen {e['visible']:.0%}")
        for side, e in summary["combined"]["elbow_angle"].items():
            print(f"    2D elbow angle {side:5s} " + ("—" if e is None else f"{e['view']:5s} {fmt(e['rms_deg'])}° score {fmt(e['score'], 0)}%"))
        for view, item in summary["views"].items():
            print(f"  {view} joint position (median error / trunk, PCK@0.2): " + ", ".join(
                f"{n} {fmt(j['median_error_trunk'], 2)}/{fmt(j['pck_0.2'], 2)}" for n, j in item["joints"].items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
