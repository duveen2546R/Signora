# SignSure — project context for Claude

SignSure turns English text into Indian Sign Language (ISL) performances by a motion-captured
avatar in the browser, and contains a research toolkit that validates the motion capture against
video. Repository: `git@github.com:duveen2546R/Signora.git` (default branch `main`).

## On a new machine: set everything up first

When this repository is freshly cloned or pulled on a machine without `.venv/` or
`frontend/node_modules/`, set it up before doing anything else:

1. Run `./scripts/setup.sh` from the repository root (idempotent; `--live` also installs local
   speech recognition, `--skip-tests` skips the test run). It creates `.venv/` at the repository
   root, installs all backend, validation and video requirements, pre-downloads the RTMW/YOLOX pose
   models, runs `npm ci` in `frontend/`, creates the git-ignored `backend/data/` folders, and runs
   both test suites.
2. Requirements: Python 3.11+ (tested on 3.12), Node 20.19+ or 22.12+. Install missing tools with
   the platform's package manager (e.g. `brew install python@3.12 node`) and re-run the script.
3. Read the script's warnings and tell the user about anything Git cannot carry:
   - `SignoraAvatarTracking/WebBuild/` (Unity WebGL build, ~73 MB) is git-ignored and served through
     the `frontend/public/unity` symlink. Without it the avatar does not render; everything else
     works. Copy it from another machine or rebuild with Unity 6000.5.9f1 + WebGL Build Support.
   - `videos/*.mp4`, `backend/data/` (SQLite library, uploads, analyses), `backend/study/` are local
     only. The sign library must be re-imported through the Capture page on each fresh setup.
4. Confirm it works: backend `pytest` and frontend `npm test` pass (about 330 and 61 tests; 11
   backend tests skip by design, the slow simulation test needs `SIGNSURE_SLOW=1`), then start the
   app (below) and check `GET http://localhost:8000/api/v1/analyses/readiness` returns `ready: true`.

## Run

```bash
cd backend && ../.venv/bin/uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev            # http://localhost:5173, proxies /api to :8000
```

Tests: `cd backend && ../.venv/bin/python -m pytest -q`; `cd frontend && npm test`; lint with
`npm run lint` and `../.venv/bin/ruff check .`. Use the repository-root `.venv` everywhere (the
analysis worker subprocess inherits the interpreter that runs uvicorn, so that interpreter needs the
video requirements).

## Layout

- `backend/` — FastAPI (`app/main.py`), routers in `app/api/v1/` (`analysis`, `captures`, `live`,
  `rigs`, `signs`, `speech`, `translate`, `video`), services in `app/services/`, FBX/Rokoko ingest
  in `app/ingest/`, research validation in `app/validation/`, CLI tools in `tools/`, tests in
  `tests/`. Settings in `app/core/config.py` (env prefix `SIGNSURE_`).
- `frontend/` — React 19 + Vite + `react-unity-webgl`. Pages in `src/pages/` (Analysis, Capture,
  SignPage, Watch, Landing); API client `src/api/client.js`; tests `tests/*.test.js` (`node --test`).
- `SignoraAvatarTracking/` — Unity project for the avatar (`SignoraNewAvatar.glb`).
- `MotionCaptureFbx/` — source Rokoko captures (Mixamo skeleton, 60 fps); not auto-imported.
- `extension/` — Chrome extension that signs YouTube captions; the signs come from `trainer/` and
  `New_Interpreter_Signs/` (git-ignored) via `backend/tools/import_sign_library.py`, then
  `backend/tools/sign_phases.py import` for the authored start/end times.
- `validation/` — recorded takes (`validationDataset/`, `ValidationDataset2/`) and their results
  (`validation-results*/`). These folders were at the repository root until 2026-12-23; notes inside
  the locked rule files (`separate_take_scoring.json`) still use the old paths.
- `study/`, `reports/`, `research_notes/` — validation studies and research reports (markdown).
- `docs/architecture.md` — system architecture. `backend/VALIDATION.md` — validation protocols.

## Motion capture conventions

Rokoko Studio export: FBX, **Skeleton options = Mixamo**, **60 fps**, **Characters = 0** (export the
actor's own skeleton; never retarget onto a character), Use Clip start time as time zero **on**,
Include reference pose **off**, Extract root motion **off**, Use constant key reducer **off** for
validation exports. Mixamo naming on the actor skeleton was verified to give elbow angles identical
(0.000°) to Rokoko's Default naming; only naming differs. FBX loading (`app/validation/fbx_motion.py`)
runs ufbx 0.0.5 in a subprocess because of native lifetime crashes — keep that isolation. Supported
profiles: `mixamo_30`, `rokoko_mixamo_60`, `newton_30`, `blender_25`.

## Statistical validation (the active research work)

Goal: show that the suit FBX and a two-phone video measurement of **one** performance agree.
Entry points: Analysis page → *Statistical Equivalence — two views of one take*, or
`backend/tools/single_take_equivalence.py --front F.mp4 --oblique S.mp4 --fbx X.fbx --output DIR`.

**Standard pipeline for many signs** (use this for every new sign):
`backend/tools/validate_signs.py SIGNS_DIR --output OUT [--jobs 2] [--only NAME ...] [--force] [--summary-only]`.
One sub-folder per sign with `front.mp4`, `side.mp4`, `suit.fbx` (older names are recognised:
"front" / "side" in the video name, one `.fbx`). Per sign: `app/validation/preflight.py` checks first
(videos decode, fps, FBX format, sign window, still hold; a failure stops that sign with a
re-recording instruction), then `run_single_take` in standard mode only (no per-sign options), each
sign in its own process. Skips signs whose input files, `equivalence_margins.json` and validation code
are unchanged (`status.json` key); reuses plain-RTMW keypoint caches from earlier runs of the sign
(never exploratory ones such as SynthPose). Writes `OUT/<sign>/` and `OUT/summary.md|csv|json`
(decision, confirmed angles, NOT MEASURABLE angles, agreement scores, per-angle table). The summary
is descriptive across takes, never a pooled test. Recording guide: `docs/recording-checklist.md`.
`coverage_rule` = `not_measurable` (added 2026-12-14, confirmatory only for takes analysed after it
is committed): an angle both videos cannot reconstruct in ≥95% of the sign window and of the hold is
NOT MEASURABLE (report `unmeasurable`), counts as not equivalent in the testing order, and the other
angles are still tested; `refuse` restores refusing the whole take.
Further rules added 2026-12-14 (confirmatory only for takes analysed after they are committed):
`focal_rule` (iPhone lens metadata via `video_metadata.py` sets K, ×1.077 video crop, focal held fixed during calibration ("fixed": true; a 5% prior did not hold it);
self-calibration had drifted to ~900 vs ~2,500 px on identical lenses), `offset_check` (pre- vs
post-sign hold offset differing by more than half the margin → INCONCLUSIVE "offset unstable"),
`elbow_point` = `synthpose_signing_arm` (`anatomical_points.py`: SynthPose epicondyle midpoint for the
signing arm's elbow; one SynthPose pass returns elbows and shoulders together, cached as
`<video>.synthpose-arms.<key>.npz` (older `.synthpose.` elbow caches are still read); ~35 min per new sign on Apple MPS).
An inverted RMS interval (lower > upper) is INCONCLUSIVE with a reason, never NOT EQUIVALENT
(bug fix: the ~190° right wrist on Hi and Three).
`finger_protocol.comparison` = `hamer_3d` (2026-12-14): the HaMeR handshape is decided by
`hamer_reference.score_3d` (seven finger angles from HaMeR's camera-frame 3D joints vs the suit's 3D
hand; the worker returns `xyz` next to `uv`, one HaMeR run for both); `single_take_job.
confirmatory_handshape` puts it in `fingers_hamer` (view `hamer_3d`) and keeps the image-plane result
as `fingers_hamer.two_d`, exploratory. On Hi/Three/Two 3D fixed ring/pinky/spread (Two pinky
20.7→5.1°), halved thumb flexion (34–57→20–24°; residual = glove thumb MCP held at ~40°, see the FBX
thumb check), raised thumb opposition (4–26→15–32°, depth the image hid).

Pipeline (`app/validation/`):
- `video_replicates.py` — RTMW whole-body keypoints (rtmlib, the DWPose-family model
  `rtmw-dw-x-l`) with 5 test-time augmentations; results cached per video hash.
- `multiview.py` — coarse sync by wrist-speed cross-correlation then geometric refinement
  (`refine_lag`, minimises moving-frame reprojection error), board-free self-calibration from body
  keypoints (multi-start over 20–90° yaw, bone-length constancy, 15% focal prior), DLT
  triangulation, 6 Hz zero-lag Butterworth, FBX-defined sign window (sustained ≥0.2 s above 10% of
  peak wrist speed; 5% mistook pre-sign sway for signing), `rest_window` for the pre-sign hold, and `trim_glitches` (Rokoko exports can
  start/end on a frame snapping to a reference pose; impossible >8 m/s jumps at the ends are
  trimmed, inside the take they are refused).
- `angles3d.py` — nine upper-body angles (elbow flexion, shoulder elevation, shoulder abduction
  proxy and wrist deviation per side, plus trunk twist), each an unsigned angle between two segment
  vectors so it is frame-, scale- and handedness-invariant; computed identically for FBX and video.
  The hand point (`*_index` joint) is the centre of the index-to-pinky knuckles on both sides
  (`fbx_motion.knuckle_centre`, `video_replicates.KNUCKLES`; pose cache version 2). Head, neck and
  individual fingers are not tracked.
- `conditional_equivalence.py` — noise model from still frames (95% upper bound, adaptive
  stillness threshold) and TTA spread; parametric-bootstrap Monte Carlo of the whole chain incl.
  calibration refits; TOST decisions for RMS (primary), mean and whole-curve; replicate spm1d check.
- `single_take_job.py` — shared orchestration for CLI and worker (`single_take_report.json` + PNG).
- `equivalence_margins.json` — **pre-registered** ±15° RMS margin for all nine angles, the RMS
  primary claim, the fixed-sequence `testing_order` (trunk → shoulders → elbows → left wrist →
  right wrist; stop at the first group that fails; confirmed angles keep familywise error ≤ 5%;
  overall EQUIVALENT / PARTIALLY EQUIVALENT / first group's decision), and the `pre_sign_hold` offset rule (per-angle definition offset measured in the
  still hold before the sign, re-estimated in every Monte Carlo draw; raw RMS always reported).
  Change it only in a commit made before analysing a take, never after seeing results.
- `single_take_simulation.py` + `tools/simulate_conditional_equivalence.py` — synthetic two-view
  takes with known truth for type I error / power checks. Run long simulations as background jobs
  with at most ~5 parallel processes and `OMP_NUM_THREADS=1` (8 cores; oversubscription made runs
  3–4× slower). `simulate(..., hand_keypoints=True, delay_s=..., hand_rotation=...)` adds the hand
  MCPs, a local timing slip and a hand rotation for the secondary claims.

Secondary claims (**exploratory, provisional margins, not pre-registered**; reported under
`elastic`, `orientation`, `angles.*.functional_limits/elastic_shape` and `secondary_decision`, never
feeding `decision`):
- `elastic.py` — Fisher–Rao/SRVF elastic alignment, one shared warp for all nine angles (±0.25 s,
  slopes 1/3–3). Timing claim = FBX-speed-weighted RMS shift (a constant delay is absorbed by the
  global sync, so only *local* timing is testable; the largest shift is noise-dominated, 55–170 ms at
  1.5–3 px with no true error). Shape claim = RMS after alignment. Full simulation (600 takes,
  `reports/Fisher-Rao simulation.md`): timing at a 90 ms margin passes true agreement 90–97% and never
  a ~100 ms slip; shape is correct (0–7% at the margin) but 2–3° wider than RMS and no more protective,
  so keep it as a diagnostic. Wrists, not these claims, limit a full pass at 3 px. **Timing is
  pre-registered** (2026-12-03, `claim_margins.timing_ms` = 90) as a testing-order group after the
  right wrist and before `handshape_hamer`; confirmatory only for takes analysed after that commit.
- `orientation.py` — SO(3) geodesic error of hand-in-trunk and upper-arm-in-trunk frames built from
  keypoints (index/pinky MCPs: pose cache v3, `fbx_motion.mcp_points`), made right-handed by the
  hands-in-front test, offset from the pre-sign hold in the segment's own frame. The upper-arm frame
  is undefined with a straight elbow (masked <20° flexion), so its hold offset is usually not
  estimable (identity, `offset_estimated: false`). Hand frames read ~10° RMS on noise alone at 1.5 px.
- `fingers.py` — handshape of the signing hand (the wrist that travels further): five whole-finger
  flexions (MCP→tip against the metacarpal), thumb opposition and finger spread (whole fingers),
  from 21 hand points, tested over the **held handshape** (`held_frames`, from the FBX alone).
  Video: RTMPose hand model on hand crops (`video_replicates`, pose cache v4, `FINGER_JOINTS` after
  the MCPs), **noise-weighted triangulation** (`_hand_on_fbx_clock`: each view weighted by
  confidence / its own noise, 3-sigma gate per view); FBX: `fbx_motion.finger_points`. Own
  noise/random stream; **no finger offset** (the rest-pose hand is too poorly seen; chosen after
  sign 2, exploratory); a measure whose Monte Carlo noise bias exceeds half the margin (or whose
  interval inverts) is INCONCLUSIVE, never NOT EQUIVALENT; `handshape` = intersection–union of the
  seven (provisional 20°). Passes at ~2 mm in simulation; on sign 2 raw finger agreement was 8–20°
  but the 90° side view's 55–71 px finger noise left all seven INCONCLUSIVE
  (`reports/Finger validation.md`).
- `fingers_front.py` — the same seven measures from the **front view alone** (`fingers_front`
  section, `handshape_front` item): the suit hand placed by one similarity fit over the arms, posed on
  the palm the front camera sees, compared in the image plane. On sign 2, index/middle agree to ~5°
  and thumb opposition passes; thumb flexion (−60°) and ring/pinky (+45° curl) disagree systematically
  where fingers are folded or hidden. Exploratory (chosen after sign 2).
- `finger_annotation.py` + `tools/finger_annotation.py` — blind manual annotation of the front-view
  hand (export crops + self-contained `annotate.html`, ~30% repeats for annotator repeatability;
  score = suit hand placed by `fingers_front.suit_placement`, refined on the annotated palm, vs the
  marks; RMS with bootstrap bound widened by annotator noise). The reference where the detector fails
  on folded gloved fingers. Sign 2 crops: `validation/validationDataset/Two/finger-annotation/`.
- `hamer_reference.py` — HaMeR (MANO 3D hand model; `third_party/hamer`, `.venv-hamer`, worker
  `tools/hamer_worker.py`) runs **automatically in every analysis** (`single_take_job`) on 15 held-
  handshape front-view frames (+30% repeats with a jittered box) → report `fingers_hamer`. The
  handshape (`handshape_hamer`, `finger_protocol` and `claim_margins.finger_deg` = 20° in
  `equivalence_margins.json`; spread excluded) is **pre-registered as the last group of the testing
  order** from 2026-12-03: `evaluate_conditional` marks it pending, `finalize_sequence` folds it in;
  without HaMeR it counts as INCONCLUSIVE. Confirmatory only for takes analysed after that commit.
- `joint_offsets.py` — optional positional offset rule (`position_offset=True`, CLI `--position-offset`):
  the shoulder points are moved by their offset from the suit's shoulder joints, measured in the
  pre-sign hold in the trunk frame (suit placed by a similarity fit on elbows/wrists/knuckles/hips),
  re-estimated per draw. Sign 2: the video's shoulder points sit ~0.35 shoulder widths *above* the
  suit's joints on both sides (top-of-shoulder keypoint vs. joint centre); with the rule right shoulder
  abduction passes (8.7°, was 17.6° NOT EQ) but right elbow flexion fails (27.6°): the elbow point has
  the same kind of offset and cannot be measured in a straight-armed hold. Exploratory.
- `skeleton.py` — optional (`bone_lengths=True`, CLI `--bone-lengths`) constant upper-arm and forearm
  lengths from the video's own still frames (never the suit's); fixes shrinking bones but not which
  view mislocated a joint (sign 2: right shoulder abduction passes, right elbow turns INCONCLUSIVE).
  The nine angles are segment directions, so suit body measurements never affect them (tested).
- `conditional_equivalence.py` — `functional_limits` (single-take FLoA from Monte Carlo/replicate
  spread; this take only), `vector_rms_tost`, `scalar_bound_tost`, `iut_decision`;
  `confirmatory_claims` (default: the primary claim alone) and `claim_margins` (default
  `PROVISIONAL_MARGINS`) are read from `equivalence_margins.json` once pre-registered. The MCP
  columns never reach the confirmatory path (separate random stream; tested).
- `similarity.py` — descriptive **suit–video agreement score** (report and summary `similarity`,
  Analysis page cards, figure headline): `100·2^-((RMS/margin)²)` on each item's bias-corrected RMS
  and its interval, so **50% sits exactly at the pre-registered margin** and the score range can
  never contradict the RMS decision (tested). Groups: arms & trunk (mean, weakest angle, range =
  every angle at its bound, not a CI), timing (90 ms), HaMeR handshape (excluded measures skipped).
  No score for unusable items (failed draws, noise-dominated fingers). Never feeds `decision`; word
  it as agreement of two measurements of this take, not suit accuracy
  (`reports/Suit-video agreement score.md`). Also `similarity.pck` (per-angle `pck` and mean): % of the sign window
  whose offset-corrected difference is within the margin, shown as "Within margin" on the Analysis page;
  descriptive only (autocorrelated frames, video noise not bias-corrected). Lin's CCC was tried and left
  out: it reads ~0 for angles that barely move.

**Separate performances (exploratory):** Analysis page → *3D movement similarity* (`analysis_mode=separate_take_3d`,
`app/validation/separate_take.py`, `separate_take_scoring.json`): two-phone video of one performance vs an FBX of a
separate performance, each take analysed independently, matched by movement progress, 4 × 25 points, range for
missing items, optional video-vs-video repetition baseline. Not suit accuracy; never uses the same-take protocol.
Headline = sign-parameter score over each take's own main part (handshape, location, orientation, and
movement inside the main part; transitions, speed and coordination left out; no movement parameter for
held signs, total rescaled to 100; a hand moves when its wrist travels ≥ 0.06 arm lengths or an arm angle swings ≥ 4°
above 1.5 Hz, added after the man's Hi wave was missed); frame-by-frame score kept as detail. First real set `validation/ValidationDataset2/Two`
(man's video vs the woman's suit FBX): sign parameters 60/100, frame-by-frame 66/100 (`backend/VALIDATION.md`).
SynthPose shoulder joint centres (`anatomical_points.synthpose_shoulders` + `shoulder_centres`, acromion moved
0.17 shoulder widths down the trunk): on in the separate-take mode; for equivalence an optional `shoulder_point`
rule pre-registered in `equivalence_margins.json` on 2026-12-15 (confirmatory only for takes analysed after that commit).

Real data: `validation/validationDataset/After/` (front 480p 30 fps, side 1080p 60 fps, FBX 60 fps; not
synchronised — the pipeline syncs them). Results go to `validation/validationDataset/After/results*/`.
`validation/validationDataset/Action/` (front 1080p 60 fps, side 480p 30 fps) has no still hold before the
sign, so the pre-registered protocol refuses it; its results (`results-exploratory-*`, script
`exploratory_variant.py`: offsets from the post-sign hold, fixed focal) are exploratory only.
The testing order and knuckle centre were chosen after both takes were seen, so applying them to
After and Action is exploratory too; they are confirmatory for later takes.
Without the offset rule its elbows failed purely on a ~11–13° rest offset (carrying angle vs. rigid
suit skeleton); that elbow result is therefore exploratory.

Findings to respect (details in `reports/Single take equivalence at 15 degrees.md` and
`reports/Single take equivalence method validity.md`):
- Frames within one take are autocorrelated (effective n ≈ 2–7); frame-level bootstrap/HAC tests
  gave 11–34% false equivalence. Inference is conditional on the performance with an externally
  estimated error model.
- RMS is the primary claim. It is computed after removing the Monte Carlo's systematic bias but
  keeps the noise-variance inflation, so its upper bound is conservative in both directions. The
  mean claim passes cancelling errors and under-covers; the whole-curve band needs ~1 px noise.
- At ±15°, a pass needs a true suit–video RMS of about 9° or less at ~3 px keypoint noise.
  Recording protocol matters most: second phone 70–90° to the side, measured intrinsics,
  stabilisation off, 60 fps, fast shutter, 1–2 s still holds before/after the sign, static pose
  and slow elbow bend for the definition offset.
- A pass means agreement with the video reference for that take only — not suit accuracy and not
  generalisation. Never word results as "proven" beyond that; the old forced-pass fTOST code was
  removed for this reason.

## Working conventions

- Match the surrounding code style: concise docstrings that explain *why*, `from __future__ import
  annotations`, `ValidationError` (from `app.validation.mixed_effects`) for user-facing failures.
- Add a regression test with every bug fix (see `tests/test_conditional_equivalence.py`).
- Keep research notes and reports as markdown in `research_notes/<title>/` and `reports/<title>.md`.
- Large or identifiable media (videos, Unity builds, runtime data) stay out of Git.
