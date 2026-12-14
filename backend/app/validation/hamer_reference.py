"""HaMeR as the automatic finger reference of the single-take pipeline.

The RTMPose hand detector misreads folded fingers in a black glove; HaMeR (a 3D hand model fitted to
the image, MANO prior) read sign 2's "V" handshape correctly. This module runs it, in its own
environment (.venv-hamer, tools/hamer_worker.py), on frames spread over the held handshape of the
front view, about a third of them twice with a different box so its repeatability enters the bound
like an annotator's, and scores the suit's hand against it with finger_annotation.score.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .equivalence_single_take import EQUIVALENT, INCONCLUSIVE, NOT_EQUIVALENT
from .finger_annotation import MIN_SPACING_S, _held_times, score
from .mixed_effects import ValidationError
from .multiview import Camera

REPO = Path(__file__).resolve().parents[3]
HAMER_DIR = REPO / "third_party" / "hamer"
HAMER_PYTHON = REPO / ".venv-hamer" / "bin" / "python"
CHECKPOINT = HAMER_DIR / "_DATA" / "hamer_ckpts" / "checkpoints" / "hamer.ckpt"
WORKER = REPO / "backend" / "tools" / "hamer_worker.py"
JITTER = ((1.0, 0.0), (0.92, 0.0), (1.08, 0.0), (1.0, -0.04), (1.0, 0.04))


def unavailable() -> str | None:
    """Why HaMeR cannot run on this machine, or None."""
    if not (CHECKPOINT.is_file() and HAMER_PYTHON.is_file() and WORKER.is_file()):
        return "HaMeR is not installed here (third_party/hamer/_DATA and .venv-hamer)."
    return None


def run_hamer(video: str | Path, items: list[dict], *, key: str | tuple[str, ...] = "uv"):
    """HaMeR's 21 hand points per request item id (None where it failed).

    key "uv": full-frame pixels; "xyz": 3D joints in the camera frame. A tuple of keys returns one
    such dict per key from a single HaMeR run.
    """
    reason = unavailable()
    if reason:
        raise ValidationError(reason)
    with tempfile.TemporaryDirectory(prefix="signsure-hamer-") as folder:
        request, response = Path(folder) / "request.json", Path(folder) / "response.json"
        request.write_text(json.dumps({"video": str(Path(video).resolve()), "checkpoint": str(CHECKPOINT), "items": items}))
        run = subprocess.run([str(HAMER_PYTHON), str(WORKER), str(request), str(response)],
                             cwd=HAMER_DIR, capture_output=True, text=True)
        if run.returncode:
            raise ValidationError(f"HaMeR failed: {run.stderr.strip()[-1500:]}")
        found = json.loads(response.read_text())["items"]
    def pick(name: str) -> dict:
        return {entry["id"]: None if entry.get(name) is None else np.array(entry[name]) for entry in found}

    return tuple(pick(name) for name in key) if isinstance(key, tuple) else pick(key)


def hamer_finger_section(report: dict, video: str | Path, front_times: np.ndarray, hand_uv: np.ndarray,
                         suit_hand_at, *, count: int = 15, repeat_fraction: float = 0.3, margin: float = 20.0,
                         exclude: tuple[str, ...] = (), exclude_reason: str | None = None, seed: int = 0,
                         suit_hand_3d_at=None) -> dict:
    """Suit's handshape against HaMeR on the held handshape; `hand_uv` is the detector's (frames, 21, 2).

    `suit_hand_at(time_s)` returns the suit's 21 hand points placed by `fingers_front.suit_placement`.
    """
    placement = (report.get("fingers_front") or {}).get("suit_placement")
    if placement is None:
        raise ValidationError("No suit placement in the report (the front-view finger section did not run).")
    held = _held_times(report)
    spaced = [held[0]]
    for t in held[1:]:
        if t - spaced[-1] >= MIN_SPACING_S:
            spaced.append(t)
    picks = np.array(spaced)[np.unique(np.linspace(0, len(spaced) - 1, min(count, len(spaced))).round().astype(int))]
    rng = np.random.default_rng(seed)
    frames = [int(np.argmin(np.abs(front_times - t))) for t in picks]
    repeats = rng.choice(len(frames), size=max(1, int(round(repeat_fraction * len(frames)))), replace=False)
    order = frames + [frames[int(k)] for k in repeats]
    hand = report["fingers_front"]["hand"]
    items, manifest = [], {"hand": hand, "items": []}
    for k, frame in enumerate(order):
        points = hand_uv[frame][np.isfinite(hand_uv[frame]).all(1)]
        if len(points) < 5:
            continue
        (x0, y0), (x1, y1) = points.min(0), points.max(0)
        name = f"{k}_{frame}"
        items.append({"id": name, "frame": frame, "box": [float(x0), float(y0), float(x1), float(y1)],
                      "right": int(hand == "right"), "jitter": list(JITTER[k % len(JITTER)])})
        manifest["items"].append({"image": name, "frame": frame, "time_s": float(front_times[frame]),
                                  "offset_px": [0, 0], "scale": 1.0})
    found, found_3d = run_hamer(video, items, key=("uv", "xyz"))
    three_d = None
    if suit_hand_3d_at is not None:
        three_d = score_3d(manifest, found_3d, suit_hand_3d_at, margin=margin, seed=seed, exclude=exclude)
    annotations = {
        "reference": "HaMeR (automatic 3D hand model; box jittered per crop)",
        "annotations": [{"image": n, "points": [] if found.get(n) is None else found[n].tolist()} for n in found],
    }
    camera = Camera(np.array(placement["front_K"]), np.eye(3), np.zeros(3))
    result = score(manifest, annotations, camera, suit_hand_at, lambda t: hand_uv[int(np.argmin(np.abs(front_times - t)))],
                   margin=margin, seed=seed, exclude=exclude, exclude_reason=exclude_reason)
    return {"status": "ok", "view": "hamer", **result, **({"three_d": three_d} if three_d else {})}


def score_3d(manifest: dict, found: dict, suit_hand_3d_at, *, margin: float = 20.0, seed: int = 0,
             exclude: tuple[str, ...] = ()) -> dict:
    """EXPLORATORY: the seven finger angles from HaMeR's 3D joints against the suit's 3D hand.

    The 2D score projects HaMeR onto the image and compares there, where a finger curled towards
    the camera is foreshortened (folded ring and pinky in a held handshape). Every measure is an
    angle between two vectors, so the suit's own 3D finger points and HaMeR's camera-frame joints
    are compared directly, with no placement or projection. Same statistics as the 2D score: RMS
    over frames, bootstrap bound widened by HaMeR's repeatability (repeated, jittered crops).
    """
    from .finger_annotation import _rms_bounds
    from .fingers import MEASURES, finger_measures

    by_frame: dict[int, list] = {}
    times = {}
    for item in manifest["items"]:
        xyz = found.get(item["image"])
        if xyz is None or np.asarray(xyz).shape != (21, 3):
            continue
        by_frame.setdefault(item["frame"], []).append(finger_measures(np.asarray(xyz, dtype=float)[None]))
        times[item["frame"]] = item["time_s"]
    if len(by_frame) < 5:
        return {"status": "unavailable", "reason": "HaMeR returned 3D joints for fewer than five frames."}
    repeat = {name: [] for name in MEASURES}
    for marked in by_frame.values():
        if len(marked) >= 2:
            for name in MEASURES:
                repeat[name].append(float(marked[0][name][0] - marked[1][name][0]))
    rows = []
    for frame, marked in sorted(by_frame.items()):
        suit = finger_measures(np.asarray(suit_hand_3d_at(times[frame]), dtype=float)[None])
        hamer = {name: float(np.nanmean([m[name][0] for m in marked])) for name in MEASURES}
        rows.append({"frame": frame, "time_s": times[frame], "suit_deg": {n: float(suit[n][0]) for n in MEASURES},
                     "hamer_deg": hamer, "suit_minus_hamer": {n: float(suit[n][0] - hamer[n]) for n in MEASURES}})
    rng = np.random.default_rng(seed)
    measures = {}
    for name in MEASURES:
        values = np.array(repeat[name])
        sd = float(np.sqrt(np.mean(values**2) / 2)) if len(values) >= 2 else 0.0
        diff = np.array([row["suit_minus_hamer"][name] for row in rows])
        measures[name] = {**_rms_bounds(diff, sd, margin, rng), "repeat_sd_deg": sd,
                          "mean_difference_deg": float(np.nanmean(diff)), **({"excluded": True} if name in exclude else {})}
    decisions = [item["decision"] for name, item in measures.items() if name not in exclude]
    handshape = (EQUIVALENT if all(d == EQUIVALENT for d in decisions)
                 else NOT_EQUIVALENT if NOT_EQUIVALENT in decisions else INCONCLUSIVE)
    return {"status": "ok", "exploratory": True, "method": "HaMeR 3D joints vs the suit's 3D hand (angles, no projection)",
            "frames": len(rows), "margin_deg": margin, "handshape_decision": handshape, "measures": measures, "rows": rows}
