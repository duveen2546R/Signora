# Measurement error of markerless keypoints and how to model, reduce and propagate it into upper-body joint angles

Scope note. These notes add to, and do not repeat, the four earlier reports (`reports/3D upper body pose estimation.md`, `Software only equivalence improvements.md`, `Improving single take equivalence.md`, `Single take equivalence method validity.md`). Items already established there (focal pinning, hand-labelled frames, second-stage hand crop, lag draws, shoulder semantics, RTMW hand AP 66.3, PoseBench blur drop, Needham offsets, WiLoR vs HaMeR) are referenced only where a new number or a re-check changes the picture.

Evidence labels used below: **[abstract]** = read from the paper's abstract or page; **[search summary]** = taken from a search-engine summary, full text not opened, verify before quoting; **[in-house]** = computed for these notes with the project's `.venv` (numpy/scipy), no external source.

Access limits during this research: PMC and HAL pages were blocked by bot protection, one workshop PDF could not be parsed, and web search was rate-limited for part of the session. Affected items are listed under Gaps.

---

## 1. How accurate are current whole-body and hand models on shoulders, elbows, wrists and hands (px / mm / PCK / degrees)?

### Takeaway
With calibrated multi-view video and a constrained body model, upper-limb angles reach about 2–6° RMSE against markers on slow clinical tasks, but shoulder peaks are systematically underestimated and direct keypoint-vector angles sit nearer 8–10°. Finger and hand-segment angles from markerless video are an order worse (10–22° RMSE), degrade with speed, and no model has been validated on signing; Sapiens is the only whole-body model with clear evidence of robustness to signing occlusions, and it is not CPU-friendly.

### Cited Findings

Whole-body 2D benchmarks (hands are the weakest region in every model)
- RTMW-l reaches 70.2 whole-body mAP on COCO-WholeBody **[abstract]** — [RTMW, arXiv 2407.08634](https://arxiv.org/abs/2407.08634v1)
- Sapiens-2B at 1024×768 is listed at 70.4 hand AP and 74.4 whole-body AP on COCO-WholeBody; DWPose-l at 384×288 at 62.1 hand AP; RTMW-x at 66.4 hand AP **[search summary of secondary tables, not the Sapiens paper]** — [Sapiens evaluation guide (mirror)](https://gh.hhj520.top/mihai-ailioai/sapiens/blob/main/docs/evaluate/POSE_README.md); [HyperAI leaderboard](https://hyper.ai/en/sota/tasks/2d-human-pose-estimation/benchmark/2d-human-pose-estimation-on-coco-wholebody-1); [RTMW paper](https://arxiv.org/pdf/2407.08634)
- Sapiens natively runs 1K-resolution inference and scales from 0.3 to 2 billion parameters **[abstract]** — [Sapiens, arXiv 2408.12569](https://arxiv.org/abs/2408.12569)
- SDPose (diffusion prior) reports 67.3 hand AP / 72.8 whole-body AP and lists RTMPose-x at 59.0 hand AP **[search summary]**; it claims performance comparable to Sapiens on COCO and the best zero-shot cross-domain results **[abstract]** — [SDPose, arXiv 2509.24980](https://arxiv.org/pdf/2509.24980)

Signing-specific evidence
- Eight estimators on signing video (University of Zurich, Apr 2026): on 15 occluded Signsuisse signs, Sapiens was correct in 15/15, MediaPipe 73%, OpenPose 67%, SDPose 47%, AlphaPose 40%, MMPose WholeBody 33%, OpenPifPaf 7%, SMPLest-X 0%. MMPose and SDPose always output a hand "but often in impossible positions (e.g. backward-bent fingers)". The authors suspect Sapiens is affected by fast movement. No pixel error, PCK, left/right-swap or motion-blur metric is reported — [O'Brien et al., arXiv 2604.24609](https://arxiv.org/html/2604.24609)
- Under synthetic diagonal motion blur at least 50% of hands were not identified by MediaPipe Hands and more than 80% by BodyHands; occluding only four hand joints also degraded all four tested models **[abstract]** — [Pu et al. 2023, via Consensus](https://consensus.app/papers/details/fb7e6a74c5bc51dba3d1fb16257d410a/?utm_source=claude_code)

Upper-limb angles in degrees against marker-based capture
- Multi-view webcams + differentiable biomechanical model, 15 stroke patients, drinking task: median RMSE 2–5° for joint angles, median r > 0.95; trial-to-trial bias was consistent within a session (IQR of bias about 1–3°) **[abstract]** — [Cotton et al., arXiv 2411.14992](https://arxiv.org/abs/2411.14992v1)
- Theia3D, Box-and-Blocks test in children: RMSD below 6° for all upper-extremity angles, but computed on **demeaned** angles; Bland–Altman "confirmed the existence of measurement bias between the systems" **[abstract]** — [Hansen et al. 2024](https://consensus.app/papers/details/2c43500e8df45e6cabffd16853f2ac31/?utm_source=claude_code)
- Shoulder/elbow/wrist flexion–extension, 10 participants: ICC > 0.91 (elbow) and > 0.94 (shoulder), but "a systematic underestimation of maximum flexion, especially at the shoulder", attributed to occlusion and joint geometry rather than temporal noise **[abstract]** — [Francia et al. 2026](https://consensus.app/papers/details/9fabcdafd4645eb7ac96cfb586d2f6b9/?utm_source=claude_code)
- Single Azure Kinect, 12 adults, ten upper-limb tasks: shoulder elevation RMSE 8° with OpenSim IK vs 9° with direct coordinate-frame angles; shoulder rotation 21° with both; pronation–supination unreliable **[abstract]** — [Scott et al. 2025](https://consensus.app/papers/details/6ca4b71d12c7528881a0dd128918050f/?utm_source=claude_code)
- OpenCap (two smartphones) meta-analysis, 11 studies, 184 participants, 1087 RMSE values: pooled RMSE 5.88°, 4.94° after trim-and-fill; "marked variability … particularly in high-velocity movements and complex joint actions" **[abstract]** — [Çabuk et al. 2025](https://consensus.app/papers/details/f59b1304923c517d90baa460ab4de789/?utm_source=claude_code)
- OpenCap scoping review of 51 studies: accuracy "generally higher for lower-extremity measurements than for upper-extremity measurements" **[abstract]** — [Zhang et al. 2026](https://consensus.app/papers/details/2213abd4e01f5014b3deaf0c8158090d/?utm_source=claude_code)
- OpenCap lower-limb reference point: grand mean 3.85° MAE / 4.34° RMSE over 437 trials **[abstract]** — [Turner et al. 2024](https://consensus.app/papers/details/9245df4285745451bb5953b029c5e7b1/?utm_source=claude_code)
- Two-camera reaching study: MAE about 2° across velocities and joints; larger errors were attributed to keypoint occlusion rather than to speed **[search summary]** — [Avni et al. 2023, bioRxiv](https://www.biorxiv.org/content/10.1101/2023.03.16.532711.full.pdf)

Hands and fingers in degrees / mm
- Vicon vs MediaPipe vs Leap Motion 2, 11 participants, six tasks at three speeds: MediaPipe mean finger-joint RMSE 22.5° (r = 0.45), Leap 14.8° (r = 0.58); "greater movement speed led to significantly higher RMSE (p < 0.001)" for MediaPipe but not for Leap **[abstract]** — [Sprague et al. 2025](https://consensus.app/papers/details/w:f2fd26c7-ed8a-44e2-8150-5c7f7df569f2/?utm_source=claude_code)
- Multi-device fused MediaPipe with OpenSim hand IK, 15 participants: average finger-angle RMSE 10.9° vs 14.7° for Leap **[abstract]** — [Maggioni et al. 2025](https://consensus.app/papers/details/w:d619ac00-7e97-4ce9-a6fb-f4f770a04ac8/?utm_source=claude_code)
- MediaPipe + Anipose, 4 webcams: camera subsets changed finger joint angles by up to 20°; the best 2-camera placements stayed within 4° of the 4-camera result **[abstract]** — [Mulla et al. 2025](https://consensus.app/papers/details/w:c78aeadc-f75b-4760-9f0d-eada8dcbe6fc/?utm_source=claude_code)
- OpenPose fingers from one RGB camera vs optical: error below 11°; MCP flexion mean difference 6.82° "due to occlusion" **[abstract]** — [Gionfrida et al. 2022](https://consensus.app/papers/details/2b982f32ef3851da8889eaabf28df729/?utm_source=claude_code)
- WiLoR and HaMeR were about 2 mm more accurate than HoloLens 2 during object interaction (multi-camera triangulated ground truth); occluding-object opacity mattered by only 0.1 mm **[abstract]** — [Manzone et al. 2026](https://consensus.app/papers/details/25bb4ae295a250648188baa055c0452e/?utm_source=claude_code)
- Multi-view biomechanical arm+hand fitting: the best hand keypoint detector gave "only several millimeters" reconstruction error; end-to-end optimisation beat two-stage triangulate-then-OpenSim-IK **[abstract]** — [Firouzabadi et al. 2024](https://consensus.app/papers/details/ffa625b160975015a26be424ab531e76/?utm_source=claude_code)
- Follow-ups from the same group: the two-stage method failed to converge on 15% of dexterous-hand recordings; a monocular version reports about 10° finger-angle error and about 6 mm hand position error after Procrustes alignment **[search summary]** — [arXiv 2607.02796](https://arxiv.org/abs/2607.02796); [arXiv 2605.09258](https://www.alphaxiv.org/abs/2605.09258)

### Inferences
- The 2–6° figures all come from slow, mostly sagittal clinical tasks, multi-camera rigs, board calibration and a constrained body model. SignSure differs on every one of those axes (two views, fast motion, direct vector angles). A realistic expectation for the video reference alone is 5–9° RMS on elbows and shoulder elevation and well above 10° on any hand-segment angle, which by itself consumes most of the ~9° true-RMS budget at ±15°.
- Hansen's use of demeaned RMSD and Cotton's "bias consistent within a session" are independent support for SignSure's pre-sign-hold offset rule: published upper-limb agreement figures are, in effect, offset-removed too. Francia's peak underestimation is independent support for the earlier finding that the shoulder gap grows with elevation and is not a constant.
- For signing hands the evidence favours (a) Sapiens for occlusion robustness, (b) WiLoR/HaMeR-class dedicated hand models for articulation. Whole-body RTMW/DWPose hands are the worst-supported choice under occlusion (33% correct, confident wrong outputs). Only four MCP points are needed for the knuckle centre, so a dedicated hand model on a native-resolution crop is the proportionate change; Sapiens-1B/2B is a GPU-only option for an offline "second opinion" (speculative for CPU: no runtime evidence found).
- No direct head-to-head of "dedicated hand crop vs whole-body hand keypoints" in degrees was found. The indirect case is the resolution argument from the earlier reports plus Firouzabadi's finding that the choice of hand detector materially changes reconstruction error.

### Gaps
- No published marker-based validation of RTMW/RTMPose/DWPose (or Pose2Sim with RTMPose) upper-limb angles was found; Pose2Sim's validation remains lower-limb.
- No dedicated OpenCap upper-extremity validation with per-joint shoulder/elbow/wrist RMSE was found; only the reviews' statement that upper is worse than lower.
- No study reports wrist radial–ulnar deviation or hand-segment orientation error for markerless video against markers.
- No benchmark measures left/right hand swaps or hand-over-hand errors for any model on signing data (O'Brien et al. do not report them).
- Scott et al. full text (PMC12416023) was blocked; only abstract-level numbers are used.

---

## 2. What does the empirical keypoint error distribution look like, are confidences calibrated, and can they become per-keypoint covariances?

### Takeaway
Keypoint residuals are sharper-peaked and heavier-tailed than Gaussian (Laplace or Student-t fit better), with a separate population of gross errors (inversions, swaps, misses) that confidence scores do not reliably flag. Confidence is usable as an uncertainty only after post-hoc calibration on labelled data; TTA spread has no published calibration evidence for keypoints and should be treated as uncalibrated until scaled against labelled frames.

### Cited Findings

Shape and taxonomy of errors
- COCO error taxonomy: "Good" ks ≥ 0.85; jitter 0.5 ≤ ks < 0.85; inversion (wrong keypoint of the same person, usually left/right); swap (another person's keypoint); miss (ks < 0.5 to everything). About 75% of predicted keypoints were Good, i.e. about 25% carry a localisation error. Jitter is the most frequent but least damaging; misses cost about 15% AP, inversions about 4% AP. Inversions "occur mostly on well-visible instances" and are largely independent of overlap; misses rise as visible keypoints fall — [Ronchi & Perona, ICCV 2017](https://ar5iv.labs.arxiv.org/html/1707.05388)
- Multi-camera OpenPose vs markers: 47% of joint MAEs < 20 mm, 80% < 30 mm, 10% > 40 mm; the > 40 mm cases were tracking failures such as "replacing one segment with another" **[abstract]** — [Nakano et al. 2019](https://consensus.app/papers/details/2f4f544108ad558dbf0071fe9e8e1d84/?utm_source=claude_code)
- Regression with a learned (flow) residual density instead of a fixed Gaussian/Laplace gained 12.4 mAP on COCO; "a density function closer to the true distribution leads to a better regression performance" **[abstract]** — [RLE, arXiv 2107.11291](https://arxiv.org/abs/2107.11291)
- Laplace heteroscedastic regression beats Gaussian on COCO (73.2 vs 70.7 mAP; AUSE 0.221 vs 0.225); the learned residual density has a peak "sharper than the Gaussian, with heavier tails" and more vertical than horizontal spread; no kurtosis or tail index is reported — [Liu et al., arXiv 2505.02287](https://arxiv.org/html/2505.02287v1)
- Post-hoc probabilistic heads on YOLO-Pose (COCO): "Student-t calibration best captures the empirical residual distribution"; a 2×2 dispersion matrix per keypoint is learned with the base model frozen **[abstract]** — [Klushyn et al. 2026](https://consensus.app/papers/details/3e5c5bf99a595740a705407da30c1282/?utm_source=claude_code)
- Multiview biomechanical fitting: a half-normal keypoint likelihood **diverged**; exponential (Laplace-like) was chosen, half-Cauchy a close second — [Cotton & Sinz, arXiv 2502.06486](https://arxiv.org/html/2502.06486v1)

Calibration of confidences
- Existing 2D pose methods "are poorly calibrated"; closed-form fixes cannot close the gap; a small post-hoc network (CCNet) is needed **[abstract]** — [Gu et al., arXiv 2311.17105](https://arxiv.org/abs/2311.17105v1)
- Confidence scores are "unreliable in indicating the accuracy of estimation results, particularly in occlusion situations" **[abstract]** — [Jiang et al., ICASSP 2024](https://consensus.app/papers/details/37a161156347581c9178eea6ad890f05/?utm_source=claude_code)
- Heatmap-based landmark localisation: predicted uncertainty "does not highly correlate with prediction error" **[search summary]** — [arXiv 2203.02351](https://arxiv.org/abs/2203.02351)
- Deep regression uncertainty is "systematically underestimated"; a single scalar σ-scaling fitted on a held-out calibration set repairs it **[search summary]** — [Laves et al., arXiv 2104.12376](https://arxiv.org/pdf/2104.12376.pdf)
- Detector scores "are not calibrated"; Cotton & Sinz therefore learn the error width as a monotone second-order polynomial of the score (softplus), jointly with the fit — [arXiv 2502.06486](https://arxiv.org/html/2502.06486v1)

Routes to per-keypoint covariance
- Post-hoc Gaussian-mixture-plus-uniform fit to raw heatmaps, no retraining: the "calibrated geometric covariance volume outperforms standard peak-intensity heuristics" for out-of-distribution detection under severe occlusion; TTA can then aggregate distributions instead of points (Oct 2026 preprint) **[abstract]** — [arXiv 2610.14093](https://arxiv.org/abs/2610.14093v1)
- Conformal keypoint detection turns heuristic detections into circular/elliptical sets with user-chosen marginal coverage (e.g. 90%) and propagates them geometrically to a pose set; validated on LineMOD-Occlusion (objects, not humans) **[abstract]** — [Yang & Pavone, CVPR 2023](https://arxiv.org/abs/2303.12246v1)
- Follow-up (SLUE): joint coverage across many keypoints degrades because keypoint errors are correlated **[aggregator summary, unverified]** — [arXiv 2511.21666 summary](https://www.emergentmind.com/papers/2511.21666)
- Conformalised multi-hypothesis 3D pose (CHAMP) exists but concerns 2D→3D lifting hypotheses, not 2D keypoint error **[abstract]** — [arXiv 2407.06141](https://arxiv.org/abs/2407.06141v2)
- Sample-based pose metrics reward overconfident distributions, so accuracy tables say nothing about calibration **[search summary]** — [arXiv 2210.11179](https://ar5iv.labs.arxiv.org/html/2210.11179)

Dependence on blur
- Motion blur and contrast have the largest impact on robustness across 60 models; higher input resolution "does not have a noticeable effect on robustness" (it raises clean accuracy only) **[search summary of PoseBench]** — [PoseBench, arXiv 2406.14367](https://arxiv.org/abs/2406.14367)
- None of the standard human-pose datasets contains significant motion blur **[search summary]** — [Zhao et al., ICCV 2023](https://openaccess.thecvf.com/content/ICCV2023/papers/Zhao_Human_from_Blur_Human_Pose_Tracking_from_Blurry_Images_ICCV_2023_paper.pdf)

### Inferences
- The right generative picture is a three-part mixture: a sharp core (Laplace/Student-t jitter), a moderate "shared" component (label-convention and blur-induced offsets that persist over several frames), and rare gross errors (inversion/miss). SignSure's Gaussian AR(1) models only the first, with the wrong tail.
- Inversions happen on well-visible, confident instances. This matches the project's observation that failures are "confident and systematic" and means confidence gating cannot be the only defence; a two-view geometric check (epipolar residual) or a left/right consistency check across time is needed.
- TTA (mirror, box scale, box shift) perturbs the crop but not the image content, so blur, occlusion and label bias are common to all replicates. No paper was found that quantifies the ratio of true error to TTA spread for keypoints. The defensible procedure is the one the regression-uncertainty literature converges on: fit a scalar (or per-joint) multiplier on labelled frames (σ-scaling / split conformal), then use the scaled spread.
- Local code check (in-house, `.venv/lib/python3.12/site-packages/rtmlib/tools/pose_estimation/post_processings.py`): rtmlib decodes RTMW by plain `argmax` of the SimCC x and y vectors with split ratio 2, so coordinates are quantised to 0.5 model-input pixels (about 1.2–1.3 native px in a 1080p view at the 2.4–2.6× downscale noted earlier) and the "score" is the mean of the two axis maxima. Two consequences: still-frame jitter can be artificially low because the argmax bin is sticky when nothing moves, and the full SimCC vectors (a per-axis discrete distribution) are discarded although they would give a sub-bin expectation and a per-axis variance for free. A per-frame σ from the SimCC spread is cheap to add but must be calibrated like any other confidence (speculative as to gain: RTMPose trains with Gaussian label smoothing, so the raw spread partly reflects the training target, not the error).

### Gaps
- No measurement of the tail index (kurtosis, Student-t ν, outlier fraction) of RTMW/DWPose pixel residuals on any dataset, and none on signing video.
- No evidence on the temporal autocorrelation of real keypoint error during motion beyond SmoothNet's qualitative "long-term jitter" already cited in the earlier report.
- No direct evidence on how much TTA spread or still-frame jitter under-estimates true error for keypoints; the earlier report's "1.5× motion/rest" remains an assumption.
- Conformal keypoint methods have not been demonstrated on human whole-body or hand keypoints with temporally dependent frames; exchangeability fails within a take, so coverage would hold only across labelled frames sampled from the same take.

---

## 3. How large is the systematic bias of keypoints versus anatomical joint centres, and what do IK, marker augmentation, mesh fitting or kinematic smoothing actually buy for the upper limb?

### Takeaway
Keypoints are consistently offset from anatomical joint centres by centimetres, and the offset is pose-dependent at the shoulder; model-based remedies help most for the lower limb and for depth noise, and the only upper-limb head-to-head found shows a 1° gain from IK. Nothing published shows that a marker augmenter or body-model fit removes the shoulder-elevation gap, so the earlier conclusion stands: it is a definition problem, and the constraint-based tools are worth adopting mainly for noise and outlier control.

### Cited Findings
- OpenPose/AlphaPose/DeepLabCut joint centres differ systematically from marker-based centres by about 30–50 mm at hip and knee, "most likely due to mislabeling of ground truth data in the training datasets"; 1–15 mm at the ankle **[abstract]** — [Needham et al. 2021](https://consensus.app/papers/details/aa33d7bd92135d3fbbb6de2b7237908d/?utm_source=claude_code)
- Theia3D joint-centre RMSE below 28 mm for all lower-limb joints; authors call for better "markerless keypoint model definitions" **[abstract]** — [Ripic et al. 2023](https://consensus.app/papers/details/37ed848240605735b559fbcbc13a6090/?utm_source=claude_code)
- Pose2Sim states the mechanism directly: 2D pose models "can suffer from biases in joint pose localizations, which are reflected in triangulated coordinates, and then in 3D joint angle estimation"; a constrained OpenSim model is "meant to mitigate these errors". Even so the hip in running kept a systematic 15° offset; mean errors were 3.0–4.1° **[abstract]** — [Pagnon et al. 2022](https://consensus.app/papers/details/8ac7757bd5a556999b15ffdd599152fc/?utm_source=claude_code)
- OpenCap marker enhancer (LSTM, trained on 1176 subjects / 1433 h of synthetic keypoint–marker pairs): on real OpenCap video, IK from keypoints directly gave 9.6 ± 1.5° mean error (up to 43.1°), with the enhancer 4.1 ± 0.3°; these figures cover 21 lumbar and lower-body degrees of freedom only. The separate arm model (7 arm/shoulder keypoints → 8 arm markers) has larger marker error than the body model (LSTM 16.3 mm vs 10.0 mm) and was trained on about 69% of the data. No upper-limb angle error is reported. Training noise was Gaussian with SD 18 mm. The original enhancer failed on unseen movements (mean 40.4°, max 252°) — [Falisse et al., bioRxiv 2024.07.13.603382](https://www.biorxiv.org/content/10.1101/2024.07.13.603382.full); [journal version](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12198419/)
- IK vs direct angles, upper limb, same data: 8° vs 9° shoulder elevation; no gain for rotation (21° both) **[abstract]** — [Scott et al. 2025](https://consensus.app/papers/details/6ca4b71d12c7528881a0dd128918050f/?utm_source=claude_code)
- Upper-limb angles from visual-inertial units vs optical: 7.9° RMSE when both systems used the same segment-calibration procedure, above 10° when procedures differed; multi-body IK was more reliable than per-segment IK with inaccurate data **[abstract]** — [Adjel et al. 2025](https://consensus.app/papers/details/a771ce077155503096f90bf9feda7f5a/?utm_source=claude_code)
- End-to-end fitting of a biomechanical arm+hand model to multi-view keypoints through an implicit time→pose function (which also scales the model) outperformed two-stage triangulation + OpenSim IK **[abstract]** — [Firouzabadi et al. 2024](https://consensus.app/papers/details/ffa625b160975015a26be424ab531e76/?utm_source=claude_code)
- Implicit-function trajectory reconstruction with a top-down detector gave "accurate, smooth and anatomically plausible trajectories" (8 mm step-width noise vs GaitRite) **[abstract]** — [Cotton et al., arXiv 2303.02413](https://arxiv.org/abs/2303.02413v2)
- Bone-length penalties plus a Kalman filter on bone lengths cut monocular BlazePose 3D MPJPE by 10.2% and segment-angle error by 16.6% on Physio2.2M **[abstract]** — [Leuthold et al. 2025](https://consensus.app/papers/details/97efc06d173c56e6b7cc903e797484b2/?utm_source=claude_code)
- 2026 narrative review of 12 markerless pipelines: keypoints have "unclear anatomical definition and potential physically implausible trajectories"; "few approaches use a confidence-weighted triangulation"; almost all run multibody kinematics optimisation; evaluation is limited to comparisons with marker-based kinematics in young healthy adults **[abstract]** — [Chaumeil et al. 2026](https://consensus.app/papers/details/0cb907be74035cc2b6d748ce8f5effd3/?utm_source=claude_code)
- Pose2Sim's available filters: Butterworth, Kalman (constant-acceleration model with a measurement-vs-process trust ratio, no cutoff), GCV spline, LOESS, median, Gaussian, Butterworth on speed, plus a Hampel outlier filter (window 7) **[search summary]** — [Pose2Sim on PyPI](https://pypi.org/project/pose2sim/0.5.2/); [release notes](https://science.ecosyste.ms/projects/1403/releases)

### Inferences
- The marker-enhancer result (9.6° → 4.1°) is the strongest published evidence that point semantics, not noise, dominate direct-keypoint angle error, but it is lower-body evidence. Its arm model is weaker, is unvalidated in degrees, and was trained on gait/sport-like motion at 18 mm noise; signing is out of distribution and the first enhancer failed badly out of distribution. Using it would also replace SignSure's transparent vector angles with a learned mapping whose own bias would need validating. Recommendation: do not adopt as the reference; at most run it as a labelled exploratory comparison.
- A biomechanical model fitted to video only (never to the FBX) is compatible with the independence constraint. What it would buy for SignSure is (i) constant bone lengths across the take, which removes the along-bone part of depth noise, (ii) rejection of physically impossible frames, (iii) a principled posterior instead of a parametric bootstrap. What it would cost is a new estimand (model joint centres) on both sides of the comparison, and for Cotton-style fitting a GPU and a research code base. With two views and nine vector angles, the proportionate version is a take-level bone-length-constrained refit of the triangulated points (CPU, scipy least squares), validated in the existing simulator.
- Adjel's 7.9° vs > 10° is a direct quantitative analogue of SignSure's situation: mismatched segment definitions cost more than sensor noise. It supports spending effort on shared definitions (shoulder point, knuckle centre, trunk axis) before any modelling upgrade.
- The elbow carrying-angle offset (11–13°) is a constant-in-pose anatomical property and is legitimately handled by the hold offset. The shoulder offset is pose-dependent (Francia's peak underestimation), so no constant can absorb it; neither IK nor the enhancer has published evidence of fixing it.

### Gaps
- No study quantifies shoulder keypoint offset as a function of humeral elevation, nor upper-limb angle error with vs without a marker augmenter.
- No published comparison of SMPL-X/SMPL mesh fitting against direct keypoint angles in degrees for the upper limb (the earlier report found none either).
- No evidence on Kalman/RTS smoothing vs Butterworth for upper-limb angle accuracy against markers; Pose2Sim offers the filters but publishes no upper-limb comparison.

---

## 4. Noise-induced bias in unsigned vector angles and RMS statistics: theory, and is subtracting the Monte Carlo mean the right correction?

### Takeaway
The bias of an unsigned 3D angle is a Rician-type effect: about (σ²/2)·cot θ away from the ends and a hard floor of about 1.25σ at 0°, where σ is the angular noise of the segment direction. Subtracting the Monte Carlo mean is the first-order (linear SIMEX) correction; it works once the true angle exceeds roughly 2σ but leaves more than half the bias in place near 0°, which is exactly where wrist deviation, trunk twist and a straight elbow live.

### Cited Findings
- The exact distribution of the angle between two vectors perturbed by Gaussian noise, with separate asymptotics for small angles, angles near π/2 and large angles, is classical — [Pawula, Rice & Roberts 1982, record](https://portfolio.erau.edu/en/publications/distribution-of-the-phase-angle-between-two-vectors-perturbed-by-/)
- The same phenomenon is standard in polarimetry: an angle-dispersion estimator is positively biased for small true values and negatively for large ones, with the largest bias at a true value of zero even at high signal-to-noise **[search summary]** — [arXiv 1608.07105](https://arxiv.org/pdf/1608.07105); the amplitude (polarisation-fraction) estimator needs an explicit noise-bias term **[search summary]** — [arXiv 1407.0178](https://arxiv.org/pdf/1407.0178)
- For estimators defined through a nonlinear quotient/projection, the bias is quadratic in the noise level near zero noise and is driven by curvature **[search summary]** — [arXiv 1610.01502](https://arxiv.org/pdf/1610.01502)
- SIMEX (simulation–extrapolation) is a standard, model-agnostic measurement-error correction; regression calibration, deconvolution, validation/replication data and "checking the classical error model" are the other standard tools — [Carroll, Ruppert, Stefanski & Crainiceanu 2006, *Measurement Error in Nonlinear Models*](https://consensus.app/papers/details/d049f4337b8b549f85b7a63c76eee887/?utm_source=claude_code)
- The quadratic extrapolant is the usual SIMEX default but "may be suboptimal" when measurement error is severe; a higher-order polynomial extrapolant with model averaging (GSIMEX) is proposed **[abstract]** — [Chen et al. 2026, Statistics in Medicine](https://consensus.app/papers/details/9a13fd87beb25566bbc5be095a897c1a/?utm_source=claude_code)

### Inferences
All numbers in this subsection are **[in-house]** Monte Carlo (unit segment direction, isotropic 3D endpoint noise with per-axis angular SD σ; 400 000 draws for the bias table, 4000 × 400 for the corrections).

- Bias of the raw unsigned angle (degrees):

  | true angle | σ = 2° | σ = 5° | σ = 10° |
  |---|---|---|---|
  | 0° | +2.51 | +6.27 | +12.53 |
  | 5° | +0.42 | +2.74 | +8.29 |
  | 10° | +0.20 | +1.37 | +5.46 |
  | 20° | +0.09 | +0.61 | +2.68 |
  | 45° | +0.03 | +0.22 | +0.91 |
  | 90° | 0.00 | +0.01 | 0.00 |
  | 150° | −0.06 | −0.40 | −1.61 |
  | 170° | −0.20 | −1.36 | −5.46 |

  The simulated values match σ·√(π/2) at 0° (Rayleigh mean) and (σ²/2)·cot θ for θ ≳ 2σ, where σ is in radians inside the formula. The bias is antisymmetric about 90°, so flexion reads high near a straight arm and low near full flexion.
- "Subtract the Monte Carlo mean" computes 2θ̂ − E*[θ̂*] with noise re-added to the already noisy observation. That is SIMEX with a linear extrapolant through λ = 0 and λ = 1. It is exact only if bias is linear in noise variance; near 0° the bias is linear in σ (square root of variance), so it under-corrects:

  | true angle | σ | raw bias | after MC-mean subtraction | quadratic SIMEX (λ = 0…2) |
  |---|---|---|---|---|
  | 0° | 3° | +3.71 | +2.13 | +1.76 |
  | 3° | 3° | +1.62 | +0.31 | +0.08 |
  | 6° | 3° | +0.81 | −0.07 | −0.11 |
  | 0° | 6° | +7.54 | +4.41 | +3.71 |
  | 6° | 6° | +3.35 | +0.73 | +0.27 |
  | 10° | 6° | +2.06 | +0.06 | −0.13 |
  | 0° | 10° | +12.66 | +7.53 | +6.36 |
  | 10° | 10° | +5.37 | +0.93 | +0.12 |
  | 20° | 10° | +2.65 | −0.25 | −0.44 |

  So the current correction is adequate when the true angle is above about 2σ, removes only about 40% of the bias at 0°, and slightly over-corrects in between. Quadratic SIMEX helps in the 1σ–2σ band and barely at 0°. No extrapolant fixes the floor, because at 0° the information about the sign of the deviation is gone.
- Which SignSure angles are exposed: wrist deviation (forearm vs wrist→knuckle centre) is near 0° for a neutral hand and has the largest direction noise (10–14° per frame before filtering, per the earlier report); trunk twist is near 0° at rest; elbow flexion approaches 0° with a straight arm. For these, part of the suit–video difference near neutral is a noise floor of the video side, not disagreement, and it varies with posture, so the constant hold offset cannot remove it. The 6 Hz filter is applied to keypoints before angles are formed, which lowers the effective σ (factor about 0.41 at 60 fps for white noise, see section 5), so the floor on filtered data is smaller than the per-frame table suggests; the structure is unchanged.
- Better than any post-hoc correction is to avoid the rectification:
  1. Use a **signed** angle wherever a reference plane exists (for example wrist deviation signed about the forearm–palm normal, trunk twist signed about the trunk axis). Noise is then zero-mean through neutral and averages out instead of rectifying. This changes the angle definition on both instruments and therefore must be committed before a new take; on After/Action it is exploratory.
  2. Alternatively compare **direction vectors** (chord or geodesic distance between suit and video segment directions in a common trunk frame) and form the RMS there; the noise then enters additively (E[d²] = true² + noise variance), which is the regime in which the RMS claim's "conservative in both directions" argument is exactly true.
  3. If the unsigned definition is kept, replace the linear correction with a parametric-bootstrap bias function evaluated on a de-noised (smoothed) trajectory rather than on the noisy observation, and report angles below 2σ as "at the noise floor" rather than correcting them. Quadratic or GSIMEX extrapolation is a cheap improvement for the 1σ–2σ band only.
- For the RMS statistic the same logic applies one level up: √(true² + σ²) is itself a Rician-type quantity. The pipeline's choice to keep the variance inflation is conservative for a pass; a de-biased companion estimate, √max(RMS² − σ̂²_MC, 0), would be informative as a reported descriptive (it is the standard "noise-bias" correction of the polarimetry literature) but must not replace the test statistic, since it is anti-conservative when σ̂ is over-estimated.

### Gaps
- No biomechanics paper was found that treats noise-induced bias of unsigned joint angles explicitly or recommends a correction; the theory is borrowed from communications and polarimetry.
- The Cook & Stefanski (1994) SIMEX paper itself was not retrieved (search rate limit); the Carroll et al. textbook is cited instead.
- The in-house table uses per-frame isotropic noise on one segment; it does not include the 6 Hz filter, temporal correlation, anisotropic triangulation noise or noise on both segments. The size of the residual bias inside the real pipeline should be read off the existing simulator, not this table.

---

## 5. Temporal filtering: is 6 Hz the right cutoff for fast upper-limb and sign motion, and what does it do to noise and effective sample size?

### Takeaway
The only sign-language-specific spectral study puts continuous signing at 0–12 Hz and reports that filtering below 6 Hz distorts rapid motion; SignSure's filter is in fact a 4.9 Hz filter, because a 2nd-order Butterworth run forward and backward has its −3 dB point at 0.8 of the nominal cutoff. Because both instruments get the same filter the bias largely cancels in the comparison, but the claim then concerns motion below about 5 Hz, and the filter leaves only about 5–12 effectively independent noise samples per second.

### Cited Findings
- Continuous French Sign Language, six signers, optical mocap, power spectral density plus residual analysis: "SL motion can be limited to a 0–12-Hz bandwidth, which is substantially wider than state-of-the-art estimates on isolated signs"; "filtering the movements below 6 Hz caused distortion of the rapid motion"; a signer-identification model degraded with inappropriate bandwidths **[abstract]** — [Bigand et al., EUSIPCO 2021](https://consensus.app/papers/details/e334c5478f4755778373b7934236a9ff/?utm_source=claude_code); [HAL record](https://hal.archives-ouvertes.fr/hal-03351256v1)
- An Austrian Sign Language mocap study (300 Hz capture) used a 2nd-order zero-lag Butterworth at 25 Hz **[search summary]** — [arXiv 2405.05161](https://arxiv.org/pdf/2405.05161)
- A Hamburg corpus paper argues that even fingerspelling needs no more than about 4 Hz and treats about 12 Hz as a boundary **[search summary; conflicts with Bigand on what is needed]** — [LREC paper 16001](https://www.sign-lang.uni-hamburg.de/lrec/pub/16001.pdf)
- General hand motion from 20 subjects: 5, 10 and 15 Hz proposed as heavy, medium and light filtering **[search summary]** — [Skogstad et al., NIME 2013](https://nime.org/proc/skogstad2013)
- The optimum Butterworth cutoff depends on sampling frequency and on the relative noise level, and can be estimated from both — [Yu et al. 1999](https://consensus.app/papers/details/4258bf1dc4f25c94b2a05d767f188436/?utm_source=claude_code); residual-analysis cutoffs were found significantly lower than the optimum, especially at high sampling rates **[search summary, attributed to the same line of work]**; Duarte's reference notebook states that Winter's residual analysis "results in oversmoothing the kinematic data" and gives the dual-pass correction factor C = (2^(1/n) − 1)^(1/4) = 0.802 for two passes — [BMClab residual-analysis notebook](https://nbviewer.jupyter.org/github/BMClab/BMC/blob/master/notebooks/ResidualAnalysis.ipynb)
- The correction must be applied to the pre-warped angular cutoff, not to the cutoff in hertz **[search summary]** — [Multi-pass filter cutoff correction](https://www.CodeProject.com/Articles/1267916/Multi-pass-Filter-Cutoff-Correction)
- RTMPose multi-camera at 25 Hz, filtered at 6 Hz, vs Vicon: displacement r = 0.916–0.994, velocity r = 0.583–0.867, acceleration r = 0.232–0.677; the low rate is "insufficient for high-precision impact analysis" **[abstract]** — [Li et al. 2026](https://consensus.app/papers/details/ef072321768f5c3c9e91cb9f263c8faf/?utm_source=claude_code)
- Unmatched cutoffs between two signal streams create artefacts; matched cutoffs are recommended (inverse-dynamics context) **[abstract]** — [Mai et al. 2019](https://consensus.app/papers/details/9993b958315155a7939a22a0c88bcf5f/?utm_source=claude_code); [Huttunen et al. 2026](https://consensus.app/papers/details/9e98f8c64d4a53198d3522117a698032/?utm_source=claude_code)
- Pose2Sim's documentation example sets a Butterworth cutoff of 10 Hz; a GCV spline with automatic cutoff is offered, with the warning that on short series "noise can be considered as signal" and nothing is filtered **[search summary]** — [Pose2Sim on PyPI](https://pypi.org/project/pose2sim/0.5.2/); [release notes](https://science.ecosyste.ms/projects/1403/releases)

### Inferences
All numbers below are **[in-house]**, computed for the exact filter in `backend/app/validation/multiview.py` (`butter(2, 6/(fs/2))` + `filtfilt`).

- Amplitude response of the zero-lag double pass:

  | frequency | 1 Hz | 2 Hz | 3 Hz | 4 Hz | 5 Hz | 6 Hz | 8 Hz | 10 Hz | 12 Hz |
  |---|---|---|---|---|---|---|---|---|---|
  | 60 fps | 0.999 | 0.989 | 0.947 | 0.845 | 0.684 | 0.500 | 0.221 | 0.091 | 0.038 |
  | 30 fps | 1.000 | 0.993 | 0.962 | 0.876 | 0.715 | 0.500 | 0.155 | 0.030 | 0.003 |

  The −3 dB point is 4.87 Hz at 60 fps (5.04 Hz at 30 fps); amplitude falls below 95% above about 3 Hz and below 90% above about 3.5 Hz. The nominal "6 Hz" is a −6 dB point. If a true 6 Hz −3 dB cutoff is intended, the design cutoff must be raised by the dual-pass correction (about 7.5 Hz).
- Against Bigand's 0–12 Hz band, the present filter removes 15% of a 4 Hz component, half of a 6 Hz component and essentially everything above 10 Hz. Since the FBX and the video receive the identical filter, the attenuation is common-mode and does not by itself create disagreement; the consequence is on the wording of the claim (agreement of motion content below about 5 Hz) and on power (fast components where the suit might differ are not tested). A different response at 30 fps vs 60 fps is small below 6 Hz (table) but is one more reason to filter after resampling to a common grid, as the earlier report already recommends.
- Noise through the filter (white or AR(1) pixel noise, unit variance in):

  | frame rate | AR(1) φ in | SD ratio out/in | lag-1 autocorrelation out | effective independent samples per second (mean-type / squared-type statistics) |
  |---|---|---|---|---|
  | 60 | 0.0 | 0.41 | 0.94 | 10.1 / 12.3 |
  | 60 | 0.5 | 0.65 | 0.95 | 8.1 / 10.9 |
  | 60 | 0.8 | 0.85 | 0.97 | 4.9 / 7.5 |
  | 30 | 0.0 | 0.58 | 0.79 | 10.9 / 12.0 |
  | 30 | 0.5 | 0.81 | 0.86 | 6.5 / 9.3 |
  | 30 | 0.8 | 0.93 | 0.94 | 3.0 / 5.1 |

  Three consequences. (i) The filter is worth a factor 2.4 in noise SD at 60 fps only if the noise is white; with φ = 0.8 persistence it is worth 1.2. The still-frame estimate of φ therefore controls the Monte Carlo spread almost as strongly as σ does, and under-estimating persistence is as harmful as under-estimating σ. (ii) After filtering, a 1.5 s sign carries roughly 8–18 independent noise samples whatever the frame rate, consistent with the earlier "effective n ≈ 2–7" for the curve itself. (iii) 60 fps buys noise averaging (0.41 vs 0.58) only for white noise; for persistent noise the gain from 30 → 60 fps nearly vanishes, so frame rate matters mainly through blur and interpolation, not averaging.
- Raising the cutoff trades bias for variance: white-noise SD after filtering scales about with √(cutoff), so 6 → 10 Hz costs about 1.3× noise SD. With the ~9° true-RMS budget this is not free. The evidence-based way to choose is to compute, before any new take is analysed, (a) the cumulative power spectrum of the **FBX** wrist and knuckle trajectories of earlier takes (the FBX is far less noisy) and (b) Yu-style optimal cutoff from the measured relative noise, then fix one cutoff for both instruments in `equivalence_margins.json`. Winter's residual method alone will pick too low a value.
- Alternatives: a Savitzky–Golay filter has a flatter passband for the same noise bandwidth but poorer stop-band; GCV splines choose their own smoothing but are unreliable on 1–3 s series (Pose2Sim's own warning) and would choose different smoothing for suit and video, breaking the matched-filter requirement; a Kalman/RTS smoother with a constant-acceleration model is equivalent to a low-pass whose bandwidth depends on the assumed noise ratio and offers no accuracy evidence here. None is supported by evidence strong enough to replace a matched, pre-registered Butterworth; the actionable change is the cutoff value and the dual-pass correction, not the filter family.

### Gaps
- Bigand et al. full text (per-marker cutoffs, power percentages) could not be opened (HAL blocked); only the abstract is used. Whether 12 Hz applies to wrists/elbows or only to fingers is not known from the abstract.
- No spectral study of Indian Sign Language or of isolated dictionary-style signs with holds (SignSure's case, which is likely slower than continuous signing; speculation).
- No published comparison of filter families for markerless upper-limb angles against markers.
- OpenCap's keypoint filter settings were not retrieved.

---

## 6. Better error-model designs for the parametric bootstrap, and how to check that the error model is itself calibrated

### Takeaway
The published state of the art (Cotton and Sinz) uses a heavy-tailed, confidence-dependent likelihood and then checks calibration empirically with an expected calibration error; they found a Gaussian likelihood unusable and uncorrected intervals over-confident. SignSure can reach the same standard inside its two-phone constraint by fitting a speed- and confidence-dependent Student-t/mixture model to motion-time evidence that does not involve the suit (epipolar residuals, bone-length variation, labelled frames), and by requiring the Monte Carlo to reproduce those same diagnostics before any suit comparison is unblinded.

### Cited Findings
- Probabilistic multiview reconstruction: keypoint error width is a monotone function of detector score; half-normal likelihood diverged, exponential chosen; posterior over the whole trajectory by variational inference; calibration measured by ECE against high-confidence keypoints: population ECE (50th, 95th percentile) improved from (0.33, 0.43) to (0.07, 0.28) to (5e-4, 0.095) as a clip on the likelihood width was raised from 0 to 1 to 2 px; the authors state the posteriors are not perfectly calibrated and that camera-model discrepancies can push uncertainty into the wrong term and yield over-confident posteriors; intervals widen sharply at occluded times and with fewer cameras — [Cotton & Sinz, arXiv 2502.06486](https://arxiv.org/html/2502.06486v1)
- Follow-up with ground truth (68 participants, two sites, instrumented walkway and markers): ECE generally < 0.1 for step/stride length and for **bias-corrected** gait kinematics; median bias-corrected kinematic error 1.5–3.8°; predicted uncertainty "correlated strongly with observed error" **[abstract]** — [arXiv 2601.22412](https://arxiv.org/abs/2601.22412v2)
- Student-t post-hoc calibration matched the empirical keypoint residual distribution better than Gaussian **[abstract]** — [Klushyn et al. 2026](https://consensus.app/papers/details/3e5c5bf99a595740a705407da30c1282/?utm_source=claude_code)
- A single scalar σ-scaling fitted on held-out data repairs systematically under-estimated regression uncertainty **[search summary]** — [Laves et al., arXiv 2104.12376](https://arxiv.org/pdf/2104.12376.pdf)
- Split/inductive conformal prediction gives keypoint sets with guaranteed marginal coverage from a labelled calibration set **[abstract]** — [Yang & Pavone 2023](https://arxiv.org/abs/2303.12246v1)
- Simulation-based calibration (SBC) is "a general procedure for validating inferences from Bayesian algorithms capable of generating posterior samples"; it identifies inaccurate computation and inconsistencies and gives graphical summaries indicating the nature of the problem **[abstract]** — [Talts et al., arXiv 1804.06788](https://arxiv.org/abs/1804.06788)
- Gross tracking failures account for the roughly 10% of joint errors above 40 mm in multi-camera OpenPose **[abstract]** — [Nakano et al. 2019](https://consensus.app/papers/details/2f4f544108ad558dbf0071fe9e8e1d84/?utm_source=claude_code)
- The measurement-error literature's standard sources of error-model information are validation data, replication data and instrumental data, with explicit checks of the classical (additive, independent) error assumption — [Carroll et al. 2006](https://consensus.app/papers/details/d049f4337b8b549f85b7a63c76eee887/?utm_source=claude_code)

### Inferences
Design of the noise generator (all proposals; none validated on SignSure data yet)
- **Heteroscedastic scale.** σ_view,joint(t) = base × g(image speed, confidence, hand-over-face flag), fitted on motion-time evidence, with the still-frame 95% bound as a floor. Cotton and Sinz's monotone-in-score form is a ready template; their lesson is to keep a floor/clip, otherwise the model becomes over-confident.
- **Heavy tails.** Replace Gaussian innovations by Student-t (ν estimated, expect small) or by a two-component mixture: core jitter plus a gross-error component with its own rate and scale. Published evidence supports Laplace/Student-t over Gaussian (section 2). For the unsigned-angle bias this matters twice: tails raise both the spread and the rectification bias.
- **Temporal structure.** Draw the gross-error component in bursts (a two-state Markov chain) rather than per frame; real failures persist for several frames and survive the low-pass filter (section 5 shows how strongly persistence controls the filtered noise). Estimate burst length from runs of large epipolar residuals.
- **Residual / block bootstrap.** Where labelled frames or epipolar residuals exist, resample standardised residuals in contiguous blocks (block length ≥ the filter's correlation time, about 0.1–0.2 s) instead of drawing from a parametric law; this carries the empirical tail and persistence without choosing a distribution. Block choice is sensitive (earlier report), so use it as a sensitivity analysis beside the parametric model, not instead of it.
- **Systematic component.** A per-joint, slowly varying offset (random walk or pose-dependent term) cannot be estimated from one take without external truth. Represent it explicitly as a budget item with a stated prior (for example Needham-scale 10–30 mm at shoulder, a few mm at wrist) and report the tipping point, as the earlier report recommends, rather than pretending the Monte Carlo covers it.

In-take motion-time evidence that is independent of the suit (**[in-house reasoning]**)
- **Epipolar residual.** Two views give four image measurements for three unknowns, i.e. one redundant observation per joint per frame. Under a correct calibration the signed epipolar distance has variance equal to the sum of the two views' pixel variances perpendicular to the epipolar line. It is therefore an in-motion estimate of that noise component: not a lower bound for it, because it also absorbs calibration, sync and rolling-shutter error (so it over-states pure keypoint noise) and it sees shared blur displacement only if the two views are displaced differently. Its blind spot is error **along** the epipolar line, which is exactly the component that becomes depth error. With the phones at similar height the epipolar lines are near-horizontal, so the residual measures vertical keypoint error and says nothing about horizontal error.
- **Bone-length variation.** Forearm and upper-arm lengths are constant, so the variance of the triangulated length during motion is about twice the along-bone 3D noise variance per endpoint (minus a small soft-tissue term). This sees depth error that the epipolar residual cannot, and is blind to errors perpendicular to the bone and to common shifts of both ends.
- **TTA spread** sees crop sensitivity only. **Hand-labelled frames** see everything in 2D but only at labelled instants and with annotator noise.
- Together these give a usable identification strategy: fit σ(speed, confidence), ν and burst rate so that the simulated distributions of epipolar residual and bone-length deviation, binned by image speed, match the observed ones; use labelled frames to fix the absolute scale and the along-epipolar component (σ-scaling or split-conformal multiplier on TTA spread).

Checks that the error model is calibrated
- **Predictive check, pre-unblinding.** For each Monte Carlo draw, recompute the epipolar-residual and bone-length statistics; require the observed take to fall inside the central 90% of the simulated distribution overall and within each speed tercile. Failure means the noise model is too small (or too large) in motion and the equivalence decision should be refused, not reported. This is the single check that directly targets weakness (b) and uses no suit data.
- **Coverage on labelled frames.** Per joint, the fraction of hand-labelled points inside the model's 50/80/95% pixel ellipses should match the nominal levels (report ECE as Cotton and Sinz do). Labels must be stratified by speed and include hand-over-face frames.
- **Simulation-based calibration of the whole chain.** In `single_take_simulation.py`, draw truth and noise parameters from stated ranges, simulate, run the full analysis, and record the rank of the true RMS within the Monte Carlo draws; ranks must be uniform. Then repeat with a **mis-specified generator** (Student-t bursts, speed-dependent σ, shoulder offset growing with elevation) while the analysis keeps its fitted model: this measures robustness of coverage and of at-margin false equivalence to exactly the weaknesses listed in the brief. SBC only proves self-consistency; the mis-specified runs are what make it informative.
- **Replicate gate.** The one-sample t-bound over five TTA replicates treats correlated, non-independent replicates as a sample; it is a consistency check only (earlier report). If kept, calibrate the TTA spread first (multiplier from labelled frames) so the gate uses a spread with known meaning.

Extra recordings that the "correct inputs" premise allows, within two phones and one suit (speculative, not found in the literature as such)
- **Stop-motion pass**: the performer repeats the sign pausing 1 s at four to six postures along it. This yields still-frame noise at in-sign postures (hand in front of face, arm raised), where occlusion and foreshortening differ from the rest hold, and lets the definition offset be examined as a function of posture without fitting anything on the tested frames.
- **Slow pass**: the same sign at about half speed. Comparing epipolar-residual and bone-length statistics between slow and normal passes isolates the speed-dependent part of the error.
- **Fast shutter** on both phones (≤ 1/500 s) removes most motion blur, which is the main physical reason motion-time error exceeds still-frame error; what remains is posture-dependent error, which the stop-motion pass measures. This makes the still-estimated model closer to valid rather than merely larger.
- A true third "validation" signal that is independent of both instruments is not available with exactly two phones; labelled frames are the only external truth.

### Gaps
- No published example of a parametric bootstrap for keypoint noise with a speed-conditional or mixture model validated against markers; Cotton and Sinz use variational inference with a biomechanical model, and their calibration evidence is for gait.
- No published use of epipolar residuals or bone-length variance as a calibrated motion-time noise estimator for human keypoints; the argument above is first-principles and needs confirmation in the simulator.
- Whether TTA spread, once scaled, tracks error frame by frame for RTMW is unknown; the literature on confidence calibration suggests only moderate correlation.

---

## 7. Resolution, frame rate and shutter: how much do 1080p/4K, 60 fps and a fast shutter reduce hand and wrist keypoint error versus 480p/30 fps?

### Takeaway
No study isolates resolution, frame rate or shutter for hand or wrist keypoint error, so no multiplier can be quoted. The available evidence says blur is the dominant image degradation, that higher model-input resolution raises clean accuracy but not robustness to blur, and that body-level kinematics tolerate degraded images when many cameras and a body model are used, which does not transfer to two-view hand segments.

### Cited Findings
- Two-camera OpenPose gait vs markers: trajectory error about 20 mm with cameras 1.8 m apart, highest resolution and straight walking, about 60 mm with 1.0 m spacing, low resolution and diagonal walking; resolution had a significant effect on step length (p < 0.001) **[abstract; resolution not isolated from the other factors in the best/worst comparison]** — [Zago et al. 2020](https://consensus.app/papers/details/23734066e0a05f4789387be08f511d0b/?utm_source=claude_code)
- Pose2Sim robustness: an 11-pixel Gaussian blur plus gamma compression changed sagittal walking angles by 1.5° (8 cameras, OpenSim IK); going from 8 to 4 cameras 0.90°; 1 cm calibration error 0.19° **[abstract]** — [Pagnon et al. 2021](https://consensus.app/papers/details/339cee43060c5ae6a19f3d4368fb9132/?utm_source=claude_code)
- PoseBench: motion blur is among the most damaging corruptions; raising input resolution from 256×192 to 384×288 improves clean mAP but "does not have a noticeable effect on robustness" **[search summary]** — [arXiv 2406.14367](https://arxiv.org/abs/2406.14367)
- Hands: at least half of hands lost by MediaPipe Hands under diagonal motion blur **[abstract]** — [Pu et al. 2023](https://consensus.app/papers/details/fb7e6a74c5bc51dba3d1fb16257d410a/?utm_source=claude_code); MediaPipe finger-angle error rises significantly with movement speed **[abstract]** — [Sprague et al. 2025](https://consensus.app/papers/details/w:f2fd26c7-ed8a-44e2-8150-5c7f7df569f2/?utm_source=claude_code)
- 25 fps multi-camera RTMPose: positions agree well with Vicon but velocity and acceleration agreement collapses; temporal synchronisation is named as the priority improvement **[abstract]** — [Li et al. 2026](https://consensus.app/papers/details/ef072321768f5c3c9e91cb9f263c8faf/?utm_source=claude_code)
- OpenCap validity varies most "in high-velocity movements" **[abstract]** — [Çabuk et al. 2025](https://consensus.app/papers/details/f59b1304923c517d90baa460ab4de789/?utm_source=claude_code)
- Standard pose training sets contain almost no motion blur **[search summary]** — [Zhao et al., ICCV 2023](https://openaccess.thecvf.com/content/ICCV2023/papers/Zhao_Human_from_Blur_Human_Pose_Tracking_from_Blurry_Images_ICCV_2023_paper.pdf)

### Inferences
- **[in-house arithmetic, assumptions stated]** Blur length = hand speed × exposure. At 1.5 m/s: 1/30 s → 50 mm, 1/60 s → 25 mm, 1/500 s → 3 mm, 1/1000 s → 1.5 mm. With a 1.2 m tall field of view on the long image axis, that is 36 px at 480p/1/30 s, 40 px at 1080p/1/60 s, and about 5 px at 1080p/1/500 s. A wrist-to-knuckle segment is about 80 mm, so auto-exposure indoors (1/30–1/60 s) smears the hand by 30–60% of the segment being measured, while 1/500 s leaves a few percent. Shutter speed, not resolution, is therefore the first-order recording lever for wrist angles; it needs strong light and exposure lock.
- Resolution helps only through the pixels that reach the network. Whole-body RTMW resizes the person box to 384×288, so 4K adds nothing over 1080p for the body model (earlier report). For a 256×256 hand model on a 1.5–2× crop, the hand should span about 130–170 native pixels to fill the input; that needs tight 1080p framing or 4K at normal framing. Beyond that, extra resolution is wasted. So: 480p → 1080p is a large gain for a hand-crop stage (roughly 2.25× linear), 1080p → 4K a further gain only if framing is loose (speculative as to size; PoseBench says resolution does not buy robustness).
- Frame rate: per section 5, 60 fps does not materially average down persistent noise after a 6 Hz filter. Its real value is shorter maximum exposure, halved interpolation error for sync and lag refinement, and a Nyquist margin for the 0–12 Hz signing band (30 fps puts Nyquist at 15 Hz, uncomfortably close).
- Pagnon's 1.5° under heavy blur should not reassure: it is a lower-limb, 8-camera, body-model result where each joint is over-determined. Two views of a 20–45 px hand segment have no such redundancy.

### Gaps
- No controlled study of shutter speed or frame rate vs hand/wrist keypoint error; no study of 480p vs 1080p vs 4K for hand keypoints with geometry held fixed.
- A 2026 CV4Biomechanics workshop paper on AthletePose3D that tests 60/30/15 fps was located ([PDF](https://cvbw2026.github.io/assets/papers/4.pdf)) but could not be parsed; its numbers are not included.
- The cheapest way to close this gap for SignSure is in-house: record one take at 1080p/60 with fast shutter, then re-analyse it after software down-scaling to 480p and after frame-dropping to 30 fps, and compare epipolar-residual, bone-length and TTA statistics. Synthetic blur can be added the same way.

---

## 8. Ranking by expected gain and implementation effort

### Takeaway
Under the "correct inputs" premise the best-supported order is: remove blur at the source, measure motion-time error with suit-independent diagnostics and make the Monte Carlo reproduce them, fix the estimator problems that rectify noise (unsigned angles near 0°, the mis-labelled cutoff), then spend effort on a dedicated hand stage; body-model fitting and learned marker augmentation rank last because their upper-limb evidence is thin and they change the estimand.

### Cited Findings
- Blur dominates robustness loss and input resolution does not compensate — [PoseBench](https://arxiv.org/abs/2406.14367)
- Heavy-tailed, confidence-dependent likelihoods plus an explicit calibration metric are the published standard for joint-angle intervals — [Cotton & Sinz 2025](https://arxiv.org/html/2502.06486v1); [arXiv 2601.22412](https://arxiv.org/abs/2601.22412v2)
- Signing motion extends to about 12 Hz and is distorted by filtering below 6 Hz — [Bigand et al. 2021](https://consensus.app/papers/details/e334c5478f4755778373b7934236a9ff/?utm_source=claude_code)
- IK gave 1° over direct angles for shoulder elevation — [Scott et al. 2025](https://consensus.app/papers/details/6ca4b71d12c7528881a0dd128918050f/?utm_source=claude_code); the marker enhancer has no upper-limb angle validation and its arm model is its weakest part — [Falisse et al.](https://www.biorxiv.org/content/10.1101/2024.07.13.603382.full)
- Sapiens is the only estimator correct on all tested signing occlusions; MMPose WholeBody was correct on a third — [O'Brien et al. 2026](https://arxiv.org/html/2604.24609)

### Inferences
Ranking (gain and effort are judgements from the evidence above, not measured on SignSure data). "Pre-reg" marks changes that alter the estimand or the decision path and must be committed to `equivalence_margins.json` before a new take; on After/Action/GoodMorning they are exploratory.

| # | Change | What it fixes | Expected gain | Effort | Notes |
|---|---|---|---|---|---|
| 1 | Fast shutter (≤ 1/500 s) with exposure lock, both phones 1080p/60, tight framing | Motion blur, the main reason motion noise exceeds still noise; hand pixels | High for wrists and fast elbows; makes the still-based noise model closer to valid | Recording only | Evidence is indirect (no shutter study); verify with item 2 |
| 2 | Suit-independent motion-time diagnostics: epipolar residual and bone-length deviation binned by image speed; predictive check that the Monte Carlo reproduces them, else refuse | Weakness (b): still-estimated noise applied in motion; unverifiable error model | High for validity (protects coverage); no precision gain | 1–2 days | First-principles method; validate in simulator first |
| 3 | Noise generator upgrade: σ(speed, confidence) with floor, Student-t or core-plus-burst mixture, persistence estimated in motion | Weakness (a): Gaussian AR(1) vs heavy-tailed, bursty errors | Medium–high for honesty; bounds will widen | 2–3 days | Fit only to item 2 evidence and labelled frames |
| 4 | Signed (or vector-space) definitions for angles that live near 0°: wrist deviation, trunk twist; "noise-floor" flag below 2σ | Weakness (f): rectification bias that Monte Carlo-mean subtraction cannot remove (about 60% remains at 0°) | Medium–high for wrists and trunk twist | 1–2 days + simulation | Pre-reg; changes the angle definition on both instruments |
| 5 | Filter: state the true −3 dB point (4.9 Hz), choose the cutoff from FBX spectra and Yu-style noise level, apply dual-pass correction, same filter both sides after resampling | Hidden over-smoothing relative to a 0–12 Hz signing band; claim wording | Low–medium on RMS (common-mode), medium on claim validity | Hours | Pre-reg; higher cutoff costs about √(ratio) in noise SD |
| 6 | Stop-motion and slow-pass noise recordings | Posture-dependent noise and offsets; speed dependence | Medium; gives the only in-posture still noise | Recording + ½ day | Not from the literature; label as protocol development |
| 7 | Labelled-frame calibration of TTA spread and of any SimCC-derived per-frame σ (σ-scaling or split conformal), coverage/ECE report | TTA as an uncalibrated lower bound; confidence miscalibration | Medium | ½ day labelling per take + 1 day code | Extends the earlier "hand-label 100–200 frames" item |
| 8 | Dedicated hand model on native-resolution crops for the four MCPs (RTMPose-hand first; WiLoR/HaMeR-class if a GPU is available), body wrist kept | Weakness (d): hand keypoint noise | Medium for wrists if item 1 is done; low at 480p | 1–2 days (CPU option) | Already in the earlier report; evidence for the size of the gain is still indirect |
| 9 | SBC plus mis-specified-generator runs in `single_take_simulation.py` | Shows at-margin false equivalence and coverage survive the listed weaknesses | Validity only | 1–2 days + background runs (≤ 5 processes, `OMP_NUM_THREADS=1`) | Gate for items 3, 4, 5, 8 |
| 10 | Sub-bin SimCC decoding (expectation instead of argmax) and per-axis variance | 0.5 input-px quantisation; sticky still-frame jitter; free per-frame σ | Low–medium | ½–1 day; bump pose cache version | Changes keypoints slightly; treat as a new method version |
| 11 | Take-level bone-length-constrained refit of triangulated points (video only) | Along-bone depth noise; impossible frames | Low–medium for elbows; none for definition offsets | 2–3 days | Must never use FBX lengths |
| 12 | Quadratic/GSIMEX extrapolation in place of linear Monte Carlo-mean subtraction | Residual bias in the 1σ–2σ band | Low | Hours | Does not fix the floor at 0°; item 4 does |
| 13 | Sapiens (or SDPose) as an offline second-opinion detector | Confident wrong hands under occlusion; inter-model disagreement as an error signal | Unknown; possibly high on occluded frames | High (GPU, large models) | Conflicts with the CPU-friendly constraint; exploratory only |
| 14 | Biomechanical-model IK, OpenCap marker enhancer, SMPL-X fitting | Joint-centre semantics | Unproven for upper limb (1° in the one head-to-head) | High | Changes the estimand; enhancer is out of distribution for signing; not recommended as the reference |

Cross-cutting cautions
- Items 2, 3 and 9 make bounds wider before anything makes them narrower. With a pass needing about 9° true RMS at 3 px, expect fewer passes on wrists until items 1, 4 and 8 are in place.
- Nothing here licenses re-interpreting After, Action or GoodMorning as confirmatory; every definitional change (items 4, 5) was motivated after seeing those takes.
- A pass still means agreement with this video reference for this take under a stated, now better-audited error model, not suit accuracy.

### Gaps
- None of the expected gains is measured on SignSure data; the ranking should be re-ordered once item 2's diagnostics exist for a fast-shutter take.
- No evidence was found that would let the size of the wrist improvement from items 1 + 8 be predicted in degrees.
