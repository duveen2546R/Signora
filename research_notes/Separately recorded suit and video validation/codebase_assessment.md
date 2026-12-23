# Codebase assessment: validating a suit FBX against a separately recorded video of the same sign

Scope: what in `backend/app/validation/` and `backend/tools/` breaks, stays valid, or is missing when the
suit take and the two-phone video are **different performances** of the same sign. Read-only review of
the repository on 2026-12-15 (working tree at `6185325` + uncommitted changes). Sources are repository
paths with line numbers. No code was run.

**Framing: the repository already has a separate-take concept, but only a descriptive one.**
- `recording_relationship` takes the values `same_performance`, `separate_repetitions` or `unknown`
  (`backend/app/api/v1/analysis.py:64-99`; `backend/app/services/analysis_worker.py:453-468`;
  `backend/app/validation/trials.py:90-99`; `frontend/src/analysisForm.js:62`;
  `frontend/src/pages/Analysis.jsx:528`).
- Separate or unknown takes go to descriptive 2D "movement similarity" (`case_study.py:714-720,1082,1200`).
- They are blocked from synchronised scoring and from the LMEM: "Separate or unverified performances cannot
  enter matched accuracy scoring or LMEM" (`trials.py:99`).
- `backend/VALIDATION.md` ("Website recording relationship and validity") says a capture-accuracy study
  needs a synchronised reference of *each* captured take.
- `docs/recording-checklist.md` requires all three files to come from the same performance.

So the open question is what a **confirmatory** separate-take mode would need beyond the existing
movement-similarity path. The statistical single-take pipeline (`single_take_job.py` →
`conditional_equivalence.evaluate_conditional`) has no separate-take mode at all.

## Q1. Which steps depend on suit and video being the same performance, and what happens if they are fed separate performances?

### Takeaway
Every step that links the video to the FBX assumes one performance:
- FBX↔video lag
- applying the FBX-defined sign window and hold to the video
- the pre-sign-hold offset
- paired frame-by-frame differences
- the Monte Carlo error model
- the RMS TOST estimand

The most dangerous failure is a silent one. `estimate_lag` always returns a lag, so separate takes would get a plausible but meaningless alignment and a "disagreement" that mixes repetition variability with measurement error.

### Cited Findings

**Module-by-module table**

| Step / module | Same-performance dependency | Behaviour with separate takes | Verdict |
|---|---|---|---|
| Phone↔phone coarse sync `multiview.synchronise` / `estimate_lag` (`multiview.py:115-136, 369-389`) | Both phones film the same moment | Still valid if both phones record the same video take | Reusable |
| `refine_lag` (`multiview.py:392-415`) | Geometric consistency between the two *video* views only | Valid (video-only) | Reusable |
| Self-calibration `calibrate_pairs` / `session_calibration` (`multiview.py:223-331`; `conditional_equivalence.py:221-248`) | Body keypoints seen in both views; "The FBX is never used to place the cameras" (`multiview.py:3-6`) | Valid (video-only) | Reusable |
| Triangulation, gap fill, 6 Hz filter `triangulate_take`, `lowpass` (`multiview.py:418-435, 353`) | None on the FBX | Valid | Reusable |
| FBX↔video lag: `estimate_lag(wrist_speed(fbx), wrist_speed(video))` (`conditional_equivalence.py:1032-1036`; `multiview.py:575-580`) | Assumes one movement seen twice | `estimate_lag` takes the argmax of a cross-correlation over ±2 s (`max_lag_s=2.0`, `multiview.py:115,124-128`). It has no quality threshold and never raises. Separate takes get *some* lag, and the cross-take offset can exceed 2 s and be clamped. The lag stays fixed across all Monte Carlo draws (it is computed once before the loop, `conditional_equivalence.py:1032-1036`), so no uncertainty is propagated | **Breaks silently** |
| Sign window `sign_window(motion)` from the FBX alone (`multiview.py:503-517`; `equivalence_margins.json` `sign_window_rule`) | The FBX window is applied to the video through the lag (`conditional_equivalence.py:1037-1038`) | The window function itself is valid per modality. Applied across takes, the video window lands on the wrong frames, and repetitions differ in duration | Needs a video-side window plus a time normalisation |
| Pre-sign hold `rest_window` and offset rule `_apply_offset` (`multiview.py:520-529`; `conditional_equivalence.py:281-287`; `equivalence_margins.json` `offset_rule`) | Offset = mean(video − FBX) over the shared still hold, read as the *definition* difference between suit bones and keypoints | Across takes the hold difference = definition offset + difference in rest pose between repetitions. The two cannot be separated from one pair | **Invalid as pre-registered** |
| `offset_check` post-hold stability (`conditional_equivalence.py:571-586`; margins `offset_check`) | Same | Would flag any change in rest pose between takes as "offset unstable" | Invalid |
| Paired differences `_measure` / `_differences` (`conditional_equivalence.py:264-279`) | Frame t of video ↔ frame t of FBX | Compares different movements frame by frame | **Invalid** |
| Monte Carlo error model (`conditional_equivalence.py:1015-1025`, `still_mask`, `estimate_keypoint_noise`, `replicate_keypoint_noise`, calibration refits) | Only *video* keypoint noise and calibration are randomised. The FBX is a fixed truth (module docstring, `conditional_equivalence.py:1-19`) | Variation between repetitions is not in the model. Any repetition difference counts as suit–video disagreement and pushes RMS up | **Estimand mismatch** |
| RMS TOST `conditional_tost` / `_rms_bounds` (`conditional_equivalence.py:334-421`) | Estimand = RMS discrepancy for *this realised movement* | The statistic still computes, but it answers "suit take A vs video take B", which mixes system error with performer variability | Invalid as a system-agreement claim |
| Replicate spm1d / FLoA (`conditional_equivalence.py`, `replicate_spm_tost`, `functional_limits`) | TTA replicates of the *same* video, compared against the same FBX | Same confound | Invalid |
| `fingers.py` triangulated handshape, `_hand_on_fbx_clock` (`conditional_equivalence.py:783-806`) | FBX lag; held frames from the FBX (`fingers.held_frames`, `fingers.py:77-99`) | Wrong frames | Invalid as wired |
| `fingers_front.py` (`global_alignment` / `suit_placement`, `fingers_front.py:49-125`) | One similarity fit of the suit skeleton onto *this* video reconstruction over the sign | Placement is meaningless across takes | **Invalid** |
| HaMeR `hamer_finger_section` (`hamer_reference.py:62-106`) | Refuses without `fingers_front.suit_placement` (`hamer_reference.py:70-72`). Frame picks come from FBX held times (`_held_times(report)`) | Fails or picks the wrong frames | Invalid as wired |
| HaMeR `score_3d` (`hamer_reference.py:109-155`) | Needs only the suit's 3D hand at a time, through `suit_hand_3d_at`, which `single_take_job._hamer_section` maps with `fbx_lag_s` (`single_take_job.py:72-79`) | The core comparison (angles from 3D joints, "no placement or projection") is take-independent | **Reusable core**; the wiring must change |
| `orientation.py` SO(3) errors, offset from the pre-sign hold (`orientation.py:122-149`) | Hold offset in the segment frame | Same confound as the angle offset | Invalid as wired |
| `signing_space.location_report` (`signing_space.py:1-15, 43`) | Hold offset plus paired frames | Same | Invalid as wired |
| `elastic.elastic_compare` (`elastic.py:115-146`) | Video already on the FBX clock (`elastic.py:13-15`). Both curves are interpolated with one `native` grid built from the FBX curve's length (`elastic.py:125-127`), and one `duration_s` (the FBX window) sets the warp band and `shift_ms` | Fails on curves of different lengths, because `np.interp` raises when xp and fp differ in length. Each modality must first be resampled onto PHASE on its own grid, and the rules must say which duration counts. Other limits: `MAX_SHIFT_S=0.25` (`conditional_equivalence.py:552`), slopes 1/3–3 (`elastic.py:31`) | Core SRVF/DP reusable after a small change (see Q3) |
| `similarity.py` score (`similarity.py:36-204`) | Restates the RMS results as "suit–video agreement" | Mechanically reusable, but the label would be wrong | Reuse only under a new name/scope |
| `angles3d.joint_angles` (`angles3d.py:41-60+`) | None: unsigned segment-to-segment angles, "frame-, scale- and handedness-invariant" (CLAUDE.md; `equivalence_margins.json` `angles_rationale`) | Valid on each modality separately | **Reusable** |
| `fbx_motion` loading, `trim_glitches`, `knuckle_centre`, `finger_points` | Per-file | Valid | Reusable |
| `preflight.py` (`preflight.py:77-117`) | Checks the FBX sign window and hold (lines ~96-116 in the file). `find_inputs` expects one folder with front/side/FBX (`preflight.py:26-49`) | Per-file checks are reusable. The folder layout assumes one take | Extend |
| `validate_signs.py` / `run_single_take` | One folder = one take; status key includes `rules_sha256` of `equivalence_margins.json` (`validate_signs.py:83,134,236`; `single_take_job.py:178-184`) | Wrong unit of analysis | New driver needed |
| `case_study.py` movement similarity (`case_study.py:711-720, 1082, 1200`) | Already handles `separate_repetitions`: synchronised mode is `not_applicable`, phase-normalised descriptive 2D only | Works, but single-camera, 2D and descriptive | Existing descriptive fallback |
| `mixed_effects.py` / `power.py` (`mixed_effects.py:1-6`; `power.py:13-30`) | One row per independent performance; frames never rows; crossed action/performer random effects | Built for a between-performance design (paired suit vs non-suit errors against one video each) | Prior art for a repeated-takes design |

**Supporting statements**
- `elastic.py:13-15`: timing is *local* because "a constant delay is absorbed" by the global lag, "the devices share no clock".
- The pre-registered offset rule defines the offset as "the mean video-minus-FBX difference over the still hold before the sign … re-estimated inside every Monte Carlo draw" (`equivalence_margins.json`, `offset_rule_rationale`).
- The method-validity report reframes the estimand as "the RMS … discrepancy between suit and video *for this realised movement*. The randomness comes from the measurement process, not from frames treated as samples" (`reports/Single take equivalence method validity.md:9`).

### Inferences
- With separate takes, the observed difference curve is roughly D(t) = (definition offset) + (suit error) − (video error) + (performance B − performance A)(t) + (misalignment)(t). The current pipeline's error model covers only the video error term (plus calibration). The RMS upper bound would therefore be anti-conservative *as a statement about variability* and uninterpretable *as a statement about system agreement*. In practice it would mostly produce NOT EQUIVALENT or INCONCLUSIVE driven by performer variability.
- Wrist-speed cross-correlation will usually still find a peak between two repetitions of a short sign, because the speed profiles have similar shapes. The result is not obviously wrong, which makes it worse. A separate-take mode must disable `estimate_lag` between FBX and video, or replace it with explicit per-modality windowing.
- The ±2 s clamp means a recording whose video starts more than 2 s before or after the FBX sign onset is aligned at the boundary. A coarse window-based registration (each modality's own `sign_window`) has to come first.

### Gaps
- No experiment in the repository measures what `estimate_lag` returns on genuinely separate repetitions; its behaviour is inferred from the code.
- The code does not say how large rest-pose differences between repetitions are for this performer. It decides whether the hold offset is usable across takes.

## Q2. Can the two-phone video still be self-calibrated and triangulated on its own? Can a single phone be used?

### Takeaway
Yes, for two phones. Phone↔phone sync, `refine_lag`, self-calibration, triangulation, filtering, the video-noise model and `joint_angles` are all video-only, and `multiview.reconstruct` already exists as a self-contained "two views → 3D joints" function. A single phone supports only image-plane or monocular-model measures (HaMeR hand, front-view fingers, 2D `case_study`), not the pre-registered 3D arm angles.

### Cited Findings
- `multiview.reconstruct(first, second, K1, K2, …)` syncs the second view to the first, self-calibrates, refines the lag and triangulates with no FBX argument (`multiview.py:438-470`). The FBX enters only later, in `evaluate_take` (`multiview.py:555-617`) and `evaluate_conditional` (`conditional_equivalence.py:1030-1040`).
- Camera placement is FBX-free by design: "The FBX is never used to place the cameras: fitting the cameras to the skeleton under test … would bias the result toward agreement" (`multiview.py:3-6`).
- Video keypoint noise is estimated from still frames in the video itself or in a noise recording (`conditional_equivalence.py:1015-1022`; `recording_noise`, `estimate_keypoint_noise`, `replicate_keypoint_noise`). It needs no FBX.
- The focal rule takes K from iPhone metadata and holds it fixed (`equivalence_margins.json` `focal_rule`). This is per video and transfers unchanged.
- Single-view components already exist:
  - HaMeR on the front view (`hamer_reference.py`; `run_hamer`)
  - `fingers_front.py`, front view only, though its suit placement is same-take
  - `case_study.py`, single camera, 2D. VALIDATION.md: "A single camera supports **image-plane (2D)** wrist accuracy … not 3D millimetre ground truth."
- `smplx_fit.py` fits one SMPL-X body to *both* phones at once using the pipeline's own self-calibration (`reports/SMPL-X body fit.md:8-12`). It is exploratory and two-view, so it is not a monocular solution as implemented.

### Inferences
- A separate-take mode can call `session_calibration` + `triangulate_take` + `lowpass` + `joint_angles` on each video take, and `fbx_motion` + `joint_angles` on each suit take. This produces per-modality angle curves on their own clocks.
- The video Monte Carlo (noise draws + calibration refits) can stay as is, to give *per-take video measurement uncertainty* for each video-derived curve. Repetition variability must then be added as a separate component.
- A single phone would lose triangulation. 3D arm angles would need a monocular 3D lifter or a body model (SMPL-X or similar), which is unvalidated here. The handshape could still use HaMeR's camera-frame 3D joints, which `score_3d` already uses.

### Gaps
- `depth.py` and `smplx_fit.py` were not read in detail. Whether either can run monocularly is unverified.
- No repository evidence on monocular 3D accuracy for these angles.

## Q3. Which existing measures remain meaningful across separate performances?

### Takeaway
Of the existing measures, the best candidates are:
- the **held-handshape comparison** (HaMeR 3D `score_3d` vs the suit's 3D hand over each modality's own held frames, compared as distributions)
- **key-pose / hold angles** and **ranges of motion** computed per modality
- **elastic shape-after-alignment** (with a looser warp)

Timing becomes mostly a performer property, so it is not a system-agreement claim. The similarity score must be relabelled.

### Cited Findings
- **Elastic timing.** Timing is already only *local* (`elastic.py:13-15`). The timing claim is the FBX-speed-weighted RMS shift, and noise alone gives 25–50 ms weighted and a 55–170 ms maximum (`elastic.py:16-19`). Pre-registered margin 90 ms (`equivalence_margins.json` `claim_margins.timing_ms`).
- **Elastic shape.** Shape after alignment is "correct (0–7% at the margin) but 2–3° wider than RMS and no more protective". At 3 px with motion noise, shape passes true agreement only 68% of the time vs 100% for RMS (`reports/Fisher-Rao simulation.md`, Results table and Conclusion 2).
- The warp limits are `MAX_SHIFT_S = 0.25` (`conditional_equivalence.py:552`) and slopes 1/3–3 (`elastic.py:31`, `STEPS`).
- `elastic_compare` builds a single `native = np.linspace(0, 1, len(fbx[...]))` grid and uses it for both the FBX and the video curves (`elastic.py:125-127`). It works only for equal-length inputs, i.e. the video already resampled onto the FBX window. Separately recorded windows of different lengths must be resampled onto PHASE per modality before the call. Once that is done, a global tempo difference is removed by the normalisation, and only within-sign tempo variation has to fit the ±0.25 s band, which is set by a single `duration_s` (`elastic.py:131`).
- **Held handshape.**
  - `fingers.held_frames` picks frames where every FBX finger angle is slow (`fingers.py:77-99`). It is defined from the FBX alone.
  - `score_3d` compares seven finger angles from HaMeR's 3D joints with the suit's 3D hand, "no placement or projection". It reports RMS over frames with a bootstrap bound widened by HaMeR repeatability (`hamer_reference.py:109-155`).
  - Pre-registered margin 20°, spread excluded (`equivalence_margins.json` `finger_protocol`).
  - On Hi/Three/Two, the 3D comparison fixed ring/pinky and halved thumb flexion (34–57 → 20–24°). The residual matches "the glove's thumb MCP held at ~40°" (`equivalence_margins.json` `finger_protocol_comparison_rationale`). That residual is a *systematic* suit property, which a separate-take design could still detect.
- **Triangulated fingers.** The 90° side view's finger noise (55–71 px) left all seven measures INCONCLUSIVE on sign 2 (`reports/Finger validation.md:56-68`). Triangulated fingers are weak even within one take.
- **Similarity score.** `S = 100·2^-((RMS/m)²)` restates the RMS results. "ICC, Bland–Altman: need many subjects or takes. Within one autocorrelated take (effective n ≈ 2–7) they are not meaningful" (`reports/Suit-video agreement score.md`, Definition and Methods considered). The same report presents the score as agreement of two measurements of one take.
- Current per-angle results (same take) show which angles are tight enough to leave room for repetition variability:
  - left elbow, left shoulder, left wrist and trunk: 0.5–4.3° RMS
  - right shoulder elevation: ~17–19°
  - right wrist: 17–42°

  (`validation/validation-results/summary.md`, "Per angle" table, generated 2026-12-14.)
- The method-validity report: "A second take of the same sign by the same signer gives a between-take variance and lets you test whether the agreement repeats" (`reports/Single take equivalence method validity.md:71`).

### Inferences
- **Hold / key-pose angles.** Compute each angle's mean over a modality's own still hold or held handshape (per-modality `rest_window` / `held_frames`), then compare suit-take vs video-take means. Rest-pose difference between repetitions is the confound here. Repeated takes in *both* modalities let it be estimated.
- **Ranges of motion and peak angles** within each modality's own sign window are offset-sensitive but alignment-free. They pair naturally with the offset taken from same-take data (see Q4).
- **Elastic shape after alignment** is the natural "same movement shape" measure across takes. The Fisher-Rao results suggest it is low-powered at 3 px, and warp bounds of ±0.25 s may be too tight for repetitions. Both points need simulation before pre-registration.
- **Timing** across takes measures performer consistency, not system agreement. Report it descriptively, or drop it as a confirmatory item.
- **Similarity score.** Reuse the formula only under a new label such as "cross-take similarity" with separate wording. Its current "agreement of two measurements of this take" wording would be false for separate takes.
- **Handshape.** The paired frame-by-frame RMS in `score_3d` should become a comparison of the suit's held-handshape distribution with HaMeR's held-handshape distribution, with HaMeR frames picked by a *video-side* held-frame detector, for example finger-angle stillness from HaMeR or RTMPose hand points. This is the most transferable confirmatory item because a held handshape is close to static, so it varies less between repetitions than trajectories do.

### Gaps
- No data on how much the handshape varies between repetitions for this signer and glove.
- No simulation of elastic shape under realistic differences between repetitions.

## Q4. What would a protocol need, and how would `single_take_simulation.py` be extended to check type I error and power?

### Takeaway
The data needs are:
- several suit-only takes (N) and several video-only takes (M) per sign, so that variability between repetitions can be estimated within each modality
- preferably also ≥2 simultaneous takes (K) per sign, which anchor the definition offset and give a direct "cross minus same" estimate of repetition variability

Statistically, the unit becomes the take, not the frame. `mixed_effects.py` / `power.py` are the in-repo prior art. The simulator already has the primitives to generate repetitions (`time_warp`, `delay_s`, `inject_flexion`).

### Cited Findings
- VALIDATION.md: "Pose differences across repetitions combine performance variation, skeleton proportions, tracking, and projection. Changing alignment cannot isolate capture error from those components." Also: "For a capture-accuracy study, obtain a synchronized reference of each actual captured take."
- `mixed_effects.py:1-6`: "One row is one independently recorded performance … Frames are never rows." Its paired log error ratio has crossed action/performer random intercepts.
- `power.py:13-30` refits the LMEM on synthetic designs and refuses without a multi-performer pilot ("Power planning across performers needs a multi-performer pilot").
- The method-validity report recommends 10–30 participants with repeated trials for general claims, analysed with curve-level functional TOST across takes or repeated-measures agreement models: "today's single-take analysis becomes the per-take building block" (`reports/Single take equivalence method validity.md:71`).
- Simulator primitives:
  - `simulate(motion, scenario, injected=…, delay_s=…, hand_rotation=…, finger_curl=…)`, where "video truth" = FBX + fixed joint offset (`single_take_simulation.py:222-273`)
  - `time_warp(xyz, times, delay_s)` (`single_take_simulation.py:171`)
  - `inject_flexion`, `inject_hand_rotation`, `inject_finger_curl` (`single_take_simulation.py:99-170`)
  - `simulate_noise_recording` (`single_take_simulation.py:276-306`)
  - `Scenario.video_lead_s` and `second_view_delay_s` model clock offsets (`single_take_simulation.py`, `Scenario`)
- Simulation practice: run long simulations in the background with ≤5 processes and `OMP_NUM_THREADS=1` (CLAUDE.md). The Fisher-Rao study used 600 takes, 200 draws and 40 refits (`reports/Fisher-Rao simulation.md` header).

### Inferences
**Suggested design (for the report writer to weigh)**
- Per sign: K ≥ 2 simultaneous takes (suit + both phones), plus optionally extra suit-only and video-only repetitions, all in one session without moving the phones, so a single `session_calibration` covers every video take.
- Cross-pairing K simultaneous takes gives:
  - K same-take comparisons: system disagreement + video noise
  - K(K−1) cross-take comparisons: the same plus variability between repetitions
- The difference between the two estimates the repetition component directly, with the definition offset taken from the same-take pairs. This avoids the confounded cross-take hold offset.
- Separate-take claim candidates:
  - (a) Equivalence of *modality means*: the mean over the suit takes of a per-take summary (hold angle, peak angle, ROM, held-handshape angle, elastic-aligned curve) vs the mean over the video takes, within the margin. Uncertainty comes from repetition variance in each modality plus per-take video Monte Carlo uncertainty.
  - (b) Test that the cross-take distance is no larger than the within-modality repetition distance, i.e. suit-vs-video is as close as video-vs-video. This is an "interchangeability" / individual-equivalence style claim.

**Simulator extension**
- Add `simulate_repetitions(base_motion, n_suit, n_video, …)`. Each repetition = base motion pushed through:
  - a random smooth monotone time warp (extend `time_warp` beyond a delay)
  - random per-angle offsets and amplitude scaling (for example, a smooth random `inject_flexion` per side)
  - a random rest-pose perturbation
  - a random overall tempo
- Suit repetitions get suit error, a fixed definition offset and suit noise. Video repetitions go through the existing `_film` with the two virtual phones.
- Ground truth for type I error / power is the *population-mean* difference between modalities, which the simulator controls by adding a systematic suit bias (`inject_flexion` on the suit side only) on top of the shared repetition variability.
- Sweep repetition variance, N, M and K, and keypoint noise (2–3 px), mirroring the Fisher-Rao study grid.
- Check the false-equivalence rate at the margin (≤5%) and power at a true bias of zero.
- Also simulate the failure mode: run the *current* single-take pipeline on cross-take pairs to quantify how often `estimate_lag` misaligns and how inflated RMS gets. This shows why the current path must refuse separate takes.

**Changes needed (file level)**
- New module, for example `app/validation/separate_take.py`:
  - per-modality windowing: `sign_window` on the video's own triangulated wrist speed, plus `rest_window` / `held_frames` per modality
  - per-take summaries
  - cross-take elastic alignment, which resamples each modality's window onto PHASE separately before `elastic_compare`, because that function assumes equal-length curves (`elastic.py:125-127`), and fixes which take's duration sets the ±0.25 s band
  - the repetition-variance model
  - new claims and decision
- `hamer_reference.py`: a video-side held-frame selector, and a distributional `score_3d` variant that drops the `fbx_lag_s` and `suit_placement` dependence (`hamer_reference.py:70-72`; `single_take_job.py:72-79`).
- `conditional_equivalence.evaluate_conditional` / `run_single_take`: refuse, or mark as invalid, when a take is declared `separate_repetitions`. Also add a sync-quality check on the FBX↔video cross-correlation peak, because `estimate_lag` has none (`multiview.py:115-136`).
- `preflight.py`: per-modality checks, including a sign window and hold detected in the video itself.
- New driver `tools/validate_separate_takes.py` with a manifest that lists suit takes and video takes per sign, plus `recording_relationship`. `trials.py` already validates this field.
- `similarity.py`: a separate section and label for cross-take similarity.
- Frontend `Analysis.jsx` already has the relationship selector (line 528) and a `movement_similarity` branch (line 223).

### Gaps
- No pilot estimate of repetition variance for any angle, so sample sizes cannot be computed yet.
- The choice between claim (a) and claim (b) is a scientific decision not settled by the codebase.

## Q5. Is there existing data for a pilot?

### Takeaway
Almost nothing usable for a two-phone separate-take pilot. On disk there are only three *simultaneous* takes (Hi, Three, Two), each a different sign, plus 51 suit-only FBX in `MotionCaptureFbx/` with no matching videos. The only declared separate-repetition material is one historical *single-camera* pair: `study/trials_torsofree.json`, `P01-ACTION-01`, `recording_relationship: separate_repetitions`, `MotionCaptureFbx/action.fbx` vs `videos/action.mp4`. Its video is missing from this machine (no `videos/`), and it was analysed only descriptively (`study/action_similarity_report*`). The `After` and `Action` folders that CLAUDE.md describes are not present either.

### Cited Findings
Listing on 2026-12-15:
- `validation/validationDataset/Hi/` contains `Hi.fbx`, `HiFront.mp4`, `HiSide.mp4`; `Three/` and `Two/` have the same layout. `Two/` also has `results-exploratory-coverage90/`.
- `validation/validationDataset/After/` and `validation/validationDataset/Action/` are referenced in CLAUDE.md but **absent** from this machine.
- `videos/` does not exist.
- `MotionCaptureFbx/` has 51 suit-only files (e.g. `Hello_mixamo.fbx`, `Good_Morning_mixamo.fbx`, `action.fbx`, `Add_mixamo.fbx` and `Add_2_mixamo.fbx`, `I_mixamo.fbx` and `I_3_mixamo.fbx`, `Able_mixamo.fbx` and `Able_mixamo (1).fbx`). There is no Hi/Two/Three FBX among them.
- `backend/data/clips/` has 6 `*.motion.json` files (hashed names).
- `validation/validation-results/` has Hi, Three, Two plus summaries. `backend/study/` contains `AFTER_agreement_v5`.
- `backend/data/analyses/` has 60 hashed analysis folders. None of their JSON contains `"separate_repetitions"` (grep).
- Repository-root `study/` contains:
  - `trials_torsofree.json`, which declares `"recording_relationship": "separate_repetitions"` for `P01-ACTION-01` with `suit_fbx: ../MotionCaptureFbx/action.fbx`, `non_suit_fbx: ../oldfbx/action.fbx` and `reference_video: ../videos/action.mp4` (`study/trials_torsofree.json:5-19`)
  - descriptive outputs `action_similarity_report/` and `action_similarity_report_v2/`, whose `summary.json` carries `separate_repetitions`
  - `matched_study/`, `scores_*`, `sim_sequential/`, `landmarks/` and `analysis_audit_2026-10-05.json`, which also mentions `separate_repetitions`

  Contents beyond these names and fields were not inspected.

### Inferences
- **Partial pilot from existing data.** The three simultaneous takes give same-take system disagreement plus video noise per angle, i.e. the "K same-take" component. They give nothing between repetitions.
- **Suit-only repetition variance.** The `_2` / `_3` suffixed FBX (Add/Add_2, I/I_3) *might* be repeated takes of the same sign, which would give a suit-only estimate of repetition variance. This is unverified. The suffixes may mean variants, and the files are not validation exports (CLAUDE.md: "not auto-imported").
- **The historical Action pair** (`study/trials_torsofree.json`) is the only separate-take material on record. It is one camera, so there are no 3D angles; the video is missing here; the FBX has no still hold before the sign (CLAUDE.md); and it has already been seen. At most it can be an exploratory smoke test of per-modality windowing and of cross-take elastic alignment on 2D angles, once `videos/action.mp4` is copied back.
- **Minimal useful pilot.** Re-record Hi, Two or Three as 2–3 simultaneous takes each, following `docs/recording-checklist.md`, with the phones unmoved between takes. This enables the cross-pairing design without new hardware.

### Gaps
- Whether `Add_2` / `I_3` etc. are true repetitions of the same sign by the same performer is unknown.
- The contents of `backend/data/analyses` and of the clips were not inspected (names only, per instructions).

## Q6. Pre-registration implications

### Takeaway
A separate-take mode needs its own claims, margins, windows and offset rule, committed before any separate-take data is analysed. Put them in a **separate rules file** rather than editing `equivalence_margins.json`. Editing that file would change the rules hash that `validate_signs.py` uses for skipping, force every existing sign to re-run, and blur which single-take results are confirmatory. The 15° margin's rationale budgets two-instrument error only, not repetition variability, so it needs fresh justification.

### Cited Findings
- `equivalence_margins.json` `rationale`: the 15° margin reflects "the expected combined error of two non-gold-standard instruments", clinical goniometric precision and the smallest important ROM change. "Change only by a new commit made before analysing a take."
- Rules from 2026-12-14 (`coverage_rule`, `focal_rule`, `offset_check`, `elbow_point`, `finger_protocol.comparison`) are each "confirmatory only for takes analysed after the commit that adds it" (`equivalence_margins.json` rationales; CLAUDE.md).
- `single_take_job.run_single_take` stamps `rules_sha256 = sha256(MARGINS_FILE)` into the protocol (`single_take_job.py:178-184`). `validate_signs.py` puts it in the status / skip key and the summary (`validate_signs.py:83,134,236,259`). CLAUDE.md says signs are skipped when "`equivalence_margins.json` and validation code are unchanged".
- The offset rule, testing order, timing (90 ms) and handshape (20°) are all defined for the same-take comparison (`equivalence_margins.json` `offset_rule_rationale`, `testing_order_rationale`, `timing_rationale`, `finger_protocol`).
- The method-validity report calls the conditional framing novel and says reviewers "will press hardest on how good the error model is" (`reports/Single take equivalence method validity.md:53`).

### Inferences
- **New rules file**, for example `app/validation/separate_take_margins.json`. Items to fix before data:
  - the claim (modality means vs interchangeability)
  - the per-take summaries
  - how the definition offset is obtained (from same-take anchors, or not removed)
  - the window rule for the video side
  - warp bounds
  - margins that explicitly include a repetition-variance budget, or a claim structured so repetition variance is estimated rather than budgeted
  - N/M/K
  - the testing order
- Margins should come from the extended simulation before any separate-take data is seen, as was done for the 90 ms timing margin (`reports/Fisher-Rao simulation.md`, "Recommendation for pre-registration").
- **Existing takes used for design are exploratory.** Hi, Three and Two have been seen, so any separate-take analysis that uses them is exploratory.
- Results must keep the existing scope wording: agreement for these takes, not suit accuracy and not generalisation. A separate-take claim adds "between this set of repetitions", and a one-performer study cannot generalise across performers (`VALIDATION.md`: "A single-performer study cannot support generality across performers"; `power.py:21-30`).

### Gaps
- No existing justification in the repository for a margin that includes variability between repetitions. It needs literature or pilot data, which is outside this codebase review.
