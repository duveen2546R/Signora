# Plan: 3D movement similarity for separately recorded performances

Status: implemented 2026-12-15 except SynthPose shoulder centres (F3: warning only); tested on synthetic bodies only. Revised from the first draft with fixes from the
Hi / Three / Two findings.

## Goal and scope

Add **3D movement similarity** to the Analysis page. The reviewer supplies front and side videos of
one performance and an FBX of a **separate** performance of the same sign. The result shows where
the two movements differ, what the cameras could measure, how the scoring assumptions change the
result, and how the difference compares with the signer's own natural repetition.

What it can claim: how similar two performances of the same sign are. What it cannot claim: suit
accuracy. A separate performance mixes suit error with the signer doing the sign differently, and
the two cannot be separated. The existing **same-performance** method (suit and two videos of one
take, pre-registered equivalence test, similarity score) stays the primary validation of the suit
and is not changed.

### Fixes compared with the first draft

| # | Problem found | Fix in this plan |
| - | - | - |
| F1 | No reference for normal human variation: a score of 70 could be good or bad | Add a **repetition baseline**: two video-only repetitions of the same sign, scored video against video with the same method (section 6) |
| F2 | The video reads a straight elbow ~25° bent and a hanging arm ~11° raised on every sign; scoring this as movement difference sinks posture scores | **Video self-calibration from its own still pose**: correct each video angle against the known anatomical rest pose, using the video alone (section 3) |
| F3 | Video shoulder points sit ~0.35 shoulder widths above the joint centre, distorting the torso frame and shoulder-width scaling | Build the torso frame from **SynthPose shoulder joint centres**; until available, mark path scores low-confidence (section 3) |
| F4 | Triangulated 21-point fingers were unusable (55–71 px side-view noise on Two) | **HaMeR 3D** handshape on the front view as the main finger method; 2D front view as fallback (section 5) |
| F5 | Time alignment matched noise during long holds (Hi timing 130 ms with no real delay) | Align on **moving segments and handshape changes**; holds matched as whole segments, never warped frame by frame (section 4) |
| F6 | Without the noise model, noise inflates every RMS and scores come out too low | Keep the **Monte Carlo noise model** and subtract its bias from each RMS (no confidence intervals needed) (section 5) |
| F7 | Sign window, signing hand, held-handshape frames and SynthPose arm currently come from the FBX | Derive all of them **from each take separately**; an independence test proves it (section 1) |

## 1. Prove the two performances stay independent

Write this test first. Hold both videos fixed and swap the FBX: camera estimates, video joint
tracks, video sign window, video signing hand, video held-handshape frames, video still-pose
corrections and video noise model must be **identical**. Then hold the FBX fixed and swap the video
pair: every FBX-side value must be identical. Any change means one take is influencing its own
reference.

Add a coordinator, `backend/app/validation/separate_take.py`, with distinct functions for
reconstruction, self-calibration, phase matching, measurement and scoring. Pass timestamps, joint
names, coordinates, confidence and masks (missing / interpolated) between stages.

| Input | Derive independently | Check before matching |
| - | - | - |
| Front and side videos | Camera geometry, 3D joints, sign window, signing hand, held frames, still-pose correction, noise model | Both views cover the movement and agree on left and right |
| Suit FBX | Bone mapping, 3D joints, sign window, signing hand, held frames | Valid skeleton, motion, finger data per hand |
| Both | Matched movement phases | Same order; no unexplained missing or extra repetition |

Controlled fixtures (synthetic, from `single_take_simulation.py`): identical copy, faster copy,
longer hold, changed finger pose, delayed second hand, extra repetition, hidden hand, rotated palm,
and **a copy with the video's known keypoint biases added** (elbow +25° at rest, shoulder point
raised). Write the expected result for each before tuning anything.

## 2. Reconstruct and inspect each take

**Video pair.** Reuse `video_replicates.extract_replicated_views` (shared pose cache),
`single_take_job.camera_focals` with the pre-registered lens rule, `anatomical_points.synthpose_elbows`
and `multiview.reconstruct`. Fit cameras on stable body landmarks; apply the same cameras and video
offset to hand landmarks. Choose the SynthPose arm from the **video's** signing hand (the wrist that
travels further in the video).

Save: time offset between views, common interval, reprojection residuals, spread across the six
detection passes, valid-frame fractions, and the original detection mask before short gaps are filled.
A detected fingertip whose position jumps between passes is unreliable even if detected.

**FBX.** `fbx_motion.load_motion(include_extras=True)`, `trim_glitches`, `knuckle_centre`. Map
equivalent anatomical points on both sides. Check each hand for finger bones and motion; flag a
static hand for review (it may be a deliberate hold).

**Windows.** Find movement boundaries in each take separately: video on the front-video clock from
the video's own wrist and hand speed; FBX from its own. Include handshape change so a sign with
little wrist movement is not trimmed away. Allow manual start/end corrections for each take. Show
the chosen windows and keep the original durations.

**Still holds.** Find a still hold before (and after) the sign in each take separately. Required for
the video self-calibration in section 3; if missing, posture scores are flagged "uncorrected".

**Acceptance.** A camera that starts early still aligns when both videos cover the sign. Unsupported
skeletons and unreadable files are refused with a specific reason. Failed sync, calibration or
coverage returns a review message and withholds the 3D total. Missing fingers alone keep the arm
measurements.

## 3. Correct each take on its own (new)

The video has systematic keypoint errors that are not movement (F2, F3). Correct them **using the
video alone**, so independence holds.

- **Posture self-calibration.** In the video's own still hold the signer stands with arms hanging
  straight, a known anatomical pose (elbow ~0°, shoulder elevation ~0–5°). Per angle, the video's
  reading in that hold minus the canonical value is the video's definition offset; subtract it over
  the sign. This replaces the forbidden "difference between two resting poses": nothing from the FBX
  is used. Record canonical values in the scoring configuration; report raw and corrected values.
  Known limit: the shoulder-elevation error changes with arm height, so a constant correction only
  partly fixes it (F3 is the real fix).
- **Shoulder joint centres (F3).** Extend `anatomical_points.py` to locate the shoulder joint centre
  with SynthPose markers on both views (same caching as the elbow). Build the torso frame and
  shoulder width from these points. Until implemented and tested, path and shoulder scores carry a
  "top-of-shoulder keypoint" warning.
- **FBX.** The suit skeleton already uses joint centres; no correction beyond `trim_glitches`.
- **Torso frame and scale.** `depth.body_frame_positions` geometry; divide positions by each take's
  own shoulder width. Check handedness before comparing depth or palm rotation. Do not fit the arm
  paths to each other.

**Acceptance.** On the biased-copy fixture, posture scores after correction are within 2 points of
the unbiased identical copy. Swapping the FBX leaves every correction unchanged.

## 4. Match the movement while preserving coordination

Map each trimmed take onto 0–100% progress. Segment both takes into **moving segments and holds**
first (speed of wrists plus rate of handshape change, with hysteresis). Then:

- Match segments in order (start, movement, hold, ..., end). Holds are matched as whole segments
  and compared on their mean pose; they are never warped frame by frame (F5).
- Inside moving segments, use the bounded elastic alignment from `elastic.py` (one shared warp for
  both arms and hands, slopes 1/3–3), driven by reliable features only: wrist and elbow paths, and
  handshape where the arms barely move. Exclude noisy features (wrist deviation, palm rotation) from
  driving the warp.
- Each segment counts by its share of the movement, not its number of frames, so a longer hold does
  not dominate.
- Compare both hands at the same matched phase.

Report outside the total: durations, speed, pauses, number of repetitions, warp bounds used and any
alignment warning.

**Acceptance.** An identical path at a different speed scores within 1 point of the original. A
delay in one hand only stays visible. A longer hold does not change the score by more than 1 point.
Conflicting repetition counts or an unreliable match flag the take for review and withhold the total.

## 5. Measure the four categories

| Category | Measurement | Implementation |
| - | - | - |
| Paths | Distance between matched wrists and elbows, in shoulder widths | Torso frame (section 3), Euclidean distance per point |
| Posture | Elbow bend, shoulder elevation and abduction, wrist deviation per side, trunk twist (degrees) | `angles3d.py`, video self-corrected (section 3) |
| Palm orientation | Rotation of each hand relative to the torso (degrees) | `orientation.py` with wrist and knuckle points |
| Handshape | Five finger bends and thumb opposition per hand; finger spread reported but excluded, as in the existing protocol | **HaMeR 3D** (`hamer_reference.score_3d` adapted to two separate takes): HaMeR on the video's own held-handshape frames vs the FBX hand at its own held frames (F4) |

Score left and right separately and keep the supporting hand. Find held handshapes in each take
independently and keep changes between holds. Do not pick only the more active wrist and do not use
the FBX hold times for the video.

**Noise bias (F6).** Reuse the noise model from `conditional_equivalence` (still-frame noise plus
spread across the six passes). Run a reduced Monte Carlo (e.g. 200 draws) of the video measurement
only and subtract the mean noise inflation from each RMS, as the same-take score already does. No
confidence intervals or verdicts are reported. Measures whose noise inflation exceeds half the
reference are "too noisy to score" (shown, not scored).

**Coverage.** Proposed rule: 90% observed coverage per measure across the matched phases, and no
key segment missing. To be confirmed on the fixtures before use; record the rule in the
configuration.

**2D fallback.** If HaMeR is unavailable for a frame set, adapt `fingers_front.py` to project the
phase-matched FBX hand into the front view. Label it **2D front view**, explain the lost depth, show
it in a separate column, and never let it change a 3D score.

**Acceptance.** Hide each hand in turn, remove one FBX finger channel, rotate one palm: only the
dependent measures lose coverage. Changing a 2D value never changes a 3D score.

## 6. Repetition baseline (new, F1)

A separate-take score is meaningful only next to the score two genuine repetitions of the same sign
get. Add an optional second video pair of the same sign by the same signer (a second performance,
also filmed with two phones).

- Score video pair A against video pair B with exactly the same pipeline (both sides go through
  sections 2–5 as videos).
- Report: **suit vs video** score, **video vs video** (repetition) score, and the gap.
- Reading: if the suit-vs-video score is close to the repetition score, the suit is as close to the
  video as the signer is to themselves; a large gap points at suit or capture problems.
- Without the baseline, the report says "no repetition baseline; the score cannot be judged against
  normal variation".

**Acceptance.** Two copies of the same synthetic performance with independent noise give a
repetition score within 2 points of 100 after noise-bias correction.

## 7. Score and sensitivity

A dedicated, versioned configuration (e.g. `separate_take_scoring.json`): the four category
references, the three profile multipliers (0.75, 1, 1.25), units, alignment bounds, coverage rule,
canonical rest values, item weights. `equivalence_margins.json` and historical results stay unchanged.

- Each measure: noise-bias-corrected RMS over matched valid phases.
- Score per measure with `similarity.score` (100 at zero, 50 at the reference).
- 25 points per category; equal shares within a category; left and right equal; trunk twist once.
  Freeze the item list before checking coverage.
- Lower bound = observed contributions; upper bound = observed plus the maximum points of missing
  items. One number when complete, a range when partial, **Unavailable** when nothing valid. Round
  only for display.
- Sensitivity: recompute with all references × 0.75, × 1 and × 1.25, measurements and coverage
  fixed; show the range within each profile.

**Acceptance.** Zero difference gives 100; a difference equal to the reference gives 50; categories
90, 90, 80, 40 give 75; 63 observed with 20 missing gives 63–83; higher references never lower a
score. The worked example in the main brief (69.4, 81.2, 87.5) must reproduce once its reference
values are copied into the configuration (they are not in this repository yet).

## 8. Connect the analysis job

**Request.** `POST /analyses` with `analysis_mode=separate_take_3d` (omitted mode keeps today's
behaviour).

| Field | Value |
| - | - |
| `reference_video`, `oblique_video` | Front and side videos of one performance |
| `motioncapture_fbx` | One separate performance of the same sign |
| `baseline_reference_video`, `baseline_oblique_video` | Optional second video-only repetition (section 6) |
| `recording_relationship` | `separate_repetitions` |
| `pairing_confirmed` | True only after the reviewer confirms the two views match and the FBX is separate |
| `windows.video`, `windows.suit`, `windows.baseline` | Optional start/end times in seconds |
| `synchronization` | Empty; only views of one performance share a clock |

Reuse upload size checks and preflight (decode, duration, timestamps). Refuse a missing side video,
contradictory sync metadata, an extra FBX or a request for statistical equivalence in this mode.

**Processing.** Route the mode in `services/analysis_worker.py` before the existing branches. Reuse
`analysis_service.py` for isolation, progress, timeouts and reloads, and the shared pose cache.
Check pose models, SynthPose and HaMeR before starting. Keep the heartbeat during long extraction.

**Results.** `results/summary.json` with `comparison_kind=separate_take_3d`, configuration version,
source hashes, windows, still-pose corrections, noise inflation per measure, diagnostics, profiles,
categories, measures (side, unit, method, raw and corrected difference, coverage, weight,
contribution, reason excluded), baseline result if present, artifacts. Questionable tracking or
alignment gives a completed report with a review message; only file or processing errors fail the
job. Unavailable numbers stay null. Only declared files are served.

**Acceptance.** `backend/tests/test_analysis_api.py`: valid and invalid uploads, missing
dependencies, status after reload, downloads. The new worker never calls `run_single_take` or the
one-camera branch.

## 9. Reviewer workflow

Add **3D movement similarity** next to the existing choices in `frontend/src/pages/Analysis.jsx`,
with its own form builder in `frontend/src/analysisForm.js`; reuse `api/client.js` multipart
handling. Submit only the selected mode's files; clear confirmations on mode change. Confirmation
text: "The two videos show the same performance. The FBX shows a separate performance of the same
sign."

| Section | Shows |
| - | - |
| Summary | Exploratory 3D similarity out of 100 (or range, or reason to review); repetition baseline and gap if supplied |
| Four categories | Points out of 25, missing weight, left/right details |
| Movement | Matched paths and joint plots, largest differences, links to phases |
| Handshape | Both hands, method per measure (HaMeR 3D / 2D front view), coverage, reasons |
| Corrections | Still-pose corrections applied to the video, noise inflation removed |
| Timing | Duration, speed, holds, repetitions (outside the total) |
| Sensitivity | Three profile rows on the same data |
| Downloads | Summary JSON, per-phase CSV, figures |

Route the new comparison kind to its own component before legacy rendering. State the difference
between movement similarity, suit accuracy and sign comprehension. No pass/fail badges.

**Acceptance.** Extend `frontend/tests/analysisForm.test.js` and `analysisResult.test.js`: complete,
partial, unavailable and baseline states; mode changes; keyboard; small screens; long sign names;
reloads; older reports still render.

## 10. Verify and release

1. Numerical tests: independence (section 1), self-calibration on the biased fixture, segment
   matching, left/right identity, hand visibility, noise-bias correction, score bounds.
2. API and rendering tests; full backend `pytest`, frontend `npm test`, `npm run lint`,
   `npm run build`.
3. Regression: Hi, Two and Three through the **existing** same-performance workflow give unchanged
   decisions and scores.
4. Sanity check on real data: run Hi, Three and Two through the new mode with their own FBX treated
   as "separate". This is not a separate-take test, but the score should be close to the
   same-take similarity score; large gaps reveal pipeline errors.
5. Pilot: one genuine independent set (video pair, separate FBX, second video repetition) with
   confirmed provenance. Until then, record which behaviour is verified only on synthetic data.
6. Repeat a job with identical inputs: identical scores; UI and downloads agree.
7. Document recording setup (still hold required; second video repetition recommended), supported
   skeletons, references, corrections and limits in `backend/VALIDATION.md`. Keep the score
   labelled exploratory after the pilot.

## Data needed

- Front and side videos of performance A, with 1–2 s still holds before and after.
- Suit FBX of a separate performance B of the same sign.
- Recommended: front and side videos of a third performance C for the repetition baseline.

## Effort

About 6–9 working days: independence test and fixtures (1), video self-calibration and SynthPose
shoulders (1.5), segment matching (1.5), measures with HaMeR and noise bias (1.5), scoring and
baseline (1), API/worker (1), frontend (1), verification and docs (0.5–1).

## References

- `reports/Separately recorded suit and video validation.md` — protocol differences.
- `backend/app/validation/multiview.py`, `video_replicates.py`, `anatomical_points.py`,
  `hamer_reference.py`, `elastic.py`, `similarity.py` — reused parts.
- `conditional_equivalence.py`, `single_take_job.py` — same-performance method; behaviour unchanged.
