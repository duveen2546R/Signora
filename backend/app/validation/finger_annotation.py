"""Handshape against a hand-annotated reference: suit and video detector, both scored blind.

Sign 2 showed what automatic keypoints cannot do: on a black glove with folded fingers and a thumb
across them, the hand model squeezed the folded fingers into stubs and lost one extended finger,
while the suit's hand matched the photo. When the detector is the weak link, the accepted reference
is a person marking the joints by hand. This module
1. exports frames spread over the held handshape as crops of the signing hand (random names,
   shuffled, ~30% shown twice), plus a self-contained page to click the 21 hand points on each.
   Neither the suit nor the detector is shown, so the marks are blind to both;
2. scores the marks: the suit's hand, placed by the pipeline's whole-arm fit, is refined rigidly so
   its palm lands on the *annotated* palm in the front camera, and the seven handshape angles
   (fingers.py, in the image plane) of the suit and of the detector are compared with the marks.

Per measure: RMS of suit minus annotation over the frames, with a one-sided upper bound from a
bootstrap over frames, widened by the annotator's own repeatability (from the repeated frames):
the reference's noise must not count as agreement. EQUIVALENT if the bound is below the margin,
NOT EQUIVALENT if the lower bound is above it; the handshape needs all seven (intersection-union).
Exploratory until the margin, frame count and procedure are pre-registered.
"""

from __future__ import annotations

import base64
import json
import secrets
from pathlib import Path

import numpy as np

from .fingers import MEASURES, hand_joint_names
from .fingers_front import image_measures, pose_on_palm
from .mixed_effects import ValidationError

POINT_LABELS = (
    "wrist", "thumb base (CMC)", "thumb knuckle (MCP)", "thumb joint (IP)", "thumb tip",
    *[f"{finger} {part}" for finger in ("index", "middle", "ring", "pinky") for part in ("knuckle (MCP)", "middle joint (PIP)", "end joint (DIP)", "tip")],
)
PALM = (0, 5, 9, 13, 17)
CROP_SCALE = 2.0  # crops are upscaled so clicks land within a pixel of the full frame
MIN_SPACING_S = 0.15  # frames this far apart are not repeats of the same detector noise
EQUIVALENT, NOT_EQUIVALENT, INCONCLUSIVE = "EQUIVALENT", "NOT EQUIVALENT", "INCONCLUSIVE"


def _held_times(report: dict) -> np.ndarray:
    """Front-video times (s) of the held handshape, from the report's FBX window and lag."""
    section = report.get("fingers_front") if report.get("fingers_front", {}).get("status") == "ok" else report.get("fingers")
    if not section or section.get("status") != "ok":
        raise ValidationError("The report has no finger section; run the take with hand-crop keypoints (pose cache v4).")
    start, stop = report["diagnostics"]["window_frames"]
    fbx_times = np.arange(start, stop) / 60.0
    held = np.array(section["held_mask"], dtype=bool)
    return fbx_times[held] - report["diagnostics"]["fbx_lag_s"]


def export_frames(report_path: str | Path, video: str | Path, front_uv_cache: dict, output: str | Path, *,
                  count: int = 15, repeat_fraction: float = 0.3, seed: int = 0) -> dict:
    """Write hand crops, a manifest and annotate.html for blind annotation; returns the manifest.

    `front_uv_cache` maps 'times' and 'hand_uv' (frames, 21, 2) of the detector for the signing hand;
    it only locates the crop and is never drawn.
    """
    import cv2

    report = json.loads(Path(report_path).read_text())
    output = Path(output)
    (output / "crops").mkdir(parents=True, exist_ok=True)
    held = _held_times(report)
    if len(held) == 0:
        raise ValidationError("No held handshape frames to annotate.")
    spaced = [held[0]]
    for t in held[1:]:
        if t - spaced[-1] >= MIN_SPACING_S:
            spaced.append(t)
    picks = np.array(spaced)[np.unique(np.linspace(0, len(spaced) - 1, min(count, len(spaced))).round().astype(int))]
    rng = np.random.default_rng(seed)
    capture = cv2.VideoCapture(str(video))
    fps = capture.get(cv2.CAP_PROP_FPS)
    frames = []
    for t in picks:
        index = int(round(t * fps))
        capture.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, image = capture.read()
        if not ok:
            continue
        nearest = int(np.argmin(np.abs(front_uv_cache["times"] - t)))
        points = front_uv_cache["hand_uv"][nearest]
        finite = points[np.isfinite(points).all(1)]
        if len(finite) < 5:
            continue
        centre = finite.mean(0)
        half = max(np.ptp(finite, axis=0).max() * 1.2, 80.0)
        x0, y0 = int(max(centre[0] - half, 0)), int(max(centre[1] - half, 0))
        x1, y1 = int(min(centre[0] + half, image.shape[1])), int(min(centre[1] + half, image.shape[0]))
        crop = cv2.resize(image[y0:y1, x0:x1], None, fx=CROP_SCALE, fy=CROP_SCALE, interpolation=cv2.INTER_CUBIC)
        frames.append({"frame": index, "time_s": float(index / fps), "offset_px": [x0, y0], "crop": crop})
    capture.release()
    repeats = rng.choice(len(frames), size=max(1, int(round(repeat_fraction * len(frames)))), replace=False)
    order = list(range(len(frames))) + [int(k) for k in repeats]
    rng.shuffle(order)
    items = []
    for k in order:
        name = f"{secrets.token_hex(6)}.png"
        cv2.imwrite(str(output / "crops" / name), frames[k]["crop"])
        items.append({"image": name, "frame": frames[k]["frame"], "time_s": frames[k]["time_s"],
                      "offset_px": frames[k]["offset_px"], "scale": CROP_SCALE})
    manifest = {
        "video": Path(video).name, "hand": report["fingers_front"]["hand"] if "fingers_front" in report else report["fingers"]["hand"],
        "points": list(POINT_LABELS), "items": items,
        "note": "Blind: neither the suit nor the detector is shown. Repeated crops measure the annotator's repeatability.",
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2))
    (output / "annotate.html").write_text(_page(manifest, output / "crops"))
    return manifest


def _page(manifest: dict, crops: Path) -> str:
    """A self-contained click-to-annotate page; images are embedded so it opens from disk."""
    images = {item["image"]: base64.b64encode((crops / item["image"]).read_bytes()).decode() for item in manifest["items"]}
    data = json.dumps({"items": [item["image"] for item in manifest["items"]], "points": manifest["points"], "images": images})
    return """<!doctype html><html><head><meta charset="utf-8"><title>Finger annotation</title>
<style>body{font-family:system-ui,sans-serif;margin:16px;background:#f6f6f6}#bar{margin:8px 0}canvas{border:1px solid #999;cursor:crosshair;max-width:100%}
button{margin-right:6px;padding:6px 12px}#prompt{font-size:20px;font-weight:600}</style></head><body>
<h2>Mark the hand points <small id="progress"></small></h2>
<p>Click each point in the order asked. If a point is truly hidden, press <b>Not visible</b>. Mark where the joint is, not the glove edge.</p>
<div id="prompt"></div><div id="bar"><button onclick="skip()">Not visible</button><button onclick="undo()">Undo</button>
<button onclick="next()">Next image</button><button onclick="save()">Download annotations.json</button></div>
<canvas id="c"></canvas>
<script>
const D = """ + data + """;
const marks = {}; let i = 0, pts = []; const c = document.getElementById('c'), g = c.getContext('2d'); let img = new Image();
const colours = ['#000','#f80','#f80','#f80','#f80','#0a0','#0a0','#0a0','#0a0','#0cc','#0cc','#0cc','#0cc','#c0c','#c0c','#c0c','#c0c','#c00','#c00','#c00','#c00'];
function load(){ pts = (marks[i] || []).slice(); img = new Image(); img.onload = draw; img.src = 'data:image/png;base64,' + D.images[D.items[i]]; }
function draw(){ c.width = img.width; c.height = img.height; g.drawImage(img,0,0);
  pts.forEach((p,k)=>{ if(!p) return; g.fillStyle = colours[k]; g.beginPath(); g.arc(p[0],p[1],5,0,7); g.fill(); });
  document.getElementById('prompt').textContent = pts.length < 21 ? 'Click: ' + D.points[pts.length] : 'All 21 points marked - press Next image';
  document.getElementById('progress').textContent = '(image ' + (i+1) + ' of ' + D.items.length + ')'; }
c.onclick = e => { if (pts.length >= 21) return; const r = c.getBoundingClientRect();
  pts.push([(e.clientX - r.left) * c.width / r.width, (e.clientY - r.top) * c.height / r.height]); marks[i] = pts.slice(); draw(); };
function skip(){ if (pts.length < 21){ pts.push(null); marks[i] = pts.slice(); draw(); } }
function undo(){ pts.pop(); marks[i] = pts.slice(); draw(); }
function next(){ if (pts.length < 21 && !confirm('Not all points are marked. Continue?')) return; if (i < D.items.length - 1){ i++; load(); } else alert('Last image - download the annotations.'); }
function save(){ const out = D.items.map((name,k)=>({image: name, points: marks[k] || []}));
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify({annotations: out}, null, 1)], {type:'application/json'}));
  a.download = 'annotations.json'; a.click(); }
load();
</script></body></html>"""


def _full_frame(item: dict, points: list) -> np.ndarray:
    """Clicked crop pixels -> full-frame pixels, NaN for skipped or missing points."""
    out = np.full((21, 2), np.nan)
    for k, point in enumerate(points[:21]):
        if point is not None:
            out[k] = np.array(point, dtype=float) / item["scale"] + np.array(item["offset_px"], dtype=float)
    return out


def suit_on_annotated_palm(camera, placed: np.ndarray, palm_uv: np.ndarray) -> tuple[np.ndarray, float]:
    """Project the suit's hand after refining its pose so its palm lands on the annotated palm.

    `placed` (21, 3) is the suit's hand already put in the reconstruction by the pipeline's
    whole-arm placement (fingers_front.global_alignment, stored as `suit_placement`); only a rigid
    refinement on the palm follows. Solving the pose from the palm alone is ill-conditioned (a
    palm is nearly flat, so a pixel of click error can flip it): in testing that put 6-34 deg into
    the finger angles.
    """
    palm = list(PALM)
    weights = np.zeros((1, 21))
    weights[0, palm] = np.isfinite(palm_uv).all(1).astype(float)
    target = np.full((1, 21, 2), np.nan)
    target[0, palm] = palm_uv
    posed = pose_on_palm(camera, placed[None], target, weights)[0]
    projected = camera.project(posed)
    error = float(np.sqrt(np.nanmean(np.sum((projected[palm] - palm_uv) ** 2, axis=1))))
    return projected, error


def _rms_bounds(differences: np.ndarray, annotator_sd: float, margin: float, rng, *, boots: int = 2000, alpha: float = 0.05) -> dict:
    """RMS over frames with a bootstrap-over-frames interval, widened by annotation noise."""
    values = differences[np.isfinite(differences)]
    if len(values) < 5:
        return {"decision": INCONCLUSIVE, "reason": "fewer than five annotated frames for this measure", "frames": int(len(values))}
    rms = float(np.sqrt(np.mean(values**2)))
    samples = np.sqrt(np.mean(rng.choice(values, size=(boots, len(values)), replace=True) ** 2, axis=1))
    upper = float(np.quantile(samples, 1 - alpha))
    lower = float(np.quantile(samples, alpha))
    # The annotation is itself noisy: on the equivalence side its noise must not shrink the bound,
    # so its variance is added to the upper bound; the lower bound removes it (both conservative).
    upper = float(np.sqrt(upper**2 + annotator_sd**2))
    lower = float(np.sqrt(max(lower**2 - annotator_sd**2, 0.0)))
    decision = EQUIVALENT if upper < margin else NOT_EQUIVALENT if lower > margin else INCONCLUSIVE
    return {"decision": decision, "rms_deg": rms, "rms_ci_deg": [lower, upper], "frames": int(len(values)), "margin_deg": margin}


def score(manifest: dict, annotations: dict, camera, suit_hand_at, detector_at, *, margin: float = 20.0,
          seed: int = 0, exclude: tuple[str, ...] = (), exclude_reason: str | None = None) -> dict:
    """Suit vs annotation (the claim) and detector vs annotation (context), per handshape measure.

    `suit_hand_at(time_s)` gives the suit's 21 hand points placed in the reconstruction (front camera
    at the origin) at a front-video time; `detector_at(time_s)` the detector's 21 front-view pixels
    (or None). `exclude` leaves measures out of the handshape decision; they are still scored and
    reported, with `exclude_reason`, so an exclusion is always visible.
    """
    unknown = set(exclude) - set(MEASURES)
    if unknown:
        raise ValidationError(f"Unknown measures to exclude: {sorted(unknown)}")
    if exclude and not exclude_reason:
        raise ValidationError("Give a reason for every excluded measure.")
    marks = {entry["image"]: entry["points"] for entry in annotations["annotations"]}
    by_frame: dict[int, list[np.ndarray]] = {}
    items = {}
    for item in manifest["items"]:
        points = marks.get(item["image"])
        if not points:
            continue
        by_frame.setdefault(item["frame"], []).append(_full_frame(item, points))
        items[item["frame"]] = item
    if len(by_frame) < 5:
        raise ValidationError("Annotate at least five different frames before scoring.")
    # Annotator repeatability from frames marked twice: sd of one marking per measure.
    repeat = {name: [] for name in MEASURES}
    for marked in by_frame.values():
        if len(marked) >= 2:
            a, b = (image_measures(m[None]) for m in marked[:2])
            for name in MEASURES:
                repeat[name].append(float(a[name][0] - b[name][0]))
    # One marking's error: the two markings' difference has twice its variance (RMS, so a systematic
    # drift between the two passes counts as noise too).
    annotator_sd = {}
    for name, values in repeat.items():
        values = np.array(values, dtype=float)
        values = values[np.isfinite(values)]
        annotator_sd[name] = float(np.sqrt(np.mean(values**2) / 2)) if len(values) >= 2 else float("nan")
    rows = []
    for frame, marked in sorted(by_frame.items()):
        reference = np.nanmean(np.stack(marked), axis=0)
        time = items[frame]["time_s"]
        suit_uv, palm_error = suit_on_annotated_palm(camera, suit_hand_at(time), reference[list(PALM)])
        detector = detector_at(time)
        manual = image_measures(reference[None])
        suit = image_measures(suit_uv[None])
        detected = image_measures(detector[None]) if detector is not None else None
        rows.append({
            "frame": frame, "time_s": time, "palm_fit_px": palm_error,
            "suit_minus_annotation": {n: float(suit[n][0] - manual[n][0]) for n in MEASURES},
            "detector_minus_annotation": None if detected is None else {n: float(detected[n][0] - manual[n][0]) for n in MEASURES},
        })
    rng = np.random.default_rng(seed)
    measures, detector = {}, {}
    for name in MEASURES:
        sd = annotator_sd[name] if np.isfinite(annotator_sd[name]) else 0.0
        suit_diff = np.array([row["suit_minus_annotation"][name] for row in rows])
        measures[name] = {**_rms_bounds(suit_diff, sd, margin, rng), "annotator_sd_deg": annotator_sd[name]}
        det = np.array([row["detector_minus_annotation"][name] for row in rows if row["detector_minus_annotation"]])
        detector[name] = {"rms_deg": float(np.sqrt(np.nanmean(det**2))) if np.isfinite(det).any() else None}
    for name in exclude:
        measures[name]["excluded"] = True
    decisions = [item["decision"] for name, item in measures.items() if name not in exclude]
    handshape = EQUIVALENT if all(d == EQUIVALENT for d in decisions) else NOT_EQUIVALENT if NOT_EQUIVALENT in decisions else INCONCLUSIVE
    reference = annotations.get("reference", "blind manual annotation")
    return {
        "method": f"suit's hand (whole-arm placement, refined on the reference palm) vs {reference}, front view",
        "reference": reference,
        "hand": manifest["hand"], "frames": len(rows), "repeated_frames": sum(len(m) >= 2 for m in by_frame.values()),
        "margin_deg": margin, "handshape_decision": handshape, "measures": measures,
        "excluded_measures": list(exclude), "exclusion_reason": exclude_reason,
        "detector_vs_annotation": detector, "rows": rows,
        "scope": (f"Handshape of this take as seen from the front camera, against {reference}. "
                  "Exploratory until the margin, frame count and reference procedure are pre-registered."),
        "joint_names": list(hand_joint_names(manifest["hand"])),
    }
