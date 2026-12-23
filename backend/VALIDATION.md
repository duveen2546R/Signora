# Independent motion validation

## Current single-pair assessment (v5)

The current extractor uses DWPose/rtmlib, not the historical MediaPipe task setup
below. Install `requirements-validation-video.txt`; ONNX weights are cached on
first use. New hand extraction rejects individual points below 0.70 confidence,
outside the image, or non-finite. These scores are not calibrated uncertainty.
Historical hand sidecars do not supply per-point confidence and are labelled
unvalidated; they are not silently re-extracted or upgraded.

Case reports check source hashes, metadata-to-video/landmark linkage, and hashed
hand sidecars. Every required side and joint must be measured; one visible hand
cannot substitute for the other. Complete-domain coverage requires at least 80%
of assessed time. The assessment clock is the union of native video and mapped
FBX timestamps plus action endpoints. This retains native short motion excursions;
other streams use bounded interpolation. It cannot reveal motion between all
source samples. Maxima use assessed points; domain P95 and mean weight their
local time support rather than letting a denser clock dominate. Per-joint and
per-hand coverage fields report sample fractions; `domains.valid_fraction` reports
time support. No frame is an independent population replication.

The `equivalence` JSON key is retained for consumers, but new `decision` values
are `OBSERVED TOLERANCE SATISFIED`, `OBSERVED TOLERANCE EXCEEDED`, or
`INCONCLUSIVE`. `assessment_kind` is `observed_tolerance` and
`statistical_equivalence.status` remains `not_established`. Both `replication`
(maximum; default for new website submissions) and legacy `intelligibility` (P95)
profiles are exploratory. Both are exported under `profile_sensitivity`.
Neither establishes linguistic comprehension or statistically justified movement
equivalence. The wrist-to-index metric is a projected direction proxy, not 3D
palm rotation. All admitted torso fits are retained for camera sensitivity,
including alternatives when automatic yaw uses a frontal fallback.

Synchronized scoring uses declared or estimated annotations, not independently
verified timing. `alignment_sensitivity` repeats scoring at the declared offset
and plus/minus one native reference-frame interval, without selecting a scenario
by target error. These are resolution diagnostics, not confidence intervals or
calibrated error bounds. Phase normalization and DTW remain shape diagnostics.
The reference, synchronization and camera measurement-error model and the movement
acceptance margins need independent validation before a statistical claim.

Reports include source-clock CSV traces, both profiles, coverage and sensitivity
results, a five-frame contact sheet and a full-sequence body/finger projection
video. Overlay timestamps refer to the stored video clock; its MP4 playback uses
the nominal frame rate. Overlay failures are recorded rather than hidden.
Historical results are immutable and the UI labels their earlier rules explicitly.
Generated local reports should use a fresh directory under ignored `backend/study/`.

## Website recording relationship and validity

The **Analysis** page now distinguishes one simultaneous performance, separate repetitions, and
unknown correspondence. The API records `recording_relationship`; omitted website values default
to `unknown`. Separate/unknown recordings produce **movement similarity** only. They cannot enter
matched accuracy scoring or LMEM, and synchronization is not applicable even if event timestamps
are supplied. Legacy research manifests without the field retain their original matched-study
interpretation; authors must correct any erroneous attestation.

Case reports show native skeleton proportions, initial-pose discontinuities, camera sensitivity,
and the two FBX projections over sampled reference video frames. These diagnostics do not choose
the camera fit by wrist error, remove preparation frames, or assert that either method must win.
Pose differences across repetitions combine performance variation, skeleton proportions, tracking,
and projection. Changing alignment cannot isolate capture error from those components.

For a capture-accuracy study, obtain a synchronized reference of **each actual captured take**.
When the two capture methods require separate takes, each needs its own corresponding reference;
the current three-file interface is a similarity comparison for that arrangement. Compare the
resulting per-take errors across a prespecified balanced study, with camera geometry, reference
uncertainty, and skeleton definitions verified independently of the desired ranking.

This research toolkit compares **two FBX reconstructions of the same recorded human action** with a third, independently recorded reference video of that exact performance. It does not change the SignSure upload API or claim that one method is better before a matched study is completed. A single camera supports **image-plane (2D)** wrist accuracy in units of reference shoulder width; it is not 3D millimetre ground truth.

## Install and prepare

From `backend/`, use your activated Python environment:

```sh
python -m pip install -r requirements-validation.txt
python -m pip install -r requirements-validation-video.txt
python -m pip install -r requirements-validation-secondary.txt
```

The video step needs a MediaPipe **Pose Landmarker `.task` model**, obtained from the [official Pose Landmarker model page](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker). Keep the model file and record its version/hash in study notes. The research CLI takes its local path; no model is bundled with the application.

For each human performance, identify the exact suit FBX, non-suit FBX, and independent MP4. Confirm action, performer, repetition, and synchronization manually. The existing FBX files in `Downloads` have **not** been established as matched trials. To extract an editable landmark CSV:

```sh
python tools/validation_pipeline.py extract-video /absolute/path/reference.mp4 \
  --pose-model /absolute/path/pose_landmarker.task \
  --output /absolute/path/reference_pose.csv
python tools/validation_pipeline.py hash /absolute/path/suit.fbx \
  /absolute/path/non_suit.fbx /absolute/path/reference.mp4 \
  /absolute/path/reference_pose.csv
```

Review the CSV against the video, particularly hand crossings, occlusion, left/right identity, mirroring, and the neutral calibration interval. A blank joint is missing, never a zero-coordinate landmark. If corrected manually, recalculate its hash.

## Matched-trial manifest

Create a JSON file such as `study/trials.json` with this schema. Paths may be absolute or relative to the manifest. Use actual SHA-256 values, not the example placeholders.

```json
{
  "schema_version": 1,
  "trials": [
    {
      "performance_id": "P01-WAVE-01",
      "action_id": "WAVE",
      "performer_id": "P01",
      "repetition": "01",
      "pairing_verified_by": "reviewer name",
      "reference_independent": true,
      "suit_fbx": "/absolute/path/suit.fbx",
      "non_suit_fbx": "/absolute/path/non_suit.fbx",
      "reference_video": "/absolute/path/reference.mp4",
      "video_landmarks": "/absolute/path/reference_pose.csv",
      "sha256": {
        "suit_fbx": "<64 hex digits>",
        "non_suit_fbx": "<64 hex digits>",
        "reference_video": "<64 hex digits>",
        "video_landmarks": "<64 hex digits>"
      },
      "windows": {
        "suit": [0.2, 3.7],
        "non_suit": [0.0, 3.5],
        "video": [1.4, 4.9]
      },
      "calibration_phase": [0.0, 0.15]
    }
  ]
}
```

Each window is seconds from that source's first frame. The three windows must cover the **same action**, including its start and end. `calibration_phase` is a fraction of the annotated action, and must contain at least five clearly observed torso frames in a stable neutral orientation. The tool checks distinct performance/video/FBX identities, hashes, valid windows, and the researcher's independent-reference attestation. It cannot establish matching or reference independence from filenames alone.

```sh
python tools/validation_pipeline.py verify study/trials.json
python tools/validation_pipeline.py score study/trials.json --output study/scores
python tools/validate_motion.py study/scores/paired_scores.csv --output study/primary
```

The scorer supports the observed 60 FPS Rokoko Mixamo, 30 FPS Newton, and 25 FPS Blender skeleton layouts. An unseen skeleton or ambiguous bone mapping is rejected until its adapter is audited. It samples each FBX on its declared native clock and linearly maps each annotated action to 101 phases. For each file, it fits **one constant camera rotation and scale from torso landmarks** over the declared calibration interval. Shoulder-centred coordinates use a fixed median shoulder-width scale. There is no per-frame camera refit or nonlinear time warp in the primary score. Both methods use the exact same reference frames; short reference gaps at most 0.15 seconds are interpolated, longer gaps are missing. At least 80% of phases must show both wrists and shoulders. All trials must pass QC before a paired score table is written.

`study/scores/paired_scores.csv` has one row per **independent performance**: `performance_id,action_id,performer_id,reference_id,metric,suit_error,non_suit_error`. The metric is `wrist_position_error_2d_normalized`: mean Euclidean left/right wrist distance to the reference over shared visible phases, in reference shoulder widths. `qc.json` records file hashes, calibration transforms and residuals, coverage, native FPS, durations and raw-time duration errors. `traces/*.csv` contains phase-by-phase reference and method coordinates/errors; `traces/*.svg` overlays their wrist paths for visual review. Review at least one complete matched trial's overlay before batch inference; inspect flagged calibrations and occlusions for every trial.

`study/primary/primary_lmem.json` reports the geometric mean suit/non-suit error ratio, two-sided 95% interval, one-sided upper bound, random-effect variances, and fit warnings. A ratio below 1 favours the suit. The paired log error ratio is modelled with crossed action and performer random intercepts. The `superiority_supported` field requires an upper one-sided 95% bound below 1; `meaningful_improvement_supported` requires it below 0.80. The 20% threshold is a **provisional study margin**: justify and lock it before the held-out test. A non-converged or unreliable fit does not support a positive claim. Frames are never model rows. A single-performer study cannot support generality across performers.

## Pilot, secondary analysis, and reporting

Start with 8–10 diverse actions, repeated across performers, to confirm matching, axes, video visibility, calibration, and expected variance. Freeze the reference protocol, thresholds, exclusions, action set, and sample-size calculation before a held-out validation study. Keep held-out performances separate from method tuning. Calculate power from pilot variability and the prespecified target effect; do not treat a planning number as a guaranteed sample size.

```sh
python tools/validation_pipeline.py power study/pilot/scores/paired_scores.csv \
  --actions 8 16 32 48 --performers 3 --repetitions 3 \
  --assumed-true-reduction 0.30 --meaningful-threshold 0.20 \
  --simulations 100 \
  --output study/pilot/power.json
```

The assumed true reduction must exceed the meaningful-improvement threshold. If the true reduction is exactly 20%, a one-sided test of **more than 20%** improvement cannot have high power, regardless of sample size.

```sh
python tools/validation_pipeline.py floa study/scores --output study/floa.json
python tools/validation_pipeline.py spm1d study/scores --output study/spm1d.json
python tools/validation_pipeline.py dtw study/scores --output study/dtw.json
```

Functional limits of agreement are action-specific signed image-plane residual curves, with pointwise bias and 1.96-SD limits. Bootstrap intervals resample whole performer clusters, retaining repeated performances together. They describe bias and spread; they are not a superiority test. SPM1D tests paired, performer-averaged error curves within a homologous action, requiring five independent performers and at least 70 consecutive common phase samples. Its phase clusters are exploratory; control multiplicity before making claims across many actions. Neither method pools incomparable actions into a single waveform.

The constrained DTW sensitivity uses **one shared path for both wrists** and limits phase displacement to 10% of the action. It cannot replace the unwarped primary score or original-time duration analysis because time warping can conceal timing errors.

The toolkit currently reports wrist position and action duration. Handshape, face, transition quality, and ISL comprehension **remain separate outcomes** and must not be inferred from these wrist scores. Add each only with a validated reference measurement and mapping. Blinded fluent-ISL evaluation is required for linguistic claims. Report all exclusions, missing/occluded coverage, action and performer counts, confidence intervals, and negative findings alongside any supported improvement.

## Single-performance case study

Use the additive `case-study` command for one matched physical performance. It compares the
original MotionCaptureFBX and oldFBX against estimated video landmarks and reports **statistical
equivalence not established**. It does not run the population LMEM or treat frames as independent
replications. The repository example is `study/trials_torsofree.json`, relative to the repository
root. Its historical score directories remain unchanged.

Install `requirements-validation-video.txt`, then run from the repository root using the Python
that runs your backend (the example below uses the root `.venv`):

```sh
.venv/bin/python backend/tools/validation_pipeline.py extract-video videos/action.mp4 \
  --pose-model study/models/pose_landmarker_full.task \
  --output study/landmarks/action_pose.csv --include-elbows
.venv/bin/python backend/tools/validation_pipeline.py verify study/trials_torsofree.json
.venv/bin/python backend/tools/validation_pipeline.py case-study study/trials_torsofree.json \
  --output study/action_case_report
```

Extraction produces an eight-joint CSV plus `action_pose.metadata.json`. After re-extraction,
update the manifest's landmark hash and `case_study.video_metadata_sha256` using the `hash`
command. Each report must use a fresh output directory. On macOS the MediaPipe native task can
require access to graphics services even with the CPU delegate selected; an abort inside a
restricted environment requires rerunning extraction where those services are available.

The manifest keeps the existing trial schema and adds a top-level `case_study` object:

```json
{
  "video_metadata": "landmarks/action_pose.metadata.json",
  "video_metadata_sha256": "<actual metadata SHA-256>",
  "pose_model": "models/pose_landmarker_full.task",
  "review": {
    "tracking": "sampled",
    "boundaries": "provisional",
    "calibration": "provisional"
  },
  "review_notes": ["Document actual review and remaining measurement limitations."],
  "synchronization": {
    "suit": {"clock_verified": false},
    "non_suit": {"clock_verified": false}
  }
}
```

Only mark a review field `reviewed` after completing that review. Pairing is a human attestation,
not something the program infers. The current pairing field records the user's confirmation in
Codex. Reference tracking was inspected on eight sampled frames; exhaustive reference validation,
source-window correspondence, and the physical playback speed remain unresolved.

For **each** source, a verified synchronization entry uses a reviewed physical event and explicit
clock evidence, for example:

```json
{
  "clock_verified": true,
  "clock_evidence": "<how the source clocks were verified>",
  "event": {
    "description": "<matching physical event>",
    "reviewed": true,
    "video_seconds": 1.0,
    "fbx_seconds": 0.2
  },
  "video_seconds_per_fbx_second": 1.0
}
```

The numeric example is illustrative, not an annotation for ACTION. Mapping uses
`fbx_time = event_fbx + (video_time - event_video) / rate`. A non-unit rate also needs
`rate_evidence` documenting the export or recording-speed change. Do not estimate synchronization
or rate by minimizing the evaluation wrist error. Until both mappings are verified, synchronized
scores and timing-tolerance results remain indeterminate. Duration sensitivity uses the mapped
reference-video clock; it is not physical milliseconds when that video clock is slowed.

The report converts image-normalized coordinates to pixels before shoulder-width normalization.
It measures shoulder-relative 2D position, not whole-body translation or absolute 3D position.
One fixed camera rotation/scale per source is fitted only from torso joints. Multiple initial
orientations expose competing calibrations: solutions within 0.005 shoulder widths of the best
torso RMSE are retained, and target-error spread above 0.01 flags unresolved sensitivity. These
settings are numerical sensitivity diagnostics, not scientifically justified equivalence bounds.
Calibration is modelled as scaled orthographic projection; perspective, tracking uncertainty,
and calibration ambiguity remain limitations. The original skeleton proportions are preserved.

The separately labelled phase-normalized comparison stretches each action to 101 phases, so its
position scores do not measure speed agreement. Both FBXs use the same observed reference samples
for shoulders, wrists, and elbows. Confidence must be at least 0.70; gaps above 0.15 seconds are not
interpolated; at least 80% of phases must observe every target joint. Per-joint mean, median, P95,
signed coordinate bias, and projected elbow-angle errors are reported. Positive
`oldFBX error − MotionCaptureFBX error` favours MotionCaptureFBX; percentage reduction divides by
oldFBX error. Per-fit metrics and score ranges expose uncertainty rather than selecting the camera
that minimizes wrist error.

Outputs are a self-contained `report.html`, `summary.json`, CSV traces, and SVG/PNG plots. The HTML
contains the reference review images, trajectory overlays, position/angle errors, timing diagnostics,
and all provenance. Exploratory position thresholds and timing thresholds describe sensitivity;
no threshold is used to declare equivalence. No p-values or population confidence intervals are
reported. FBX parsing runs in an isolated worker that retains native wrapper owners, writes copied
arrays, then exits without invoking faulty ufbx 0.0.5 destructors; worker faults and timeouts become
validation errors.

### Camera sensitivity diagnostic

The report also applies a fixed frontal, upright-view assumption to both native skeletons. Shoulder direction and world up define the camera; hip aspect ratio and wrist/elbow residuals are not optimized. This diagnostic does not replace torso-calibrated primary scores or establish capture accuracy. Its projected target coordinates are included in trace columns prefixed `frontal_assumption_`.

### Upper-body action shape (case report v3)

The additional `action_shape` section is exploratory. It compares projected
shoulder tilt, torso lean, upper-arm/forearm direction and elbow bending. It
uses unit directions/angles rather than raw segment lengths. Camera fits still
come from torso calibration, so proportions can influence projection. Torso
and shoulder scores are partly in-sample calibration diagnostics.

A single monotone DTW path per FBX uses the mean of four arm-direction angular
residuals, with steps (1,1), (1,2), (2,1) and a ±10% phase band. Intermediate
points are included; both endpoints and every frame are represented. The same
path applies to all body regions and alternative camera fits. Per-video-frame
means give each reference sample equal weight. This explicitly optimizes visible
shape similarity and cannot establish timing accuracy. `action_alignment.csv`
records every match. Original position and synchronized scores remain available.
Projected segments shorter than 0.05 shoulder widths have undefined direction
for scoring. Region scores require 80% common usable reference samples across
both methods and all admitted camera solutions. Missing scores are never zero.

Optional hand model: configure `SIGNSURE_ANALYSIS_HAND_MODEL` (default
`study/models/hand_landmarker.task`). Official model:
https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
Downloaded model SHA-256 for the October 2026 audit:
`fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1`.
No video leaves the machine. Pose extraction writes a hashed `.upper.npz`
sidecar with all pose landmarks and anatomically associated hand landmarks.
Hand detection uses 0.70 thresholds and missing-hand crop fallback (radius 0.60
reference shoulder widths). Assignment must be unique within 0.35 widths of the
pose wrist and at least 0.10 widths closer than the opposite wrist. Handedness
classification confidence is not used as landmark confidence. Projected finger
segments below 3 pixels are rejected; estimated hand landmarks require review.
Model and source hashes are checked before hand scoring. Hand mappings to
Mixamo chains are provisional, not a claim of anatomical 3D ground truth.

Native finger diagnostics independently measure 15 3D bend-angle excursions
per hand on original FBX frames inside the selected action. The 1° flag means
"effectively fixed bends" and is not an agreement tolerance. More articulation
is not automatically better capture accuracy. Native curves are available in
`finger_animation_traces.csv` and `finger_animation.svg`.

Head/neck and individual spinal joints are explicitly unassessed: video
nose/ears do not correspond directly to FBX head/neck pivots. Torso lean is only
a torso proxy. No complete upper-body accuracy or linguistic accuracy claim is
made. Gloves/occlusion may prevent all finger reference scores, even though
native finger articulation can still be inspected.

Method references: Google's [Hand Landmarker documentation](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker)
and Müller's [DTW tutorial](https://www.audiolabs-erlangen.de/resources/MIR/FMP/C3/C3S2_DTWbasic.html).

## Two-view single-take equivalence (statistical_equivalence profile)

Tests one FBX against two simultaneous phone videos of the **same performance**. The claim is
conditional: *for this recording*, the FBX agrees with the two-view video within the margin,
beyond what the video's own measured error explains. It says nothing about other performers,
signs or sessions.

### Recording
- Front phone facing the signer; second phone **70–90°** to the signing-hand side (at least 30°),
  same height, 2–4 m away, both arms visible in both views. Neither phone moves between
  recordings. 60 fps, shutter 1/500 s or faster, focus/exposure/lens locked, stabilisation off.
- Compute the suit angle from the raw suit skeleton where possible, and record a static pose plus
  a slow elbow bend before and after the take (definition offset and suit drift).
- Start both phones before the suit; **hold still ~1 s before and after the sign** (these frames
  measure detector noise). Optional, recommended: a separate noise recording with the same
  unmoved phones — hold still 10 s, then move the arms slowly for ~10 s.

### Run
```
python tools/single_take_equivalence.py --front front.mp4 --oblique side.mp4 --fbx sign.fbx \
    --output results/sign [--focal-35mm 26] [--noise-front nf.mp4 --noise-oblique no.mp4]
```
Or choose *Statistical Equivalence — two views of one take* on the Analysis page. Expect
~3 min of pose extraction per 4K video (six test-time augmentations) plus ~1 min of testing.

The app and CLI use the same standard protocol for every sign. Use measured camera focal lengths
and noise recordings from the capture setup when available. The sign name is a display label.
The standard run uses the registered sign window, pre-sign hold correction, joint set, margins
and testing order, with five pose augmentations and 1,000 Monte Carlo draws. A coverage refusal
is the standard outcome for that take. A group percentage requires every registered measure to
have a usable score. Individual measurements remain available in completed reports.

Custom reconstruction or sampling settings require the CLI's `--exploratory` flag. Use a
separate output directory for those experiments. New reports and statistical refusals record
the run mode, protocol version and SHA-256 of the registered rules. Compare standard runs
from the same version and rules hash. Historical reports lack this provenance.

### Method
1. RTMW keypoints per view with five test-time augmentations (mirror, box scale, box shift).
2. Board-free self-calibration from body keypoints: multi-start from 20–90° yaw plus
   bone-length constancy; focal length with a 15% log-normal prior. The FBX is never used.
3. Detector noise (px, AR(1)) from still frames, at its 95% upper confidence bound, and never
   below the augmentation spread during the sign.
4. Monte Carlo (parametric bootstrap) of the whole chain — noise, re-fitted calibration,
   triangulation, 6 Hz filtering, elbow angles — for this exact sign.
5. Angles: elbow flexion, shoulder elevation, shoulder abduction proxy and wrist deviation per
   side, plus trunk twist — unsigned segment-to-segment angles (`app/validation/angles3d.py`).
   The hand direction for wrist deviation runs from the wrist to the centre of the index-to-pinky
   knuckles (MCPs), on the video (four RTMW hand keypoints) and the FBX (`Hand*1` bones) alike;
   one knuckle 3–4 cm from the wrist made the angle too noisy (pre-registered 2026-10-30).
   **Offset rule (pre-registered 2026-10-30):** each angle's constant definition offset is the
   mean video−FBX difference in the still hold before the sign, subtracted from the sign window and
   re-estimated in every Monte Carlo draw; raw RMS is always reported alongside.
6. Claims, alpha = 0.05 per tail: **RMS difference < margin (primary; ±15° for every angle,
   prespecified with its justification in `app/validation/equivalence_margins.json`)**. The overall
   decision uses **fixed-sequence testing** (Maurer, Hothorn & Lehmacher 1995) in the
   pre-registered `testing_order`: trunk → shoulder elevation pair → shoulder abduction pair →
   elbow pair → left wrist → right wrist, each at full alpha (a pair must pass on both sides);
   testing stops at the first group that does not pass. Every angle confirmed before the stop is
   claimed with familywise error ≤ 5%, so one hard-to-measure late angle no longer voids the
   others. Overall: EQUIVALENT (all), PARTIALLY EQUIVALENT (confirmed angles listed), or the first
   group's own decision. A near miss (upper bound a little over the margin) stays INCONCLUSIVE for
   that angle; margins are never widened after seeing data. The RMS is formed after
   removing the Monte Carlo's systematic bias (noise makes flexion read high) but keeps the
   noise-variance inflation, so its upper bound stays conservative in both error directions. Secondary: mean difference within ±margin, and a
   simultaneous whole-curve band. Each must also pass the matching check across augmentation
   replicates (spm1d TOST for the curve).

### Operating characteristics at the prespecified ±15° margin (simulation, 2026-10-29, after fixes)
Right elbow, 20 takes per row: no error at 3 px → RMS passes 1.00; true +15° → 0.00; true RMS
16.1° from a negative error at 3 and 4.5 px → 0.00, with the RMS upper bound covering the truth in
every take (before the bias fix it covered only 0.64–0.72 for negative errors). At 3 px a true
difference of +8° passes 0.93 and +11° 0.05, so a pass needs a true suit–video RMS of about 9° or
less. The whole-curve band needs about 1 px; the mean claim passes cancelling errors and its
interval under-covers (0.75–0.85 of nominal 0.90). Full analysis:
`reports/Single take equivalence at 15 degrees.md`.

### Earlier operating characteristics at a ±5° margin (before the bias fix)
P(EQUIVALENT) for the right elbow, 40–80 takes each, ±5° margin:

| detector noise (1080p px) | true diff 0 | true RMS = margin (const) | true RMS = margin (sine) | 0, motion noise 1.5× rest |
|---|---|---|---|---|
| 1.5 | RMS 0.96 · mean 1.00 | RMS 0.00 · mean 0.03 | RMS 0.00 · mean 1.00 | RMS 0.29 |
| 3.0 | RMS 0.00 · mean 0.94 | RMS 0.00 · mean 0.00 | RMS 0.00 · mean 0.95 | RMS 0.00 |

The RMS claim never passed at the margin. The mean claim passes cancelling errors (sine row), so
it is reported but not primary. The whole-curve band never passed (frame-level video error is
2–5°). Mean-interval coverage falls to ~0.73–0.79 when detector noise in motion exceeds the
noise at rest (1.5×), the method's main untestable assumption; a noise recording that includes
slow movement mitigates it.

## SynthPose shoulder joint centre (pre-registered 2026-12-15)

`single_take_job.shoulder_point_rule` reads `shoulder_point` from `equivalence_margins.json`
(`{"source": "synthpose_acromion", "centre_offset_fraction": 0.17}`, added 2026-12-15). Confirmatory
only for takes analysed after the commit that adds it; Hi, Three and Two were seen before, so applying
it to them is exploratory. Both shoulders become SynthPose acromion markers moved
down to the joint centre in every reconstruction (observed, Monte Carlo draws, replicates), via the
same `adjust` hook as the positional offset rule. The 0.17 share is provisional (a clinical-model style
offset), not fitted to Hi, Three or Two.

Exploratory re-run on Hi, Three, Two (2026-12-16, `validation/validation-results-shoulder/`, old results in
`validation/validation-results/`): right shoulder **abduction** improved (Two 11.5 → 3.8°, Three 11.7 → 6.0°,
Hi 25.7 → 23.8°) but right shoulder **elevation**, the angle that stopped all three, did not (Two
18.6 → 16.9°, Three 17.3 → 16.3°, Hi 18.0 → 20.7°), so every sign still stops at the shoulder group.
Agreement score: Two 80.2 → 82.3, Three 67.6 → 66.3, Hi 69.4 → 69.4. Elevation and trunk twist are
the angles that use the hips (trunk axis, hip line), and the far hip is often lost or misplaced by
the side phone (rebuilt in 34–81% of the sign in the separate-take runs), so the remaining elevation
error may come from the hips rather than the shoulder point (hypothesis, not tested).
Bug fixed during the run: `shoulder_centres` lost the shoulder whenever a hip was missing; a frame
without hips now borrows the trunk direction of its neighbours (regression test). Open issue: on Three
one of the five pose replicates lost a hip through the whole pre-sign hold, so its elevation and
trunk-twist offsets are undefined, the replicate check has no bounds, and the RMS-equivalent trunk
twist (4.1°) turns INCONCLUSIVE, making the whole take INCONCLUSIVE (with the RTMW shoulders the
calibration differed slightly and the hip held). Not changed: dropping a failed replicate would be a
protocol change made after seeing the data.
Hip hypothesis tested 2026-12-16 (diagnostic, scratch only): elevation and trunk twist measured
against a fixed trunk axis (take-median hip offset from the shoulder midpoint, identically for suit and
video) changed right shoulder elevation by ≤ 1.4° (Two 16.9 → 16.2°, Three 16.3 → 14.9°, Hi 20.7 →
19.8°): the hips are **not** the cause (Three's trunk twist became EQUIVALENT again, confirming that its
INCONCLUSIVE came from the lost replicate hip). The remaining error is a range difference: after the
hold offset the video's right shoulder elevation covers only ~60% of the suit's change (Two 34° vs 50°,
Three 37° vs 52°; slope 0.61–0.62; Hi 0.32), and the signing hand's largest disagreement is height
(20–27 cm "up" vs 3–12 cm lateral/forward). The front phone sees height directly, so this points at
the suit raising the upper arm further than the video sees, or at the video under-reading a raised
arm. **Decided by the image-space overlay (2026-12-17, exploratory):** the suit projected onto each
phone (camera fitted without the right arm) at peak elevation (suit 55–57°) lies on the real arm in
the side view (elbow within ~3 cm, wrist ~4 cm; `validation/validation-results-shoulder/{Two,Three}/image-space/
peak_elevation_overlay.jpg`), and the image-plane right upper-arm direction agrees to 3–8° RMS in
every view of all three signs (`validation/validation-results/*/image-space/image_space.json`). The suit's arm
direction therefore matches what each camera sees; the 16–20° elevation error is introduced by the
two-view 3D reconstruction (board-free calibration, 48–61° baseline), which under-reads a forward-raised
upper arm. The suit's upper-arm bone is also shorter than the signer's (suit elbow ~8 cm high in the
hold), which does not affect angles.

## 3D movement similarity of separate performances (exploratory)

Analysis page → *3D movement similarity*, `analysis_mode=separate_take_3d`, code in
`app/validation/separate_take.py`, settings in `app/validation/separate_take_scoring.json`
(`separate-take-3d-v1`, provisional references). Plan: `docs/separate-take-3d-similarity-plan.md`.

- Inputs: front + side video of performance A, suit FBX of a separate performance B of the same sign,
  optional front + side video of a third performance C (the signer's own repetition baseline).
- Independence: `video_take` never sees the FBX and `suit_take` never sees a video; each finds its own
  sign window, still hold, signing hand, held handshape, rest correction and noise model.
- Matching: dynamic time warping on smoothed elbow/shoulder angles and paths (band 30%), 101 pairs
  spread by movement, so speed and hold length do not shift the match.
- Per take (no data from the other take): paths from the own shoulder in own-arm-length units (suit
  and video shoulder placement and proportions differ: Two upper arm 0.41 vs 0.73 shoulder widths);
  elbows, wrists and palms relative to the own still hold (palm definitions differed 27–50° at rest); a hip
  the two phones disagree on is rebuilt from the rigid trunk.
- First real take, `validation/ValidationDataset2/Two` (new two-phone performance vs the suit's earlier Two.fbx):
  **66 / 100** (paths 18.2, posture 19.7, palm 12.6, handshape 15.8; 58–73 across the ×0.75–×1.25
  references; wrist deviation also corrected from each take's own hold).
- **Sign-parameter score (headline, added 2026-12-15 after Two):** the four manual parameters per hand
  over each take's own **main part** (signing hand at ≥80% of its furthest distance from rest):
  handshape (HaMeR vs suit), location (wrist from the own shoulder, 0.15 arm lengths), palm orientation
  (relative to the own hold, 20°) and movement **inside** the main part (motion faster than 1.5 Hz, edges
  trimmed 0.2 s; size 25%, axis 20°). Approach, return, speed, timing and coordination are left out.
  A sign that holds still in its main part in both takes has no movement parameter; the total is
  rescaled from 75 to 100. Two (held sign; man's video vs woman's suit FBX, two signers): **60 / 100**
  (handshape 15.8, location 16.1, orientation 12.8 of 25 each; 50–68 across ×0.75–×1.25);
  frame-by-frame 66. Held-pose frames showed the gap is signer style (hand close to the body, palm
  forward vs reaching forward, palm turned). The fixes above were made after seeing this take; the mode stays exploratory.
  Same settings, run 2026-12-16 (both FBX are again the woman's earlier captures): **Three 62 / 100**
  (handshape 18.2, location 14.7, orientation 13.6; 49–71; right pinky 67° apart; frame-by-frame
  64–80) and **Hi 55 / 100** (handshape 17.7, location 8.8, orientation 15.4, movement 12.9; 45–63;
  right hand 0.25 arm lengths away, right palm 27°, right thumb flexion 32°; frame-by-frame 68–80; side
  phone only 48° from the front). The man waves about three times inside the main part, the suit
  performance does not. **Arm-swing movement check (2026-12-16, after Hi):** the first run called Hi
  "held" because the wave (~1.5 Hz) moved the wrist path 0.044 arm lengths, no more than the man's
  still left hand's video noise (0.043). A hand now also counts as moving when an arm angle (shoulder
  elevation/abduction, elbow, wrist deviation) swings ≥ 4° faster than 1.5 Hz inside the trimmed main
  part (`still_angle`; every held performance read ≤ 2.6°, the Hi wave 6.6°). Movement items are the
  swing size (share of the larger, 25%) and the joint pattern of the swing (angle between the two
  takes' per-joint swing vectors, 20°; one-sided movement scores as 40°). Two and Three are unchanged.
  **Repetition baseline, Two (2026-12-16):** the man recorded Two twice (`TwoFront1/Side1`,
  `TwoFront2/Side2`). Sign parameters: man take 1 vs take 2 **92 / 100** (86–95; handshape 24.3,
  location 20.6, orientation 23.9), suit vs take 1 **60** (50–68), suit vs take 2 **59** (49–68);
  frame-by-frame 84–96 vs 66 and 67. The suit score is stable across video takes but well below the
  signer's own repetition. The same items differ against both takes (right ring 38°, pinky 34°,
  middle 17–18°, right palm 37°, thumbs 21–28°), i.e. a systematic difference between the woman's
  suit performance and the man, not video noise. In the same-take analysis of the woman's Two the suit
  matched her own video's HaMeR pinky to 5.1°, so the ring/pinky gap is most likely signer style; the
  ~22° thumb matches the known glove thumb residual. Results: `validation/ValidationDataset2/Two/results-take1-with-take2/`,
  `results-take2/`.
- Score: four categories × 25 points (paths in shoulder widths, posture, palm orientation, HaMeR 3D
  handshape), `similarity.score` per item; missing items give a range; sensitivity at ×0.75/×1/×1.25.
  Video noise inflation is estimated (200 simulated re-measurements) and removed from each RMS.
- Only the elbow angles are rest-corrected (each take against its own hold); shoulder angles are not.
- Video shoulders are SynthPose acromion markers moved 0.17 shoulder widths down the trunk axis to the
  joint centre (`anatomical_points.shoulder_centres`, setting `shoulder_point`); if SynthPose cannot run
  the RTMW top-of-shoulder point is used with a warning. Adds ~30 min per new video (cached).
- Tested on synthetic bodies (`tests/test_separate_take.py`) and one real independent set (Two above). The brief's worked example (69.4 / 81.2 / 87.5) has not
  been reproduced: its reference values are not in this repository. Never word the score as suit
  accuracy: the signer's variation between performances is included.
