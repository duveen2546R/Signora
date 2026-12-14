"""Pre-flight checks for one sign before the standard single-take protocol runs.

Keypoint extraction and the Monte Carlo take tens of minutes per sign. Most refusals come from
problems visible in seconds: a video that does not decode, an FBX in the wrong format, or no still
hold before the sign (the pre-registered offset rule needs one). These checks run first so a bad
take is reported with a recording instruction instead of failing late. They never look at the
suit-video differences, so they cannot bias the test. Joints hidden from one phone are not checked
here (that needs keypoints): the protocol's coverage rule marks those angles NOT MEASURABLE.
"""

from __future__ import annotations

from pathlib import Path

from .conditional_equivalence import offset_rule
from .fbx_motion import knuckle_centre, load_motion
from .mixed_effects import ValidationError
from .multiview import REST_MIN_S, rest_window, sign_window, trim_glitches

VIDEO_SUFFIXES = (".mp4", ".mov", ".m4v")
PROTOCOL_FPS = 60.0
MIN_FPS = 50.0  # below this, fast signing blurs and the timing claim loses resolution
FBX_FPS_TOLERANCE = 1.0


def find_inputs(folder: str | Path) -> dict[str, Path]:
    """The front video, side video and FBX of one sign folder.

    Standard names are front.mp4, side.mp4 and suit.fbx. Older folders are recognised by name:
    a video whose name contains "side" but not "front" is the side view, one containing "front" is
    the front view; the folder must hold exactly one FBX.
    """
    folder = Path(folder)
    videos = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_SUFFIXES)
    fbx = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".fbx")
    lower = {p: p.stem.lower() for p in videos}
    side = [p for p in videos if "side" in lower[p] and "front" not in lower[p]]
    front = [p for p in videos if "front" in lower[p]]
    problems = []
    if len(front) != 1:
        problems.append(f"expected one front video (name containing 'front'), found {len(front)}")
    if len(side) != 1:
        problems.append(f"expected one side video (name containing 'side' but not 'front'), found {len(side)}")
    if len(fbx) != 1:
        problems.append(f"expected one .fbx file, found {len(fbx)}")
    if problems:
        raise ValidationError(f"{folder.name}: " + "; ".join(problems) + ". Name them front.mp4, side.mp4 and suit.fbx.")
    return {"front": front[0], "side": side[0], "fbx": fbx[0]}


def _check(name: str, status: str, message: str, **details) -> dict:
    return {"check": name, "status": status, "message": message, **details}


def _video(path: Path, label: str) -> tuple[dict, float | None]:
    import cv2

    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            return _check(f"{label} video", "fail", f"{path.name} could not be decoded."), None
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        width, height = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        capture.release()
    if not fps > 0 or frames < 10:
        return _check(f"{label} video", "fail", f"{path.name}: invalid frame rate or fewer than ten frames."), None
    duration = frames / fps
    details = {"fps": round(fps, 2), "frames": frames, "size": [width, height], "duration_s": round(duration, 2)}
    if fps < MIN_FPS:
        return _check(f"{label} video", "warn", f"{path.name}: {fps:.0f} fps; the protocol asks for {PROTOCOL_FPS:.0f} fps.",
                      **details), duration
    return _check(f"{label} video", "pass", f"{path.name}: {fps:.0f} fps, {width}x{height}, {duration:.1f} s.", **details), duration


def preflight(front: str | Path, side: str | Path, fbx: str | Path) -> dict:
    """Checks with pass / warn / fail; `ok` is False when any check fails (the take is not run)."""
    checks = []
    durations = []
    for path, label in ((Path(front), "front"), (Path(side), "side")):
        check, duration = _video(path, label)
        checks.append(check)
        durations.append(duration)
    try:
        motion = load_motion(fbx, include_extras=True)
    except ValidationError as exc:
        checks.append(_check("FBX", "fail", f"{Path(fbx).name} could not be loaded as a Mixamo skeleton: {exc}"))
        return {"ok": False, "checks": checks}
    status = "pass" if abs(motion.fps - PROTOCOL_FPS) <= FBX_FPS_TOLERANCE else "warn"
    checks.append(_check("FBX", status, f"{Path(fbx).name}: {motion.fps:.0f} fps, {motion.times[-1] - motion.times[0]:.1f} s"
                         + ("" if status == "pass" else f"; export at {PROTOCOL_FPS:.0f} fps (Rokoko: Mixamo skeleton, 60 fps)."),
                         fps=round(float(motion.fps), 2)))
    try:
        motion, _ = trim_glitches(knuckle_centre(motion))
        start, stop = sign_window(motion)
    except ValidationError as exc:
        checks.append(_check("sign window", "fail", f"No sign found in the FBX: {exc}"))
        return {"ok": False, "checks": checks}
    sign_s = float(motion.times[stop - 1] - motion.times[start])
    checks.append(_check("sign window", "pass", f"Sign found in the FBX: {sign_s:.2f} s long, starting at "
                         f"{motion.times[start]:.2f} s.", sign_s=round(sign_s, 2)))
    if offset_rule() == "pre_sign_hold":
        try:
            hold = rest_window(motion, start)
            hold_s = float(motion.times[hold.stop - 1] - motion.times[hold.start])
            checks.append(_check("still hold", "pass", f"{hold_s:.2f} s still hold before the sign.", hold_s=round(hold_s, 2)))
        except ValidationError:
            checks.append(_check("still hold", "fail", f"No still hold of at least {REST_MIN_S:g} s before the sign in the "
                                 "FBX. Re-record holding the rest pose 1-2 s before signing (the pre-registered offset "
                                 "rule measures each angle's definition offset there)."))
    needed = float(motion.times[stop - 1] - motion.times[0])
    for duration, label in zip(durations, ("front", "side")):
        if duration is not None and duration < needed * 0.8:
            checks.append(_check(f"{label} coverage", "warn", f"The {label} video ({duration:.1f} s) is much shorter than the "
                                 f"FBX up to the end of the sign ({needed:.1f} s); it may not show the whole sign."))
    return {"ok": all(check["status"] != "fail" for check in checks), "checks": checks}
