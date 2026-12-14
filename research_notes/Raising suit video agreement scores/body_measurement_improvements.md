# Measurement-side improvements that would raise true suit–video agreement for upper-body joint angles

Scope: changes to how the body is *measured* (video keypoints → joint centres → angles, the recording protocol, the suit's own calibration), so that the true suit–video RMS falls. Changes to the score, the margin or the statistics are out of scope. Context: SignSure's sign 2 right elbow flexion RMS is 27.6° (score ≈10%). The video shoulder/elbow points sit ~0.35 shoulder widths above the suit's joint centres. At ~3 px keypoint noise a pass at ±15° needs a true RMS of about 9° or less.

Legitimacy rule used throughout:
- **Legitimate:** a correction learned from external data (e.g. a keypoint model trained on anatomical markers, the OpenCap marker enhancer) or estimated from the video itself (a functional joint centre from the video's own elbow bend, bone lengths from the video's own still frames).
- **Also legitimate (the project's existing pattern):** offsets estimated from a *separate* still hold or calibration trial (e.g. the pre-sign hold, including suit-referenced definition offsets such as the current shoulder positional rule), under a rule committed before the take is analysed.
- **Circular, not legitimate:** (a) corrections fitted over the sign window being scored (e.g. moving video points onto suit joints throughout the sign); (b) choosing a method because it raised the score of a take already seen.
- **Pre-registration:** any change counts as confirmatory only for takes analysed after the change is committed. Applied to signs already seen, it is exploratory.

## Q1. Joint-centre estimation from keypoints (anatomical regressors, model fitting, body models)

### Takeaway
How joint centres are defined, not 2D detection noise, is the best-documented source of large joint-angle error from video keypoints. Denser anatomical keypoints, either predicted directly (SynthPose) or regressed from sparse keypoints (OpenCap's LSTM marker enhancer), roughly halve angle RMSE in published benchmarks. Those benchmarks cover the lower body and trunk only: no published shoulder or elbow angle errors exist for these tools.

### Cited Findings
- OpenCap (2 iPhones, HRNet keypoints, LSTM marker augmenter + OpenSim IK) reached a kinematic MAE of 4.5° (range 1.7–10.3°) across 18 lower-body/trunk degrees of freedom against marker-based mocap. Feeding raw video keypoints to IK instead of augmented markers raised error by 3.4° on average, and gave 12.1–39.2° errors at lumbar extension, pelvic tilt and hip flexion — [Uhlrich et al. 2023, PLOS Comput Biol](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1011462)
- OpenCap's arm LSTM had a test-set marker RMSE of 15.2 mm (body model 8.0 mm). Mean upper-extremity marker error against mocap was 39 mm. The paper reports no shoulder or elbow angle error — [Uhlrich et al. 2023](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1011462)
- Marker enhancer v2 (LSTM/transformer, 1176 subjects, ~221 h of data): kinematic mean error 4.1° (max 8.7°), against 9.6° (max 43.1°) for raw video keypoints and 5.3° for the original enhancer. On movements outside the training data the original enhancer failed (mean 40.4°, max 252°) while the new one held at 4.1°. Its arm model maps 7 arm/shoulder keypoints plus height and weight to 8 arm markers, but only 21 lumbar and lower-body DOFs were evaluated. Code and models were announced for github.com/antoinefalisse/marker-enhancer — [Falisse et al., bioRxiv 2024 / IEEE TBME 2025](https://www.biorxiv.org/content/10.1101/2024.07.13.603382.full)
- OpenCapBench: sparse COCO/whole-body keypoints leave segment rotations under-constrained. Fine-tuning 2D models on synthetic dense anatomical markers (SynthPose) reduced joint-angle RMSE about twofold on average, and up to fourfold for some joints — [Gozlan et al., OpenCapBench, WACV 2025](https://arxiv.org/abs/2406.09788)
- OpenCapBench Table 2 angle RMSE: **RTMW-X** (the model family this project uses) gave pelvis tilt 14.4, hip flexion 15.0 and lumbar extension 20.3. SynthPose ViTPose-H gave 5.1, 8.3 and 6.2 on the same angles. Knee angles were similar (RTMW-X 9.3, SynthPose 8.3). The benchmark explicitly covers lower-body/lumbar only; upper body is future work — [OpenCapBench HTML](https://arxiv.org/html/2406.09788)
- SynthPose weights are public on Hugging Face (Transformers ViTPose-Huge and -Base variants, Apache-2.0). They output 17 COCO keypoints plus 35 anatomical markers usually found on mocap setups, from a detector + keypoint two-stage pipeline — [HF: synthpose-vitpose-huge-hf](https://huggingface.co/yonigozlan/synthpose-vitpose-huge-hf); [HF: synthpose-vitpose-base-hf](https://huggingface.co/yonigozlan/synthpose-vitpose-base-hf)
- Pose-estimator joint centres show systematic offsets of ~30–50 mm at hip and knee against markers, attributed to inconsistent labels in training datasets. A review concludes that open-source pose models "were never designed for biomechanical applications" and their training data are inconsistently labelled — [Sci Rep 2021 (attribution from search snippet)](https://link.springer.com/10.1038/s41598-021-00212-x); [Wade et al. 2022, PeerJ](https://consensus.app/papers/details/w:ac02e691-7fee-4780-951a-2f9d3b9a7649/)
- Theia3D (10 × 2 MP cameras at 60 Hz) against 12-camera marker mocap in boxing: median joint-centre differences of shoulder 23 mm, elbow 31 mm, wrist 18–22 mm. The authors name differing joint-centre definitions as a source of "offsets and distortions in the joint angles" — [Lahkar et al. 2022, Front Sports Act Living](https://www.frontiersin.org/journals/sports-and-active-living/articles/10.3389/fspor.2022.939980/full)
- Functional joint-centre/axis methods (SCoRE for centres, SARA for axes) estimate an axis to within ~1 mm RMS in simulation at 90° range of motion. At small ranges of motion with noisy markers, SARA performs best — [Ehrig et al. 2007 survey](https://eprints.soton.ac.uk/348514/). In vivo upper-limb functional joint-centre errors were 2.5–13.8 mm (shoulder) and 1.5–21.1 mm (elbow). Practical execution in situ matters more than theoretical method accuracy — [functional upper-limb JC study, core.ac.uk](https://core.ac.uk/download/288390983.pdf) (authorship not confirmed from the search result). A functional shoulder/elbow kinematic model exists — [PubMed 19651514](https://pubmed.ncbi.nlm.nih.gov/19651514/)

### Inferences
- **Why angle-offset rules failed for the elbow.** A fixed positional offset of the shoulder or elbow point does not create a constant angle offset. It tilts the upper-arm and forearm vectors by an amount that depends on arm posture and on where along the segment the offset acts. Subtracting a pre-sign-hold angle offset therefore cannot remove it, and an offset measured in a straight-armed hold is degenerate for the elbow. This fits sign 2: the positional rule fixed shoulder abduction but not elbow flexion. Fixes that relocate the *points* (anatomical keypoints, functional joint centres) should rank above fixes that adjust the *angles*.
- **Ranked list.** Effect sizes are inferred: the literature is lower-body for the learned methods, and no paper measures them on a suit-vs-video elbow. "Legit" applies the rule above.

| Rank | Change | Expected effect on elbow/shoulder RMS | Effort | Legitimate? |
|---|---|---|---|---|
This is the single cross-category ranking. Items are ordered by expected effect on the 27.6° right elbow, with Q3/Q4 items merged in.

| Rank | Change | Expected effect on elbow/shoulder RMS | Effort | Legitimate? |
|---|---|---|---|---|
| 1 | **Functional joint centres from video alone, using dedicated calibration movements.** SCoRE/SARA need a full frame per segment, and the elbow keypoint is the thing being corrected, so it cannot define its own segments. The workable version: **Elbow:** with the upper arm held still during a slow elbow bend, fit (in the trunk frame) the axis of the arc traced by the knuckle centre or the MCP-based hand frame; the arc's axis/centre gives the elbow axis without using the elbow keypoint. **Shoulder:** arm circumduction with the trunk still; fit a sphere to the elbow or wrist trajectory in the trunk frame to get the glenohumeral centre. Express each centre as a fixed offset in a video-defined frame and apply it throughout the take. | Potentially the largest gain. A 30 mm elbow-centre error on a ~280 mm upper arm tilts the segment by ~6°. The sign 2 offset (~0.35 shoulder widths, i.e. on the order of 10+ cm) is much larger, so this could remove a large part of the 27.6°. The shoulder sphere fit targets that offset directly and could replace the current suit-referenced positional rule. | Medium (≈1–2 weeks) plus a protocol change. Needs ≥60–90° range of motion; small ranges are noise-sensitive ([Ehrig 2007](https://eprints.soton.ac.uk/348514/)). | Yes: video-only, from a separate trial. Pre-register. |
| 2 | **Record the functional calibration movements** (slow full elbow bend with the upper arm still; shoulder circumduction with the trunk still; before the sign, after the still hold). | Enables rank 1; no effect on its own. | Low. | Yes |
| 3 | **Anatomical keypoints (SynthPose ViTPose-H/B) as a replacement for or addition to RTMW body points.** Use acromion/epicondyle/styloid-type markers to build joint centres (e.g. elbow = epicondyle midpoint, wrist = styloid midpoint). | About 2× lower angle RMSE in OpenCapBench (lower body). For RTMW-X specifically, 14–20° → 5–8° on the worst angles. Upper-limb gain unknown. | Medium. HF weights exist; needs crop/detector integration, TTA, cache version bump, and a check that the marker list contains elbow epicondyles. | Yes: trained on external synthetic data. |
| 4 | **Suit: recalibrate right before each take in a magnetically checked spot (no yellow sensors), keep takes short, and use a careful calibration pose verified on video.** | The suit's own elbow error with good calibration is ~6–7°; N-pose imprecision can be much larger (IQR up to 24.6°). Drift at ~3°/min mostly affects trunk twist and shoulder abduction. | Low. | Yes |
| 5 | **Measured intrinsics + a ChArUco/checkerboard extrinsic shot** in place of body-keypoint self-calibration. | Unknown but possibly several degrees: Pose2Sim saw <1° from 1 cm calibration error, but self-calibration error is unquantified. | Low. | Yes |
| 6 | **OpenCap marker enhancer (arm model)** on triangulated RTMW keypoints → 8 arm markers → joint centres or OpenSim IK. | 3.4° average gain over raw keypoints in OpenCap (lower body). Arm angle effect unpublished. The arm LSTM has a 15 mm marker RMSE. | Medium. Code release must be confirmed; needs OpenCap keypoint naming, height and weight. | Yes: external model. |
| 7 | **Biomechanical model fit (OpenSim IK with a scaled upper-limb model, or SMPL-X with multi-view reprojection)** with fixed bone lengths and joint limits. | Mainly stabilises noise and bone-length changes. It removes the shoulder-keypoint bias only if the model's joint centre differs from the keypoint (it inherits the keypoint labels otherwise). Theia3D-style fits still showed 7° elbow-flexion RMSD with a 5–6° bias. | High. | Yes, if scaled from video/anthropometry and not from suit joints over the sign. |
| 8 | **Better generic detector, matched 60 fps/1080p, fast shutter, contrasting clothing, third phone.** | Each ≤1–3° (noise reduction; more cameras <1°). | Low–medium. | Yes |
| 9 | **Video-only constant bone lengths** (already tried) | Small for the elbow (sign 2: elbow turned INCONCLUSIVE) | Done | Yes |

### Gaps
- No published shoulder or elbow *angle* error was found for the OpenCap arm enhancer or for SynthPose. Both papers evaluated lower body and lumbar only. The upper-limb gain is an inference.
- Not verified: whether SynthPose's 35-marker list includes medial/lateral elbow epicondyles and wrist styloids (the OpenCap marker set conventionally does). Check the model card's keypoint list before building on it.
- The marker-enhancer release was stated in the future tense in the preprint; that the GitHub repository is public was not confirmed.
- No study measured the systematic offset between RTMW's "shoulder" keypoint and the glenohumeral centre. The ~0.35 shoulder-width offset on sign 2 is the project's own finding.

## Q2. Better 2D/3D pose models, multi-view-native methods, temporal lifting

### Takeaway
On generic benchmarks RTMW is already near the top of open whole-body models. Switching to another generic COCO-style model (ViTPose-H, DWPose, Sapiens) mainly reduces noise. It does not remove the label-definition bias that drives the elbow error, so the gain is small compared with Q1.

### Cited Findings
- RTMW-l/x reach 70.2 whole-body AP on COCO-WholeBody, the first open-source model to exceed 70. DWPose-l scores 66.5 at 384×288 — [RTMW, Jiang et al. 2024](https://arxiv.org/abs/2407.08634). ViTPose+-H scores 61.2 whole-body AP at 256×192 in the DWPose table — [DWPose, Yang et al. 2023](https://arxiv.org/pdf/2307.15880)
- Sapiens-2B is reported at 74.4 AP on COCO-WholeBody, but only in a third-party paper using a different protocol (69.6 AP on HumanArt) — [SDPose 2025](https://arxiv.org/pdf/2509.24980). Cross-paper comparisons are not like-for-like.
- In OpenCapBench, RTMW-X beat HRNet-W48 on most angles (e.g. hip flexion 15.0 vs 23.4, lumbar extension 20.3 vs 39.1 RMSE). Both were far behind dense anatomical keypoints, and SMPL-based methods (CLIFF, Virtual Markers) sat in between — [OpenCapBench](https://arxiv.org/html/2406.09788)

### Inferences
- A better generic detector has a low expected effect on the 27.6° elbow: probably ≤1–3° (inferred from AP differences and from 2–3 px noise mattering less than definitional bias). Effort is low, since rtmlib already exposes alternatives. Legitimate.
- Temporal 3D lifting (e.g. MotionBERT-style) trained on Human3.6M inherits H36M joint definitions. These are closer to joint centres than COCO "shoulder" labels, but no upper-limb angle validation against mocap was found. Effect is unknown; treat it as exploratory.
- Robust multi-view triangulation (confidence weighting, outlier rejection; Pose2Sim-style) is already approximated in the pipeline's finger path. Extending it to body keypoints is a low-effort noise reduction.

### Gaps
- No head-to-head study of RTMW vs ViTPose vs Sapiens on upper-limb *joint angles* against mocap or IMU was found.
- Sapiens' whole-body AP comes from a secondary source only.

## Q3. Recording protocol (cameras, resolution, fps, calibration, sync, clothing)

### Takeaway
More cameras give surprisingly little improvement in angle accuracy (<0.3–0.9°). Calibration quality and camera geometry matter more. The evidence on the best angle between cameras conflicts with this project's 70–90° protocol.

### Cited Findings
- OpenCap: adding cameras beyond two improved kinematics by <0.3°. Five cameras reduced marker error from 32 to 29 mm, and three cameras gave no marker improvement. Setup: 720×1280 at 60 Hz, cameras at ±45°, intrinsics from a precision checkerboard per device model, and extrinsics from one checkerboard image per session. An A4-printed board gave minimal kinematic difference. Visibility (clothing contrast, brightness, background) and distance from the calibration board affect accuracy — [Uhlrich et al. 2023](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1011462)
- Pose2Sim: 4 vs 8 cameras changed walking sagittal angles by 0.90°. 1 cm calibration error changed them by 0.19°, and heavy blur/gamma degradation by 1.5° — [Pagnon et al. 2021, Sensors](https://consensus.app/papers/details/w:bdb00a46-94b0-46de-ab84-02fec860862d/)
- MediaPipe stereo pairs: ~45° separation was best (static MAE 9.28°, dynamic 12.92°). Baselines >90° performed poorly (ICC < 0.40) — [Samani et al. 2026, BMC Res Notes](https://consensus.app/papers/details/w:4350397f-5b44-4056-867a-23314e8d4fc8/). A ZED 2i study favoured a symmetric two-camera layout at ~30°, 3 m. Absolute RMSE still reached 20° (45° in squats) despite r > 0.9 — [Schmedling et al. 2026](https://consensus.app/papers/details/w:971e03b6-0618-45af-a46d-bc77da88ac66/)
- Lahkar et al. list spatial resolution, exposure time and camera angle as likely accuracy factors (untested). A fully extended arm makes internal/external rotation hard to determine — [Lahkar et al. 2022](https://www.frontiersin.org/journals/sports-and-active-living/articles/10.3389/fspor.2022.939980/full)

### Inferences
- **Conflict to report, not resolve.** The camera-angle studies favour 30–45°, while the project protocol prescribes 70–90°. The studies used MediaPipe or ZED stereo with checkerboard calibration in lab tasks. SignSure self-calibrates from body keypoints, where a wider baseline helps depth, and its side view showed 55–71 px finger noise at 90°. A third phone at ~45° would test this directly, at the cost of a protocol change.
- **Ranked protocol items** (effect sizes inferred):
  1. **Measured intrinsics + a ChArUco/checkerboard extrinsic shot.** Replaces self-calibration error and is cheap. Pose2Sim suggests calibration errors of ~1 cm cost <1°, but board-free self-calibration error may be far larger than 1 cm. Legitimate.
  2. **A dedicated functional calibration movement:** slow full elbow flexion–extension and shoulder circumduction with the forearm both pronated and supinated. This enables Q1 rank 1. Legitimate.
  3. **Matched 60 fps / 1080p on both phones, fast shutter, stabilisation off.** Reduces blur noise (~1.5° effect in Pose2Sim degradation). Low effort.
  4. **Tight, contrasting clothing over the suit at the shoulder and elbow,** or small visible tape marks on the acromion and epicondyles. These must not be fed to the scorer as suit data. Reduces label ambiguity on a bulky suit. Low effort.
  5. **A third phone.** <1° expected gain from more cameras alone. Mainly useful for occlusion and for testing the baseline-angle conflict.

### Gaps
- No study quantifies board-free (body-keypoint) self-calibration error versus checkerboard calibration for angle accuracy.
- No camera-geometry study used RTMW with a 70–90° phone pair.

## Q4. Suit side (Rokoko calibration, magnetic interference, drift, segment-definition alignment)

### Takeaway
IMU elbow angles depend heavily on sensor-to-segment calibration. A single static N/T-pose (what Rokoko uses) is the least precise option in published comparisons. Magnetic interference and yaw drift add further error, and the rigid Mixamo skeleton has no carrying angle. On its own error, the suit may consume most of a 9° budget.

### Cited Findings
- Elbow IMU calibration: N-pose calibration had the least precision (interquartile ranges up to 24.6°). Manual alignment gave RMSE 6.3° and functional calibration 7.2° against optical mocap — [Bonfiglio et al. 2024, Front Bioeng Biotechnol](https://consensus.app/papers/details/w:72ba1309-0625-434d-919c-bbaad934a72f/)
- Systematic review (52 studies): IMU humerothoracic angles agree with optical motion capture to ~4°. Elbow flexion–extension reaches ~2° RMS *with* functional joint-axis calibration and kinematic constraints. Glenohumeral 3D error is ≥6° and scapulothoracic >10°. The review recommends functional calibrations — [Fang et al. 2023, Sensors](https://consensus.app/papers/details/w:af3feba4-8bf7-4f5b-a743-00c3ac9b5acb/)
- Rokoko calibration sets orientation relative to gravity and the local magnetic field. It requires standstill, away from large metal objects. Field fluctuation beyond ~±0.15 G disrupts data, and interference shows as yellow sensors in Studio — [Rokoko SDK tech overview](https://sdk.rokoko.com/guides/tech-overview-emf-imu/); [Rokoko support: magnetic interference](https://support.rokoko.com/hc/en-us/articles/44474445861521-Degaussing-your-space-A-guide-to-magnetic-interference). Sensor Fusion 2.0 reduces but does not eliminate drift in high-metal environments (vendor claim) — [Rokoko](https://rokoko.com/insights/sensor-fusion-2-0-more-accuracy-less-drift)
- Rokoko SmartSuit yaw drift was measured at ~3.06°/min, attributed to magnetometers failing near metal (preprint, not peer-reviewed) — [Argus, arXiv 2611.35124](https://arxiv.org/pdf/2611.35124)
- Rokoko vs OptiTrack (in vitro, skeleton model, flexion/extension only): r = 0.70 for the shoulder and 0.77 for the elbow — [Istanbul Univ. study](https://avesis.istanbul.edu.tr/yayin/b6335d1a-ef27-46a3-9eff-efe6700f667f/investigation-of-wearable-motion-capture-system-towards-biomechanical-modelling). Perception Neuron suit: most angles RMSE < 4°, except shoulder abduction/adduction — [PLOS ONE 2022 (attribution from search snippet)](https://doi.org/10.1371/journal.pone.0262730)

### Inferences
- **Highest-value suit-side changes** (effect sizes inferred):
  1. Recalibrate immediately before each take, in a metal-free spot verified magnetically (no yellow sensors), and keep takes short. At 3°/min drift, a 2-minute session gives ~6° of yaw drift; yaw mostly affects trunk twist and shoulder abduction. Low effort. Legitimate.
  2. A careful calibration pose: arms truly straight and vertical, palms per Rokoko's spec, checked from the video frames. Because N-pose precision is poor, a sloppy pose propagates directly into the elbow and shoulder. Low effort. Legitimate.
  3. Segment-definition alignment by an **independent** functional trial: estimate the elbow flexion axis and carrying angle from the slow elbow bend in *both* systems, each from its own data. Report the remaining definitional offset as a protocol-defined correction, pre-registered. Fitting video to suit over the sign itself would be circular. Medium effort.
- Rokoko's rigid Mixamo skeleton has no carrying angle (sign 2 showed an 11–13° elbow rest offset). This is a definitional difference, already partly handled by the pre-sign-hold offset rule.

### Gaps
- No peer-reviewed validation of the Rokoko Smartsuit Pro II on live participants for 3D shoulder or elbow angles against optical mocap was found. The only study found was in vitro, flexion/extension only, and reported correlations rather than RMSE.
- No source was found for typical carrying-angle magnitude in this search.
- Whether Rokoko Studio offers any functional or multi-pose calibration beyond its static pose was not verified.

## Q5. Typical published agreement levels (realistic expectations)

### Takeaway
The closest analogue to SignSure is commercial markerless video vs an Xsens IMU suit. It shows a median elbow discrepancy of ~12° and shoulder below 8°, with 8 cameras. Even 10-camera Theia3D against markers gives 7° elbow-flexion RMSD with a −5 to −6° bias. A true RMS of ≤9° on the elbow is at the edge of what the literature achieves with many cameras. With two phones it is ambitious, unless joint-centre definitions are fixed.

### Cited Findings
- CapturyStudio (8 cameras, markerless) vs Xsens (17 IMUs), reach-to-grasp: ICC ≥ 0.87. Median discrepancy ~12° for the elbow and <8° for the shoulder. The authors call these values a between-method discrepancy (an upper bound), suited to movement patterns rather than absolute angles — [Francia et al. 2026, Sensors](https://consensus.app/papers/details/w:1afdd984-fb0c-436a-b6b9-5979696c31de/)
- Theia3D vs markers in boxing:
  - Elbow flexion RMSD 7.4° (front arm, bias −6.2°) and 7.0° (rear arm, bias −5.4°).
  - Shoulder flexion RMSD 10° and 7.3°; shoulder abduction 6.6° and 6.3°.
  - Internal/external rotation was worst: shoulder 8–12°, elbow 18–23°.

  [Lahkar et al. 2022](https://www.frontiersin.org/journals/sports-and-active-living/articles/10.3389/fspor.2022.939980/full)
- IMU vs Kinect, upper limb: shoulder angles were equivalent within ±10° (TOST). The elbow showed large error and variability, and its equivalence interval slightly exceeded ±10° — [Ceccarelli et al. 2026, Biomechanics](https://consensus.app/papers/details/w:7fb78f0a-b8cc-4be7-a11c-20c799a440eb/)
- Two-camera markerless systems: ZED 2i RMSE up to 20° (45° in complex tasks) — [Schmedling et al. 2026](https://consensus.app/papers/details/w:971e03b6-0618-45af-a46d-bc77da88ac66/). MediaPipe stereo MAE 9–13° — [Samani et al. 2026](https://consensus.app/papers/details/w:4350397f-5b44-4056-867a-23314e8d4fc8/)
- Markerless joint centres and angles are "not yet sufficiently accurate for clinical applications" — [Wade et al. 2022](https://consensus.app/papers/details/w:ac02e691-7fee-4780-951a-2f9d3b9a7649/)

### Inferences
- **Error budget.** The suit's own elbow error (~6–7° with good calibration, worse with an N-pose) and the video's (~7° with 10 cameras, more with two phones) combine roughly in quadrature to ~9–10°+. Getting below ~9° needs both sides improved. Realistic targets after the Q1 fixes are ~10–15° elbow and ~7–10° shoulder. Under a fixed 15° margin, expect elbow scores to stay modest even when the measurement is done well.
- Sign 2's 27.6° elbow is 2–4× the literature range. That points to a fixable systematic cause (joint-centre definition, the straight-arm offset) rather than irreducible noise. This supports prioritising Q1 rank 1–2 over more cameras or better generic detectors.

### Gaps
- No published study compares a Rokoko suit directly with markerless video for upper-limb angles. Xsens–Captury is the nearest proxy.
- No sign-language-specific (fast, hand-near-face, small-amplitude) upper-limb validation was found. Most data are reaching, boxing or gait.
