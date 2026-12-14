# Raising true agreement between glove finger angles and a video hand reference

Scope: Rokoko Smartgloves (FBX, Mixamo hand bones) vs HaMeR on 15 front-view held-handshape frames
(+30% jittered repeats). Sign 2 ("V"-like, black glove) agreement scores (100·2^-((RMS/20°)²)): index 97,
thumb opposition 81, middle 76 (−12°), ring 45 (−21° constant), thumb flexion 11 (+35° every frame,
SD 5°), pinky 4 (two HaMeR failure frames at −64° and +144°).

Repository facts the recommendations rely on (verified in code, not literature):
- HaMeR's worker returns **2D pixel keypoints** ("uv: 21x2 pixels in the full frame, OpenPose hand
  order"); its 3D joints are projected and then discarded — `backend/tools/hamer_worker.py` lines 6, 75–77.
- Scoring is **in the image plane**: the suit hand is projected, refined on the annotated palm and the
  measures are computed in 2D — `backend/app/validation/finger_annotation.py` (docstring line 12,
  `suit_on_annotated_palm`, `score`); `backend/app/validation/hamer_reference.py`.
- `thumb_flexion` = angle between thumb metacarpal (CMC→MCP) and the whole thumb (MCP→tip);
  `thumb_opposition` = thumb metacarpal against the index metacarpal (wrist→index MCP) —
  `backend/app/validation/fingers.py` lines 6–11, 70–72.
- FBX hand points are the four Mixamo bones per finger, mapped as thumb CMC, MCP, IP, tip
  (`HandThumb1..4`) — `backend/app/validation/fbx_motion.py` `finger_points`.
- On sign 2 the old RTMPose detector and HaMeR agreed on thumb flexion (~10°) and both differed from
  the suit by ~35°; ring HaMeR-vs-suit 23° vs old detector 54°; pinky CI 17–60° —
  `reports/Finger validation.md` (HaMeR section).

---

## 1. HaMeR accuracy and failure modes; newer hand reconstruction models; multi-view

### Takeaway
HaMeR's error roughly doubles on occluded joints (PCK@0.05 about half that of visible joints) and it is
single-frame with high jitter; WiLoR (CVPR 2025) is a drop-in MANO-output successor that is slightly
more accurate on benchmarks and ~3.5× less jittery, which is the property most relevant to a
repeat-consistency term and to sporadic failure frames like sign 2's pinky. No published per-finger
error breakdown or glove-specific evaluation exists for either model.

### Cited Findings
- **Temporal stability (most decision-relevant):** on HO3D, WiLoR jitter 5.92 vs HaMeR 20.43, and
  RTE 0.07 vs 2.92; both are single-frame models with no temporal module — [WiLoR, arXiv 2409.12259v2](https://arxiv.org/html/2409.12259v2)
- FreiHAND PA-MPJPE / PA-MPVPE (mm): WiLoR 5.5 / 5.1 vs HaMeR 6.0 / 5.7; F@5 0.825 vs 0.785 — [WiLoR](https://arxiv.org/html/2409.12259v2); [CVPR 2025 paper](https://openaccess.thecvf.com/content/CVPR2025/papers/Potamias_WiLoR_End-to-end_3D_Hand_Localization_and_Reconstruction_in-the-wild_CVPR_2025_paper.pdf)
- HO3Dv2 PA-MPJPE: WiLoR 7.5 vs HaMeR 7.7 mm (small gap) — [WiLoR](https://arxiv.org/html/2409.12259v2)
- WiLoR: ViT-L backbone (ViTPose init), trained on 14 datasets / ~4.2M images, plus its own detector
  trained on >2M in-the-wild images (WHIM); authors state it "can fail under extreme finger poses" and
  that training data are limited to common poses and appearances — [WiLoR](https://arxiv.org/html/2409.12259v2)
- HaMeR on HInt (2D PCK@0.05), visible vs occluded joints: New Days 60.8 vs 27.2; VISOR 56.6 vs 25.9;
  Ego4D 52.0 vs 23.0 — occluded joints score about half — [HaMeR, arXiv 2312.05251](https://arxiv.org/html/2312.05251v1)
- HaMeR reports no per-finger or per-joint breakdown; ~95% of training data is from controlled
  settings; robustness to gloves is shown only qualitatively; HInt only evaluates 2D reprojection;
  occlusion labels agreed across annotators 90.5% of the time — [HaMeR](https://arxiv.org/html/2312.05251v1)
- (Snippet-level, unverified) In a third-party ICLR 2026 paper on egocentric ARCTIC, WiLoR P-MPJPE 5.5
  vs HaMeR 9.9; the same paper shows a heavy-occlusion case where HaMeR hallucinates two hands and
  WiLoR detects none — [EgoHandICL slides](https://iclr.cc/media/iclr-2026/Slides/10007448.pdf); [OpenReview PDF](https://openreview.net/pdf/e5e1d83f0f14565a64da759fcc1981c311462414.pdf)
- (Snippet-level, unverified) Refinements on top of HaMeR: an affordance-guided diffusion prior reports a
  4.9 mm (25%) error reduction under high occlusion but only 0.23 mm on average; a texture-prior method
  reports occluded-keypoint PCK@0.10 of 64.2% vs 61.8% for HaMeR; GeoHand claims better finger
  articulation than WiLoR/HaMeR under severe occlusion — [Affordance diffusion prior](https://arxiv.org/pdf/2510.00506v1); [Texture priors](http://users.ics.forth.gr/~argyros/mypapers/2025_08_arxiv_hand.pdf); [GeoHand](https://arxiv.org/pdf/2605.17354)
- Multi-view: InterHand2.6M training with all views vs four views lowered test MPJPE from 26.80 to
  14.22 mm (a training-coverage ablation, not multi-view inference fusion) — [InterHand2.6M](https://arxiv.org/pdf/2008.09309)
- Multi-view fusion methods exist (POEM on DexYCB/HO3D/OakInk; HaMuCo uses multi-view
  self-supervision to train single-view; HandMvNet for real-time multi-view under strong occlusion);
  their authors argue complementary views reduce pose ambiguity — [POEM](https://arxiv.org/pdf/2403.16428); [HaMuCo](https://arxiv.org/pdf/2302.00988); [HandMvNet](https://arxiv.org/pdf/2608.20093)

### Inferences
**(1) Reference-quality fixes — legitimate if adopted for later takes:**
- **Use HaMeR's 3D joints, not their projection.** The current pipeline discards HaMeR's 3D output and
  compares angles in the image plane. A finger or thumb that points toward/away from the camera (thumb
  folded across the palm in a "V"; curled ring/pinky) is foreshortened, and a projected angle near a
  degenerate configuration can swing by tens of degrees — consistent with the +144°/−64° pinky frames
  and plausibly part of the constant thumb offset. Computing the seven measures from HaMeR's 3D
  (root-relative, MANO) joints and from the suit's 3D hand bones makes the comparison viewpoint-
  invariant, like the nine body angles already are. This is a measurement-definition change: pre-register
  it, apply to takes analysed after the commit. Expected effect: removes projection-induced outliers;
  cannot fix a true glove error. Verify first by recomputing sign 2 both ways (exploratory).
- **Run WiLoR alongside (or instead of) HaMeR.** Lower jitter directly narrows the repeat term in the
  bound and should reduce single-frame blow-ups. Benchmark gain on accuracy is small (0.2–0.5 mm),
  so expect most of the benefit in repeatability, not bias. Two independent MANO regressors also give a
  model-disagreement gate (see §4).
- **Recording:** occluded joints are the dominant failure; the front camera should see the palm side of
  the held handshape; a second hand-focused camera at ~30–45° (not 90°, which gave 55–71 px finger noise
  on sign 2) would allow per-view HaMeR/WiLoR fits combined by multi-view MANO fitting. Literature
  supports multi-view reducing ambiguity but I found no clean single- vs multi-view hand MPJPE number.
- **Glove appearance:** HaMeR/WiLoR training data are bare hands; a black glove removes skin and knuckle
  texture. A light, matte, thin glove over the sensors, or marking knuckles/fingertips with contrasting
  dots, is a plausible improvement (no published evidence found; would need its own check).

### Gaps
- No per-finger HaMeR/WiLoR error figures; no evaluation on gloved hands; direction of bias on
  self-occluded folded ring/pinky is unknown (does HaMeR regress to the MANO mean pose, i.e. under-curl?).
- No verified head-to-head single-view vs multi-view hand MPJPE table.
- Hamba and other 2025–26 successors: not verified; EgoHandICL/GeoHand/affordance numbers are snippet-only.

---

## 2. Robust outlier handling for per-frame model outputs and how to pre-register it

### Takeaway
The literature offers anatomical joint-limit penalties for MANO (hinge or exponential penalties on
re-aligned joint axes), but whole-finger MCP→tip flexion legitimately reaches large values in a fist,
so a limit gate is unlikely to catch frames like the +144° pinky; repeat-consistency and
cross-model gates, plus a robust summary fixed in advance, are the defensible tools.

### Cited Findings
- MANO's joint axes are not aligned with anatomical finger directions, which makes joint-limit
  definition difficult; HO-3D_v3 re-aligned them manually and found the original axes produced twisted,
  implausible thumbs — [HO-3D_v3](https://arxiv.org/pdf/2107.00887)
- HOnnotate optimises raw joint angles with its own limits for all 45 MANO parameters and penalises only
  the exceedance beyond a bound — [HOnnotate](https://arxiv.org/pdf/1907.01481)
- Other works use exponential soft penalties outside predefined limits; A-MANO/MS-MANO re-parameterise
  joints in twist-bend-splay frames; one tracking paper leaves the thumb unconstrained because the CMC
  saddle joint does not decompose cleanly — [Implicit camera alignment](https://arxiv.org/pdf/2506.11133); [MS-MANO](https://arxiv.org/html/2404.10227v1); [Multi-rigid-body hand](https://arxiv.org/pdf/2512.07359)
- manotorch's anatomy constraint (per-joint Euler angles from MANO FK, penalising range-of-motion
  violations) is used to reject hyperextended/over-rotated fingers — [Human Universal Grasping](https://arxiv.org/pdf/2606.17054)
- Project evidence: frames within a take are autocorrelated (effective n ≈ 2–7); the project already
  reports raw RMS alongside offset-corrected RMS — `CLAUDE.md`, `reports/Single take equivalence method validity.md`

### Inferences
**(4) Robust aggregation — the dividing test.** A rule is a *legitimate improvement* if it uses only
properties of the reference itself (repeat disagreement, cross-model disagreement, anatomical
impossibility, detector confidence) and is committed to `equivalence_margins.json` before the next take
is analysed. It is *post-hoc leniency* if it looks at suit-minus-reference differences, or was chosen
because it rescues sign 2's pinky or thumb; such rules may only be applied to later takes, and sign 2
remains exploratory under them.
- **Repeat-consistency gate (recommended):** for each repeated frame (jittered box), if the two HaMeR
  runs differ by more than a pre-set amount on a measure (e.g. 3× the median repeat difference, or a fixed
  25°), drop that frame for that measure and count drops; if > a pre-set fraction (e.g. 30%) are dropped
  the measure is INCONCLUSIVE. Extend to *every* frame by running two jitters per frame (cost ~2×24 s).
- **Cross-model gate:** drop frames where HaMeR and WiLoR disagree by more than a fixed threshold on a
  measure. Independent of the suit, so legitimate.
- **Anatomical gate:** reject a frame only if the MANO pose violates manotorch/HOnnotate limits (e.g.
  hyperextension, finger twist). Do not gate on whole-finger flexion magnitude: MCP→tip vs metacarpal can
  approach ~150° in a tight fist, so the +144° pinky need not be anatomically impossible.
- **Robust summary:** pre-register one of: median absolute difference, 10–20% trimmed RMS, or Huber
  (c ≈ 1.345σ with σ from the repeat spread), with the bootstrap redone on the same statistic. Always
  report raw RMS too (as with the pre-sign hold offset rule). Expected effect on sign 2's pinky: large
  (two of 15 frames drive it), but because that was seen, any sign-2 rescore is exploratory only.

### Gaps
- No published standard for pre-registering outlier rules on per-frame model outputs; thresholds above
  are proposals, not literature values. A simulation with injected failure frames (existing
  `single_take_simulation` framework) should set them before the next take.

---

## 3. Thumb kinematics (MANO vs Mixamo/Rokoko), glove calibration, Rokoko accuracy

### Takeaway
No published joint-angle validation of Rokoko Smartgloves exists. Rokoko's open SDK solver uses
**one sensor per finger (including the thumb)** and distributes curl along the chain, so the glove
cannot independently measure the CMC→MCP direction vs MCP→tip — exactly the two segments that define
`thumb_flexion`. Combined with known thumb weakness in all data gloves and non-anatomical MANO thumb
axes, the constant +35° thumb-flexion offset is probably partly a measure-definition problem, not only
a glove error — this should be verified, not assumed.

### Cited Findings
- Rokoko SDK hand solver: 26-joint skeleton; the thumb has metacarpal, proximal and distal joints; each
  finger including the thumb has one sensor; the solve aims the driven bone's parent at a target derived
  from the sensor orientation; the hinge constraint applies to fingers other than the thumb; for
  non-thumb fingers hyperextension is clamped and remaining curl is distributed onto the fingertip joint;
  the solve starts from a neutral rest pose with slightly fanned fingers and the bundled solver applies
  no Studio calibration ("resting spread and knuckle alignment may not match") — [Rokoko SDK, Solving glove data onto a hand skeleton](https://sdk.rokoko.com/guides/hand-solving/)
  (caveat: this describes the open SDK solver; Rokoko Studio's solver, which produced the FBX, is not documented)
- Smartgloves have no explicit calibration command in the SDK and rely on automatic initialization;
  Studio calibration uses the "Straight Pose" / palms-together "pray pose" with fingers straight — [Rokoko SDK calibration](https://sdk.rokoko.com/guides/calibration/); [Rokoko support: Setting up Smartgloves](https://support.rokoko.com/hc/en-us/articles/4478189567249-Getting-Started-Setting-up-Smartgloves-in-Rokoko-Studio-Legacy); [Reallusion manual](https://manual.reallusion.com/motion-live-2d/cta/hand-mocap/rokoko-for-cta-hand.htm)
- Smartgloves I datasheet: finger sensor precision ~0.94 mm typical, Coil Pro position accuracy
  ~12.65 mm/m typical, measured before sensor fusion; no joint-angle figures — [Smartgloves I spec](https://sdk.rokoko.com/datasheets/Smartgloves_I_Technical_Specifications_v1.0.0_External.pdf)
- Smartgloves II marketing says tracking accuracy "improved significantly" with no numbers — [Rokoko Smartgloves II](https://www.rokoko.com/products/smartgloves-ii)
- A third-party guide reports raw Smartglove data occasionally show inter-finger collision and thumb
  opposition artefacts (low-quality source) — [MoCap Online guide](https://mocaponline.com/blogs/mocap-news/mocap-gloves-finger-tracking-guide)
- Thumb CMC is a saddle joint with two non-orthogonal, non-intersecting axes; fixed-axis models work
  for most hand joints but struggle with the thumb; reported anatomy varies widely — [Santos & Valero-Cuevas 2006](https://biomechatronics.ucla.edu/wp-content/uploads/2011/05/santos-and-valero-cuevas-2006-reported-anatomical-variability-naturally-leads-to.pdf); [PMC4574857](https://pmc.ncbi.nlm.nih.gov/articles/PMC4574857)
- MANO thumb axes are non-anatomical and produce twisted thumbs unless re-aligned — [HO-3D_v3](https://arxiv.org/pdf/2107.00887)
- Glove calibration matters most for the thumb: CyberGlove III calibration work treats joint RMSE > 45° as
  a failed calibration and finds thumb MCP and IP gain most from improved calibration — [Comparison and Improvement of CyberGlove III Calibration Methods](https://ieeexplore.ieee.org/document/10474220/)

### Inferences
**(2) Glove/suit fixes — legitimate, apply to new recordings:**
- Record a **calibration block** in every take (before the sign, after the pre-sign hold): flat hand
  palm to camera with thumb adducted, a full fist, thumb fully abducted ("thumb out"), and a pinch
  (thumb-index opposition). Recalibrate the gloves (Straight/pray pose) immediately before each take.
- Check whether the Rokoko Studio export has independent rotation on `HandThumb1` vs `HandThumb2/3`
  over the take; if the metacarpal and distal segments always rotate in a fixed ratio, the glove cannot
  support `thumb_flexion` as defined, and this should be stated rather than tested.

**(3) Definition alignment (offsets) — legitimate only if measured in a recorded hold and pre-registered:**
- **Thumb measure that does not depend on the solver's split:** e.g. whole thumb (MCP→tip) against
  the index metacarpal or the palm normal, or thumb-tip distance to index MCP normalised by hand length.
  Choose before the next take; sign 2 rescoring with it is exploratory.
- **Keypoint-vs-bone location:** the 21-point "thumb CMC" (MANO joint / OpenPose index 1) and Mixamo
  `HandThumb1` need not be the same anatomical point — the same kind of definition offset the project
  found at the shoulders (`joint_offsets.py`). Verify by comparing both in the flat-hand calibration pose.
- **Per-finger definition offset from the calibration block** (mirroring `pre_sign_hold`): flat-hand and
  fist poses are well seen from the front (unlike the rest pose), so the existing objection to a finger
  offset ("rest-pose hand too poorly seen") does not apply to them. Subtracting the +35° (or ring −21°)
  estimated from sign 2's own sign frames would be post-hoc leniency and must not be done.

### Gaps
- No independent Rokoko Smartglove finger-angle validation (peer-reviewed or white paper) found.
- Rokoko Studio's actual hand solver (thumb coupling, axis conventions) is undocumented publicly.
- No source documenting the exact anatomical location of MANO's thumb-root keypoint relative to the CMC.

---

## 4. Data-glove vs optical/video validation: typical per-finger agreement

### Takeaway
Across glove technologies, typical agreement with optical/CT references is ~5–10° for fingers after
good calibration, with the thumb consistently worst (about twice the finger error) and distal joints
unreliable; ring/pinky and thumb errors of 20–35° are outside what calibrated gloves usually show,
pointing to calibration or definition mismatches rather than intrinsic glove limits.

### Cited Findings
- Early CyberGlove evaluation: mean thumb-sensor error 11° (SD 9°) vs 6° (SD 3°) for finger sensors — [Evaluation of the CyberGlove](https://www.creact.co.jp/communication/paper/cyberglove/file/Evaluation-of-Cyberglove.pdf)
- CyberGlove II vs static CT on 15 joint angles: DIP sensors highly inaccurate; excluding them improved
  agreement but considerable differences remained — [PMC4997816](https://pmc.ncbi.nlm.nih.gov/articles/PMC4997816/)
- Instrumented glove calibrated against optical tracking: thumb mean error within about ±5° with the
  reference calibration; notes earlier studies used signed errors and skipped distal joints — [Assessing joint angles via optical tracking and calibrating instrumented glove](https://www.researchgate.net/publication/225449364_Assessing_joint_angles_in_human_hand_via_optical_tracking_device_and_calibrating_instrumented_glove)
- Kinect-based in-the-wild glove calibration: about ±5° RMSE over 21 joints (older, self-reported) — [Calibration of kinematic body sensor networks](https://www.researchgate.net/publication/261240137_Calibration_of_kinematic_body_sensor_networks_Kinect-based_gauging_of_data_gloves_in_the_wild)
- IMU/magnetic glove vs optical: fingertip RMS position difference 5 ± 0.5 mm for flexion-extension — [JNER 2014](https://jneuroengrehab.biomedcentral.com/track/pdf/10.1186/1743-0003-11-70)
- IMU glove benchmarked against Vicon with a 20-DoF hand model (values not extracted) — [Kieliba 2019](https://zenodo.org/records/2575385/files/Kieliba_2019.pdf)
- IMU smart glove vs robotic arm: RMSE 1.36–5.26° at 90° rotations — [Sensors 2025, PMC11722738](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11722738/)

### Inferences
- A realistic target for a calibrated glove vs a good reference is ~5–10° RMS per finger and ~10–15° for
  the thumb. With HaMeR's own error on occluded fingers added, 20° margins are reasonable for index/
  middle but tight for thumb and folded ring/pinky unless the reference is improved (§1).
- Ring −21° constant (suit less curled) is a candidate for the ring/pinky sharing one sensor-to-bone
  mapping or for HaMeR under-reading curl on folded fingers; a fist in the calibration block separates
  these (glove reads full curl or not).

### Gaps
- No Manus/StretchSense vs optical per-finger RMSE figures were retrieved; no Rokoko-specific study.
- No study of IMU glove vs monocular MANO-regressor (HaMeR/WiLoR) agreement found.

---

## 5. Handshape-level similarity in sign-language research

### Takeaway
Sign-language phonology treats handshape as categorical (selected fingers + their flexion/spread
features), and computational work scores handshape similarity from joint angles (mean absolute angle
difference; Keane's articulatory model validated against deaf signers' similarity ratings). No
published joint-angle tolerance defines "same handshape", so a categorical match is a sensible
*additional* claim for an avatar's intelligibility, but not a replacement for per-angle RMS in a
measurement-agreement study.

### Cited Findings
- Keane et al. (2017) built handshape-similarity measures on an Articulatory Model of Handshape (joint
  angles); a positional-similarity method predicted deaf signers' similarity ratings more reliably than a
  contour-difference method — [Cambridge, Phonology: A theory-driven model of handshape similarity](https://www.cambridge.org/core/journals/phonology/article/abs/theorydriven-model-of-handshape-similarity/7866387C876A6AF17A22FBC1EED0A8C8)
- ASL fingerspelling work defines handshape distance as mean absolute difference between corresponding
  3D joint angles (MediaPipe landmarks, triplets of adjacent landmarks), wrapped modulo 2π — [arXiv 2406.04024](https://arxiv.org/html/2406.04024)
- The amount of acceptable phonetic variation within a handshape is poorly understood; no comprehensive
  joint-angle analysis of handshape existed — [Formal analysis of contrast and iconicity in handshapes](https://www.researchgate.net/publication/263751249_A_formal_analysis_of_phonological_contrast_and_iconicity_in_sign_language_handshapes)
- Fine contrasts (e.g. bent-5 vs claw-5) are hard to separate even for learned handshape representations — [arXiv 2509.18309](https://arxiv.org/html/2509.18309)
- Dataglove measurement of joint angles in sign-language handshapes exists (Eccarius & Brentari 2012) —
  [Sign Language & Linguistics 15:1](http://www.jbe-platform.com/content/journals/10.1075/sll.15.1.03ecc) (full text 403; content not verified)

### Inferences
- **Proposed handshape-level claims (all exploratory until pre-registered):**
  1. *Categorical:* map suit and reference to a phonological description of the target ISL handshape:
     selected fingers (extended vs flexed), thumb state (opposed/unopposed, across/out), spread
     (spread/unspread). Agreement = same category on ≥ X% of held frames; report Cohen's kappa
     across frames. For a "V", the key features are index+middle extended and spread, ring+pinky flexed,
     thumb across — on sign 2 these are what HaMeR and the suit already share.
  2. *Weighted feature distance:* weight selected fingers more than unselected ones (phonology treats
     unselected-finger position as less contrastive), e.g. mean absolute angle difference à la arXiv
     2406.04024 with weights fixed in advance.
  3. Keep per-angle RMS as the measurement claim; the categorical claim answers "would a signer read
     the same handshape", which is the product's real question.
- Choosing a categorical/weighted metric now, after seeing that sign 2 fails on unselected fingers (ring,
  pinky) and the thumb, is exactly the kind of choice that must apply only to later takes; sign 2 under it
  is exploratory.

### Gaps
- No published joint-angle tolerance per phonological handshape; Keane's ratings are for ASL, not ISL.
- Eccarius & Brentari (2012) full text not accessible (HTTP 403); its findings on within-handshape
  variability are not summarised here.
- No validated ISL handshape inventory with feature specifications was retrieved.
