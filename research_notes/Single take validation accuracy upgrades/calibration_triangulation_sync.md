# Two-phone calibration, triangulation and synchronisation: accuracy and honest uncertainty (as of November 2026)

Scope note. The four earlier reports already cover: Kocur focal degeneracy, CasCalib, OpenCap/Pose2Sim headline numbers, the depth-noise factor √(1+cos²θ)/sin θ, container timestamps (verified 0.000 ms against OpenCV), RecSync/RocSync/slap events, GCC-PHAT, and the "bound the iPhone focal" workaround. These notes do not re-derive them. They add what is new under the premise "the user supplies correct inputs" (measured intrinsics, a calibration recording, good recording conditions). "In-house" marks arithmetic or reasoning done for these notes, not a published result. Evidence strength is flagged where a source was read only as an abstract or search snippet.

## 1. Intrinsics: how accurate and how stable are measured smartphone intrinsics, and what do metadata and established tools give?

### Takeaway
A board calibration of the exact video mode gives sub-pixel reprojection error, but phone intrinsics are much less repeatable than a DSLR's: focal length moves by about 2–40 px between sessions depending on the phone, and by more than 50 px between calibration set-ups when autofocus is free. Calibrate the individual phone (not the model), in the recording mode, with focus locked at the working distance, and treat the session-to-session spread, not the fit residual, as the intrinsic uncertainty.

### Cited Findings
- Fourteen smartphones were calibrated on a checkerboard field at least four times over two months, with focus at infinity. Mean absolute deviation of the principal distance ranged from 1.9 px (Xiaomi Redmi Note 11S, Moto G31) through 4–12 px (most phones) to 34–41 px (Samsung Galaxy S9, Galaxy M51, Realme 7i). A Nikon D5200 DSLR gave 0.31 px. Principal-point MAD was 0.8–4 px for most phones and 17 px (x) / 7 px (y) for a Galaxy S10. — [Jasińska et al. 2023, Sensors (PMC9860635)](https://pmc.ncbi.nlm.nih.gov/articles/PMC9860635/); abstract at [Consensus](https://consensus.app/papers/details/w:2bdfad9d-9ddd-41c4-b71d-1c158dfd7b8f/?utm_source=claude_code)
- Same study: distortion changed very little between calibrations. Radial distortion reached about 50 px at the image edges, tangential stayed under 2 px. Pre-calibration instead of self-calibration cut mean 3D model deviation by 30–34% (0.99 → 0.65 mm and 0.70 → 0.48 mm). The authors suggest software processing or temperature as causes of the drift; OIS/autofocus were not analysed. — [Jasińska et al. 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC9860635/)
- iPhone 14 and two Pixel 7 phones, 24 calibration configurations in Kalibr on 30 fps video: variation between calibration set-ups exceeded 50 px in focal length and 35 px in principal point. The authors conclude calibration should be per individual phone, not per model. Larger grids gave more consistent results; smaller grids force a shorter focus distance, and autofocus then shifts the focal length. They also cite earlier work showing parameter bias can persist when reprojection error is near zero. — [Zambra et al. 2025, ISPRS Archives](https://isprs-archives.copernicus.org/articles/XLVIII-G-2025/1669/2025/isprs-archives-XLVIII-G-2025-1669-2025.pdf)
- Optical image stabilisation changes the K matrix dynamically; correcting for it reduced reprojection error by at least 64% on three mobile devices (abstract only; no absolute px values retrieved). — [DIME-Net, arXiv 2303.11307](https://arxiv.org/abs/2303.11307)
- Anecdotal (blog, not peer-reviewed): ARKit's per-frame intrinsics show principal-point fluctuation attributed to OIS and focal drift attributed to focus breathing; disabling continuous autofocus keeps the focal largely fixed. — [technetexperts](https://www.technetexperts.com/arkit-camera-intrinsics-sharpness-fixed/amp/)
- A 2025 preprint notes that the spec-sheet focal length can differ from the effective focal length depending on focus (search snippet only). — [arXiv 2510.23589](https://arxiv.org/pdf/2510.23589v1)
- OpenCap loads precomputed per-device-model intrinsics (principal point, focal, distortion; OpenCV) measured with a precision 720×540 mm checkerboard, records 720×1280 at 60 Hz with a **fixed focus distance**, and reports intra-/inter-phone intrinsic tests in its S1 Appendix (not retrieved). The paper reports no reprojection-error acceptance threshold. — [Uhlrich et al. 2023](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1011462)
- Pose2Sim's current demo config (main branch, fetched November 2026): intrinsics from a chessboard (default 4×7 inner corners, 60 mm squares) or ChArUco, frames extracted from video every N seconds; comments say to expect about 0.2 px error for a chessboard and "0.5 px error instead of 0.2" for ChArUco. — [Pose2Sim Config.toml](https://raw.githubusercontent.com/perfanalytics/pose2sim/main/Pose2Sim/Demo_SinglePerson/Config.toml)
- Caliscope estimates intrinsics (optical centre, focal length, distortion) and extrinsics from a printed ChArUco board with visual feedback during capture, then bundle-adjusts; it was written as an alternative to AniPose's calibration with "more granular estimation of intrinsics". Its predecessor notes that intrinsics need not be re-estimated once good for a given camera. — [Caliscope / pyxy3d](https://github.com/mprib/pyxy3d)
- FreeMoCap's calibration builds on AniPose (ChArUco, bundle adjustment) and adds an optional ground-plane step with a board on the floor; its documentation warns the floor board may be too far from the cameras to track well. — [FreeMoCap ground-plane calibration](https://freemocap.github.io/documentation/groundplane-calibration.html)
- Independent validations of OpenCap's stored-intrinsics plus board-extrinsics chain with two smartphones against marker-based systems (lower limb only): grand mean 3.85° MAE and 4.34° RMSE over 437 return-to-sport trials, with weaker frontal (CMC 0.47–0.78) and transverse (CMC 0.51–0.6) agreement; and 5.8° (SD 1.8°) RMSE with 11.3° peak error across four gait patterns. Neither study separates the calibration contribution. — [Turner et al. 2024, J Biomech](https://consensus.app/papers/details/9245df4285745451bb5953b029c5e7b1/?utm_source=claude_code); [Horsak et al. 2023, J Biomech](https://consensus.app/papers/details/e9c6da483a905903af8e7053f53a999e/?utm_source=claude_code)
- A calibration can show a low RMSE and still be biased: with an under-parameterised model on rendered images, RMSE was already below 0.1 px while the bias ratio stayed near 0.6; on real lenses the bias came from a board that was non-planar by about 0.1 mm. — [Hagemann et al., IJCV 2022](https://ar5iv.labs.arxiv.org/html/2107.13484)

### Inferences
- In-house: a relative focal error ε in one camera scales depth along that camera's axis by about (1+ε), which rotates a segment lying at 45° to the axis by about ε/2 rad. That gives at most about 0.3° per segment (0.6° per joint angle) at 1% and 1.7° per joint angle at 3%. The current 2.0–2.5× focal is therefore the dominant bias, and a measured focal good to 1–3% reduces it to well under the noise floor. This matches the earlier reports' "10% depth scale → up to 5.5°".
- If the Zambra variation applies to 1080p video with f ≈ 1450 px, 50 px is about 3.5%. That is an upper-end figure for free autofocus; with focus locked and the same set-up, the Jasińska numbers (2–12 px on a multi-megapixel still, i.e. well under 1%) are more representative. Neither paper states this conversion; it is in-house.
- Protocol that follows from the evidence: (1) calibrate each physical phone in the exact mode used for the take (lens, resolution, frame rate, HDR and stabilisation setting, portrait orientation); (2) lock focus at the signer's distance before both the calibration and the take, and use a board large enough to be sharp and frame-filling at that distance; (3) record two calibration clips, before and after the session, and require their focals to agree within about 1% and principal points within about 10 px; use the difference as the intrinsic prior SD in the Monte Carlo; (4) hold out a third of the board frames and report held-out reprojection RMS; (5) compute Hagemann's bias ratio.
- A principal-point error is largely absorbed by the extrinsic rotation when extrinsics are estimated with the same intrinsics, so focal length and distortion matter more than principal point for joint angles (in-house; first-order argument).
- Lens distortion: the signer's hands stay mostly in the central half of the frame, where a cubic radial term is about one eighth of its edge value. That suggests a few pixels at 1080p, comparable to keypoint noise but systematic. Applying `cv2.undistortPoints` to the keypoints with the measured coefficients costs almost nothing (in-house estimate; not measured on these phones).
- Python: `cv2.calibrateCamera` / `cv2.aruco.CharucoBoard` + `cv2.aruco.calibrateCameraCharuco`, `cv2.undistortPoints`; mrcal (Python API) for uncertainty and cross-validation diffs.

### Gaps
- No study was found that measures, on current iPhones, how much the standard/enhanced video stabilisation crop and warp change the effective focal length per frame; Apple's crop factor remains unpublished (already noted in earlier reports).
- OpenCap's S1 Appendix (inter-phone intrinsic differences in px and their kinematic effect) was not retrieved.
- No source quantifies EXIF/35 mm-equivalent accuracy against a board calibration for video modes; the earlier 26 mm → 1442 px conversion remains an in-house estimate with a 0–20% crop uncertainty.
- Whether OIS can be fully disabled for video on the specific phones is unknown; on a tripod its effect may be small but orientation-dependent (speculation).
- Nothing citable was found on the calibration procedures or calibration-dependent accuracy of EasyMocap or Sports2D, and no tool (OpenCap, Pose2Sim, FreeMoCap, Caliscope, AniPose) publishes joint-angle error as a function of calibration quality; the only such figure remains Pose2Sim's 0.19° for a deliberate 1 cm calibration error (earlier reports).

## 2. Extrinsics with known intrinsics: board, wand, or human-keypoint bundle adjustment? Priors and the bas-relief ambiguity

### Takeaway
With intrinsics fixed, two-view relative pose is a well-posed five-parameter problem and the 2× focal drift cannot occur. A board filmed by both phones at the signer's position is the validated route; human-keypoint bundle adjustment with known intrinsics is supported by multi-camera papers but still has no two-camera, joint-angle validation, so it should refine and cross-check a board solution rather than replace it.

### Cited Findings
- OpenCap computes extrinsics from a single checkerboard image seen by all cameras; an A4-printed 210×175 mm board is described as sufficient, with "minimal" kinematic difference from a precision board. Extrinsic error grows with distance from the board, so the capture volume should be near it. — [Uhlrich et al. 2023](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1011462)
- Pose2Sim's config lists extrinsic methods `scene` (≥8 measured 3D points, metres), `chess_static`/`charuco_static` (single image, "not recommended"), and multi-image `charuco` and `keypoints`; the last two are still marked "Coming soon!" on the main branch as fetched in November 2026. — [Pose2Sim Config.toml](https://raw.githubusercontent.com/perfanalytics/pose2sim/main/Pose2Sim/Demo_SinglePerson/Config.toml)
- Pätzold et al. assume **known intrinsics** and a rough initial pose, optimise factor graphs over 2D person keypoints from several smart cameras, and report lower reprojection error than a reference target-based calibration after a few minutes of a person walking through the scene. — [Pätzold et al. 2022](https://consensus.app/papers/details/fd78cf08e3155a8c8bf3510a00f74581/?utm_source=claude_code)
- Liu et al. calibrate camera pairs from the human body (extrinsics, then intrinsics, then joint optimisation) and claim better downstream pose accuracy than pattern-based calibration (abstract only; multi-camera). — [Liu et al. 2022, IET Computer Vision](https://consensus.app/papers/details/f6e2fb232b1c5662943bae6b1d392eca/?utm_source=claude_code)
- Lee et al. obtain extrinsics up to scale from a freely moving person using oriented 3D joints lifted from 2D poses; cameras must be synchronised. — [Lee et al. 2022, IEEE RA-L](https://consensus.app/papers/details/f3e995897e6d5a68be6713b9b23c47ad/?utm_source=claude_code)
- A 2026 preprint estimates extrinsics from human keypoints with a P3P initialisation followed by gradient descent on reprojection error (search snippet only). — [arXiv 2602.13901](https://arxiv.org/pdf/2602.13901v1)
- Two-view focal estimation is singular when the optical axes intersect; with intrinsics known this degeneracy does not arise. — [Kocur et al., CVPR 2024](https://arxiv.org/html/2311.16304)
- The Pose2Sim maintainer warns that calibration reprojection error "can be made artificially large or small" and should not be over-trusted; the error after triangulation is the meaningful measure. — [Pose2Sim issue #33](https://github.com/perfanalytics/pose2sim/issues/33)

### Inferences
- Recommended extrinsic procedure (in-house synthesis): immediately before the take, with phones untouched afterwards, move a rigid ChArUco or chessboard for 5–10 s through the volume the hands will occupy, visible to both phones. Each frame gives metric 3D–2D correspondences, so the board acts as a wand. Solve with `cv2.stereoCalibrate(..., flags=cv2.CALIB_FIX_INTRINSIC)` or per-camera `cv2.solvePnP` followed by a small bundle adjustment over the relative pose only (6 parameters; scale comes from the square size). A moving board needs frame-level sync of the two phones; either use near-static board poses or estimate the board-clip lag with the existing `refine_lag`.
- Keep the body-keypoint bundle adjustment, but with intrinsics fixed and a Gaussian prior on the 6 pose parameters taken from the board solution's bootstrap covariance. Report the rotation difference between board-only and keypoint-refined solutions; a difference of more than about 1–2° is a gate (the earlier reports computed that a 2° convergence error moves an in-plane angle by up to 2.3°).
- Bone-length constancy is better used as a held-out diagnostic than as a calibration residual once a board exists, because it couples the cameras to keypoint definitions (the observed 56.1° → 64.8° shift). If it must stay in the cost, weight each bone by the inverse of its expected length SD from triangulated keypoint noise (σ_L ≈ √2·σ_3D along the bone), not by a hand-set constant, and scale the whole term to the effective number of independent frames.
- The bas-relief ambiguity is a property of weak perspective with unknown or poorly known focal and small depth relief. Known intrinsics, a 60–90° baseline and a board spanning 0.3–0.5 m of depth remove it; no special treatment is needed beyond not freeing the focal (in-house reasoning from Kocur's degeneracy analysis).

### Gaps
- No peer-reviewed study validates joint angles from exactly two phones calibrated by human keypoints with known intrinsics against a board or optical system. The human-keypoint papers report reprojection or pose error with 4+ cameras.
- No quantitative guidance was found on how to weight anthropometric or bone-length priors against reprojection residuals.
- No published accuracy for a ChArUco shown on a screen versus a printed, mounted board (also a gap in earlier notes).
- No study comparing wand-based with board-based extrinsic calibration for low-cost or smartphone cameras was found; a targeted paper search returned only OpenCap validation studies.

## 3. Camera baseline angle and two versus more cameras

### Takeaway
New 2026 evidence agrees with theory: two cameras separated by roughly 60–90° give the best agreement, about 30° is clearly worse, and very wide separations do not help. One MediaPipe-based study disagrees and prefers about 45°, most likely because of view-inconsistent keypoints rather than geometry.

### Cited Findings
- All 28 two-camera combinations of an eight-camera set-up, processed with a Pose2Sim pipeline and compared with eight-camera Theia3D (23 athletes, lower-limb tasks): pairs with horizontal separation 68.6 ± 17.7° and 81.0 ± 22.4° agreed best (sagittal hip/knee RMSE < 8°); same-quadrant pairs at 28.2 ± 3.8° were worse (frontal/transverse RMSE > 10°, CMC < 0.60); diagonal pairs at 160.6 ± 13.4° did not consistently improve agreement. — [Zhao et al. 2026, Frontiers in Sports and Active Living](https://consensus.app/papers/details/33bddc7f40ee5b92b2230269cc3da1dc/?utm_source=claude_code)
- Six stereo pairs with MediaPipe against a gold standard: the best pair had about 45° separation (static MAE 9.28°, dynamic MAE 12.92°); pairs with more than 90° separation performed poorly (ICC < 0.40). — [Samani et al. 2026, BMC Research Notes](https://consensus.app/papers/details/13d3f0bab75959b7ad8ea531f5d80099/?utm_source=claude_code)
- OpenCap's main validation used two phones at ±45° (90° apart): 4.5° mean kinematic error (range 1.7–10.3°); adding cameras improved kinematics by less than 0.3°; marker error 32 mm with two cameras versus 29 mm with five; upper-extremity marker error 39 mm. Arm joint angles were not validated. — [Uhlrich et al. 2023](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1011462)
- Monocular upper-limb study: best single-camera azimuth differs by joint (elbow best at 90° and 135°, shoulder at 135°, 180°, 315°; wrist least accurate everywhere). — [Kim et al. 2025, IEEE Access](https://consensus.app/papers/details/fcc7f9ebfa815bc788c0b277ec185521/?utm_source=claude_code)

### Inferences
- The Zhao and Samani results conflict above 90°. Samani used MediaPipe, whose keypoints are less consistent across viewpoints, and Zhao's reference was itself markerless. Neither measured upper-limb angles during signing. The safe reading is 60–90°, not "as wide as possible".
- For signing, the hands work in front of the torso and a pure 90° side view loses the far arm. A front phone plus a second phone at 60–75° on the dominant-hand side keeps both wrists visible while holding the depth-noise factor at 1.1–1.25× (factor from the earlier reports).
- The 2-versus-3 camera gain (< 0.3° in OpenCap) was measured on lower-limb tasks with little self-occlusion; it is likely larger for crossing hands, but a third phone is outside the stated constraints.

### Gaps
- No two-camera study reports upper-limb joint-angle error as a function of baseline angle against optical motion capture.

## 4. Triangulation method and analytic covariance versus Monte Carlo

### Takeaway
At a 60–90° convergence angle, the choice between DLT, midpoint and optimal two-view triangulation matters little; correct per-view noise weighting matters more with a 480p + 1080p pair. First-order covariance of a triangulated point is cheap and adequate for pixel noise at this geometry, but camera-parameter error is common to every frame and must be propagated as one draw per Monte Carlo replicate, not as independent per-frame noise.

### Cited Findings
- Lee and Civera challenge reprojection-error minimisation as the two-view gold standard: their midpoint variants match or beat optimal methods in combined 2D/3D/parallax accuracy, and the differences are concentrated at small parallax (the classic midpoint over-estimates parallax angles below about 4°). — [Lee & Civera, BMVC 2019](https://arxiv.org/pdf/1907.11917); [poster](https://seonghun-lee.github.io/pdf/bmvc2019_poster.pdf)
- Triangulation error covariance can be obtained by propagating camera position, attitude and pixel errors through a first-order Taylor expansion of the closed-form least-squares solver; compared across DLT, Hartley–Zisserman optimal and midpoint methods (abstract only). — [Gorgen et al., University of Minnesota](https://experts.umn.edu/en/publications/precise-output-error-characterization-for-triangulation-of-visual/)
- A Monte Carlo covariance and confidence-ellipsoid analysis over many baselines and noise levels exists for angular-error versus linear triangulation (abstract only). — [Hess-Flores et al.](https://escholarship.org/uc/item/6nk233jn)
- A 2023 IEEE TIM paper reports a factorial-design uncertainty method for stereo triangulation with precision equivalent to Monte Carlo at lower cost (abstract only). — [IEEE TIM 2023](https://unpaywall.org/10.1109%2FTIM.2023.3328705)
- NASA's Ames Stereo Pipeline propagates camera covariances and pixel errors through triangulation and distinguishes bundle-adjusted from independent cameras. — [ASP error propagation](https://stereopipeline.readthedocs.io/en/stable/error_propagation.html)
- Detector confidence is a poor proxy for keypoint error, and without a noise floor a biomechanical fitting error model became overconfident (already cited in earlier reports). — [arXiv 2502.06486](https://arxiv.org/html/2502.06486v1)

### Inferences
- Formulas to implement (standard results, stated here in-house). For a point X seen in views i with projection π_i, Jacobian J_i = ∂π_i/∂X (2×3) and pixel covariance Σ_i: after one or two Gauss–Newton steps from the DLT start, Σ_X = (Σ_i J_iᵀ Σ_i⁻¹ J_i)⁻¹. With camera parameters θ of covariance Σ_θ, the extra term is A Σ_θ Aᵀ with A = −Σ_X Σ_i J_iᵀ Σ_i⁻¹ ∂π_i/∂θ (implicit-function theorem). A joint angle α = g(X_a, X_b, X_c) then has variance ∇gᵀ Σ ∇g. All of this is batched 3×3 algebra in numpy.
- Two views give four measurements for three unknowns, so there is exactly one redundant equation: the epipolar residual. RANSAC or robust M-estimation cannot say which view is wrong. Use the standardised epipolar residual (χ² with 1 degree of freedom under the noise model) as a per-frame flag and as a take-level gate.
- The present DLT minimises an algebraic error whose implicit weights depend on depth and focal length, so a 480p pixel and a 1080p pixel are not weighted by their real precision. A Mahalanobis Gauss–Newton refinement fixes this; the gain is modest if both phones record 1080p.
- Analytic covariance is useful for diagnostics and per-frame weights. The Monte Carlo should remain the inferential engine, because the RMS statistic, the filter, the offset rule and the lag are non-linear, and because the project's own simulation found a linearised calibration covariance understated yaw error about 5× in the self-calibrated regime (code comment in `conditional_equivalence.py`). With board-pinned cameras the linearisation should be far better, and this is checkable by comparing the analytic angle SD with the Monte Carlo SD on still frames.

### Gaps
- No source directly compares first-order and Monte Carlo propagation for joint angles from two-view human keypoints. The quantitative results of the three triangulation-covariance papers were not retrieved (abstracts only).
- No evidence was found that L∞ or other optimal two-view methods improve joint angles at wide baselines. The Lee & Civera abstract gives no numeric parallax thresholds or error magnitudes and does not compare DLT, L1 or L∞; only its small-parallax claim was confirmed.

## 5. Calibration uncertainty: bundle-adjustment covariance, bootstrap, gauge, and whether recycling 50 refits is valid

### Takeaway
The residual-based covariance σ²(JᵀJ)⁻¹ is optimistic whenever systematic error is present; resampling (bootstrap over calibration images, or a one-step approximate bootstrap) tracks the true error better. Recycling 50 refits over 1000 draws is statistically defensible only when the calibration data are independent of the take's keypoints, and it leaves the tail quantile of the calibration-driven component with about 4–5 times more Monte Carlo error than 1000 refits would.

### Cited Findings
- mrcal propagates observation noise to parameters as Var(b) = σ²(JᵀJ)⁻¹ (with a regularisation-aware form), then to projection, and validates this against sampled re-calibrations. It states that the result is valid only if model errors are small (motion blur, unsynchronised cameras, detector error, too-lean lens models), that lean models under-report uncertainty, and that cross-validation diffs between independent calibrations are the way to detect model error. — [mrcal uncertainty documentation](https://sources.debian.org/src/mrcal/2.5.2-4/doc/uncertainty.org)
- Hagemann et al.: the standard estimator Σ = ŝ²(JᵀJ)⁻¹ underestimates uncertainty on real cameras and in an under-fit simulation; an image bootstrap (BS) and an approximate bootstrap (aBS, one Gauss–Newton step per resample re-using J and the residuals) stayed close to the true error; with about 15 or fewer images the bootstrap tends to over-estimate, which the authors consider the safer direction. No multiplicative factor is given. — [Hagemann et al., IJCV 2022](https://ar5iv.labs.arxiv.org/html/2107.13484)
- Same paper: bias ratio BR = ε̂²_bias(1 − N_P/N)/MSE_calib, with detector noise σ̂_d estimated from per-tile virtual four-corner targets (σ̂² = 4·MSE per virtual target) and ε̂²_bias = max(ŝ² − σ̂_d², 0); expected mapping error EME = trace(Σ^½ H Σ^½), H = JresᵀJres/(2N). No numeric BR threshold is given. — [Hagemann et al., IJCV 2022](https://ar5iv.labs.arxiv.org/html/2107.13484)
- Gauge freedom means solutions are determined only up to a choice of coordinate system, and parameter covariances "may look very different under different gauge choices"; one formulation uses the pseudoinverse of the Hessian and leaves the problem gauge-free (search snippets). — [Wilson & Snavely](https://fw.cs.wwu.edu/~wehrwes/files/sfmflex.pdf); survey: [Triggs et al., Bundle Adjustment — A Modern Synthesis](https://hal.archives-ouvertes.fr/inria-00548290v1)
- Andrews and Buchinsky give a three-step method for choosing the number of bootstrap repetitions so that interval lengths deviate from the ideal (B = ∞) bootstrap by at most a set percentage with high probability. — [Andrews & Buchinsky, Econometrica 2000](https://www.econometricsociety.org/publications/econometrica/browse/2000/01/01/three‐step-method-choosing-number-bootstrap-repetitions)
- Cross-reference from earlier reports: refits that all start from the same prior centre capture calibration variance but not the bias the prior introduces. — [Method validity report](../../reports/Single%20take%20equivalence%20method%20validity.md)

### Inferences
- Gauge: joint angles are invariant to rotation, translation and scale, so the gauge choice (camera 1 as origin, unit baseline or board scale) cannot change the angle uncertainty. Propagate to the angles and never interpret raw camera-parameter variances.
- Recycling (in-house analysis of `conditional_equivalence.py`). (a) Monte Carlo error: the asymptotic SE of a sample 95th percentile is √(p(1−p)/n)/f(q); for a normal component this is 0.30σ at n = 50 and 0.067σ at n = 1000. The calibration-driven part of each RMS bound therefore rests on 50 effective draws. (b) Dependence: draws 0–49 fit the cameras on the same noisy keypoints they triangulate, as the real analysis does; draws 50–999 pair a pooled camera with independent noise (`pool[index % len(pool)]`). With self-calibration these are two different distributions, and the second ignores the correlation between calibration error and frame noise. With a board calibration from a separate clip the two are independent in reality, so pooled cameras are the correct model. (c) Warm-started refits stay in one basin and one inlier set, so basin-selection uncertainty is not represented.
- Remedies, cheapest first: compare the RMS distributions of draws 0–49 and 50–999 as a built-in check; switch to board-frame bootstrap (resample board frames with replacement, re-solve the 6-parameter pose, 200–1000 times; each solve is milliseconds); or use Hagemann's one-step aBS for the keypoint refinement so every draw gets its own cameras.
- Add the intrinsic uncertainty explicitly: draw each phone's focal from N(f̂, s_f²) with s_f from the repeat-calibration difference (Question 1), then re-solve extrinsics for that draw. This captures session-to-session drift that a within-clip bootstrap cannot see.
- A Bayesian treatment (priors on pose from the board, posterior by Laplace or MCMC) would be equivalent in practice to the bootstrap-plus-prior scheme above for six well-determined parameters.
- Python: `scipy.optimize.least_squares` returns `jac` for (JᵀJ)⁻¹; mrcal for projection uncertainty and cross-validation; GTSAM `Marginals` or COLMAP covariance tools if a factor-graph formulation is preferred (availability known, not evaluated here).

### Gaps
- No published evaluation of bootstrap versus linearised covariance for two-camera human-motion calibration, and no Bayesian camera-calibration study relevant to this set-up was found.
- The exact repetition counts recommended by Andrews and Buchinsky were not retrieved.
- The size of the under-estimation by the standard estimator is not quantified in the sources; only its direction is.

## 6. Rolling shutter, lens distortion and frame timing on phone video

### Takeaway
On current flagship phones the full-frame readout is about 3–8 ms, so rolling shutter costs a few millimetres on fast hands and a few milliseconds of position-dependent lag; on older or budget phones it can be several times larger. It is a second-order effect next to calibration and sync, but it is systematic, so it should be measured once and either modelled or bounded.

### Cited Findings
- CineD lab measurements for the iPhone 17 Pro at 25 fps: main (24 mm) lens 3 ms in 4K H.265 and ProRes RAW; ultra-wide 5.6–7.4 ms; 4× tele 5.6–7.5 ms. No 1080p60 value is listed. — [CineD camera database](https://www.cined.com/camera-database/?camera=iPhone-17-Pro)
- The iPhone 15 Pro's best result was 4.7 ms in 4K ProRes at 25 fps (search snippet). — [CineD camera database](https://www.cined.com/camera-database/?camera=iPhone-15-Pro)
- A 2026 preprint measures sub-frame time differences with a two-LED calibrator and finds a row-to-row time shift of 6.58 µs on a smartphone (phone and mode not identified in the snippet). — [arXiv 2605.29118](https://arxiv.org/pdf/2605.29118)
- Rolling-shutter readout spans roughly 5–25 ms across devices (already cited in earlier reports). — [Linköping rolling-shutter tutorial](https://www.cvl.isy.liu.se/education/tutorials/rolling-shutter-tutorial/pdf/Intro30m.pdf)
- Motion blur and unsynchronised observation are named as model errors that invalidate calibration uncertainty estimates. — [mrcal uncertainty documentation](https://sources.debian.org/src/mrcal/2.5.2-4/doc/uncertainty.org)
- Radial distortion on phone main cameras reached about 50 px at the edges of full-resolution stills and was stable between calibrations. — [Jasińska et al. 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC9860635/)
- Container presentation timestamps equal OpenCV's `CAP_PROP_POS_MSEC` to 0.000 ms in all four project videos; the 480p files have truly variable intervals of 10.9–52.1 ms (earlier in-house check). — [Software-only report](../../reports/Software%20only%20equivalence%20improvements.md)

### Inferences
- In-house: 6.58 µs × 1080 rows ≈ 7 ms per frame if that phone read 1080 rows. With a readout T_r, a keypoint at sensor-row fraction ρ is sampled at t_frame + ρ·T_r. A hand half a frame away from the trunk along the readout direction is therefore 1.5–4 ms out of step with it (T_r = 3–8 ms), which is 3–8 mm at 2 m/s, or about 3–8 px at roughly 1 mm/px. On a phone with a 20–30 ms readout the same case gives 20–30 mm.
- The same term biases a single global view lag by up to ±T_r/2 depending on where the moving keypoints sit. A one-parameter-per-camera correction is straightforward: use t_k = t_frame + ρ_k·T_r when interpolating each keypoint to the common clock. T_r can be measured once per phone and mode with a flashing LED or taken as a bounded nuisance parameter drawn in the Monte Carlo.
- Exposure time matters as much as readout: at 1/60 s the hand smears 33 mm at 2 m/s. A fast shutter (≤ 1/500 s) is the corresponding "correct input" (already in the recording advice).
- Frame timing needs no new method. Keep the per-frame timestamps, add the container-timestamp guard proposed earlier, and prefer 60 fps constant-rate modes on both phones. `ffprobe -show_entries frame=pts_time` or PyAV give the same values as the existing OpenCV path.

### Gaps
- No readout-time measurement for the specific phones and 1080p60/480p30 modes used here; the 480p phone's model is unknown.
- No published quantification of rolling-shutter-induced joint-angle error in markerless upper-limb capture was found.
- Whether phone video pipelines already apply geometric distortion correction in video mode is undocumented; measure it with the board.

## 7. Synchronisation accuracy, its uncertainty, and suit-to-video alignment

### Takeaway
Published residuals are about 1–2 ms for optical or same-model audio sync and well under a millisecond for app-level clock sync; motion-based sync from keypoints should reach a few milliseconds but must report its own standard error. Clock drift over a 5–10 s take is negligible; a mis-stated frame rate is not. The constant suit-to-video delay becomes identifiable only through an external event outside the sign window.

### Cited Findings
- An LED clock decoded in every camera gives 1.34 ms RMSE against hardware sync across 25+ heterogeneous cameras; audio methods depend on distance to the source and on device audio paths. — [RocSync, arXiv 2511.14948](https://arxiv.org/html/2511.14948v1)
- Audio-based sync of a same-model 360° camera pair left about 1.9 ms residual against an optical rolling-QR-clock ground truth (search snippet; not smartphones). — [arXiv 2609.22809](https://arxiv.org/pdf/2609.22809)
- Android app-level software sync reaches sub-millisecond accuracy on matched phones. — [Akhmetyanov et al., arXiv 2107.00987](https://arxiv.org/abs/2107.00987v1); [DFKI RecSync fork](https://github.com/DFKI-SignLanguage/RecSync-android)
- OpenCap synchronises phones by cross-correlating keypoint velocities and reports no sync accuracy. — [Uhlrich et al. 2023](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1011462)
- Pose2Sim's sync defaults: keypoint-speed correlation with a 4th-order 6 Hz low-pass, likelihood threshold 0.4, a 2 s window around the time of maximum speed, and advice to use all keypoints only for captures of 5–10 s or more without sharp movements. — [Pose2Sim Config.toml](https://raw.githubusercontent.com/perfanalytics/pose2sim/main/Pose2Sim/Demo_SinglePerson/Config.toml)
- Time-delay estimation theory: the Cramér–Rao bound on delay variance is σ_τ² = 1/(2T·C_snr·I_ω²) with C_snr = η²/(1+2η) for in-band SNR η and I_ω² a bandwidth integral, so the SD falls with √T, with bandwidth and with SNR. — [arXiv 2512.05355](https://arxiv.org/pdf/2512.05355)
- The Cramér–Rao bound is realistic only at high SNR or long observation; at moderate SNR the correlator has ambiguous side peaks and looser bounds (Ziv–Zakai, Barankin) apply (search snippets of secondary listings). — [GlobalSpec reference](https://www.globalspec.com/reference/79840/203279/5-4-fundamental-limits-for-time-based-ranging)
- Learned IMU-to-video alignment (MoBind) keeps error below 50 ms on EgoHumans and is evaluated at a 200 ms tolerance, far coarser than needed here. — [MoBind, arXiv 2602.19004](https://arxiv.org/pdf/2602.19004)
- Unconnected IMU clocks desynchronise linearly and reproducibly per pair; after a linear software correction the predicted clock error was −10.1 to 0.3 ms after 2 h. — [Galna et al. 2025, Journal of Biomechanics](https://consensus.app/papers/details/fb9f7a2f94d352aa9fda92266adbb3b1/?utm_source=claude_code)
- Two clocks differing by 20 ppm drift 72 ms per hour (vendor blog; arithmetic is trivially checkable). — [Digital Divide Data blog](https://www.digitaldividedata.com/blog/sensor-synchronization-for-egocentric-robotics-data)
- Camera–IMU angular-velocity matching by cross-correlation is an active method for motion-based sync (KITTI; "negligible" difference, no ms figure in the abstract). — [Kara et al. 2025](https://consensus.app/papers/details/eb08cbdd9cec533f80a8b590b48d7b05/?utm_source=claude_code)

### Inferences
- Drift (in-house): 20 ppm over a 10 s take is 0.2 ms, so a clock-rate term is unnecessary. A nominal-rate error is different: treating 59.94 or 59.97 fps data as 60 fps accumulates 10 ms or 5 ms over 10 s. Always use recorded timestamps for video, and verify the FBX sample period against the take duration.
- Lag standard error, three complementary estimates: (1) local curvature of the reprojection cost, SE ≈ σ_r·√(2/(n_eff·C″)) with n_eff the effective number of independent moving frames; (2) parametric bootstrap, adding AR(1) keypoint noise and re-running coarse and fine sync so that a wrong-peak slip counts; (3) split-half or block estimates (first versus second half of the sign) whose difference bounds both SE and drift. Report the largest.
- Propagation: re-estimate the view lag inside each calibration-refit draw, or draw it from N(l̂, SE²), and likewise draw the FBX lag. Because lag error only matters during motion, also report the deterministic RMS(lag) curve over ±1 frame (already proposed earlier).
- Sound travels about 2.9 ms per metre, so equalising phone-to-source distances to within 0.3 m keeps the acoustic term under 1 ms; the limiting error is each file's internal audio-to-video offset, which earlier notes found to be tens of milliseconds and device-dependent. Audio remains a cycle-slip check only.
- Sub-frame sync from geometry is what `refine_lag` already does; with board-pinned cameras its cost becomes sharper because calibration error no longer competes with timing error. A sync flash or LED visible in both views provides an independent check at essentially no cost.
- Constant suit-to-video delay: inside the sign window it is absorbed by the lag fit, as stated in the project. A sharp slap or tap before and after the sign, outside the tested window, gives an independent delay estimate in both streams; the within-sign lag can then be compared with it. Precision will be limited by video frame spacing and by any latency in the suit's fusion filter.

### Gaps
- No published residual sync error was found for Rokoko Smartsuit data against video, nor any figure for the suit filter's group delay.
- No study reports a validated confidence interval for a keypoint-based cross-correlation lag in markerless capture.
- Audio-only sync accuracy for two different phone models was not found; the 1.9 ms figure is for a same-model 360° camera pair.

## 8. Quality gates: what established systems accept or reject before analysis

### Takeaway
Established tools publish few hard thresholds: about 0.2–0.5 px for intrinsic calibration, and 15–20 px reprojection gates at triangulation that are meant to remove gross detector errors, not to certify geometry. No tool publishes a bone-length or epipolar acceptance limit, so SignSure's gates must be set by its own simulation and pre-registered.

### Cited Findings
- Pose2Sim defaults: triangulation rejects results above 15 px reprojection error; person association uses 20 px; likelihood threshold 0.3; minimum two cameras; Butterworth 6 Hz, order 4; expected intrinsic error about 0.2 px (chessboard) or 0.5 px (ChArUco). The config sets no extrinsic acceptance threshold. — [Pose2Sim Config.toml](https://raw.githubusercontent.com/perfanalytics/pose2sim/main/Pose2Sim/Demo_SinglePerson/Config.toml)
- Pose2Sim documentation targets intrinsic error ≤ 0.5 px and extrinsic error < 1 cm (cited in earlier reports). — [Pose2Sim documentation](https://perfanalytics.github.io/pose2sim/)
- AniPose runs iterative bundle adjustment, at each pass keeping only points whose reprojection error is below a threshold it sets; no fixed pixel value is documented. — [aniposelib tutorial](https://anipose.readthedocs.io/en/latest/aniposelib-tutorial.html)
- Caliscope filters outliers by a per-camera reprojection-error percentile rather than a fixed pixel limit. — [Caliscope extrinsic calibration](https://mprib.github.io/caliscope/extrinsic_calibration)
- FreeMoCap's reprojection filtering is optional, off by default, and percentile-based. — [FreeMoCap documentation](https://freemocap.github.io/documentation/reprojection-filtering.html)
- OpenCap's paper reports no reprojection-error threshold or calibration check. — [Uhlrich et al. 2023](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1011462)
- Reprojection error alone is a weak certificate: it can be made artificially small ([Pose2Sim issue #33](https://github.com/perfanalytics/pose2sim/issues/33)), biases persist at near-zero reprojection error ([Zambra et al. 2025](https://isprs-archives.copernicus.org/articles/XLVIII-G-2025/1669/2025/isprs-archives-XLVIII-G-2025-1669-2025.pdf)), and an RMSE below 0.1 px can coexist with a bias ratio of 0.6 ([Hagemann et al.](https://ar5iv.labs.arxiv.org/html/2107.13484)). Independent cross-validation between calibrations is the recommended detector of model error ([mrcal](https://sources.debian.org/src/mrcal/2.5.2-4/doc/uncertainty.org)).

### Inferences
- Proposed pre-test gates (in-house; thresholds are starting values to be fixed by simulation and committed before any take):
  1. Intrinsics: held-out board reprojection RMS ≤ 0.5 px; repeat-calibration focal agreement ≤ 1%; bias ratio reported.
  2. Extrinsics: board reprojection RMS ≤ 1 px at 1080p (scale for 480p); board-only versus keypoint-refined rotation difference ≤ 1.5°; baseline angle within 55–95°.
  3. Camera stability: track static background features in each view across the whole recording; refuse if they move more than about 1 px or change scale by more than 0.1% (catches bumps, zoom, autofocus breathing and stabilisation warps, the suspected cause of the 15–32 px hold disagreement).
  4. Geometry on the take: keypoint reprojection RMS in the still hold ≤ 2× the still-frame noise σ; standardised epipolar residuals consistent with χ²₁ (for example, mean below 2); fraction of frames over the 15 px gate reported and capped.
  5. Body consistency (held out from calibration): upper-arm and forearm length CV during the sign within the range the simulator produces at the measured noise; the observed 5–9% with 4.6–7.6 px reprojection RMS should fail.
  6. Sync: lag SE ≤ 5 ms; second correlation peak below 90% of the first; audio or flash lag within one frame of the pose lag.
  7. Refusal is recorded with its reason and no hypothesis test is run.
- The 15 px triangulation gate copied from Pose2Sim is a gross-error filter. At 1080p it tolerates errors several times the keypoint noise, so it cannot serve as the geometry gate.

### Gaps
- No published acceptance threshold exists for bone-length variation, epipolar error, or still-hold view disagreement in markerless biomechanics tools.
- Theia3D and other commercial systems' internal acceptance criteria were not found.

## 9. Ranking of techniques by expected gain and implementation effort

### Takeaway
Measured intrinsics plus a board-in-scene extrinsic calibration remove the dominant bias for about a day of work; uncertainty propagation for sync and calibration and the refusal gates come next and will widen, not narrow, the bounds; triangulation refinements, undistortion and rolling-shutter modelling are small, cheap corrections.

### Cited Findings
- Pre-calibration instead of self-calibration reduced reconstruction error by 30–34% on phones. — [Jasińska et al. 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC9860635/)
- Board extrinsics with stored intrinsics support 4.5° mean kinematic error with two phones. — [Uhlrich et al. 2023](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1011462)
- Residual-based calibration covariance is optimistic; bootstrap variants are close to truth. — [Hagemann et al.](https://ar5iv.labs.arxiv.org/html/2107.13484)
- Optical sync checks reach 1.34 ms. — [RocSync](https://arxiv.org/html/2511.14948v1)
- Two-camera agreement is best at about 60–90° separation. — [Zhao et al. 2026](https://consensus.app/papers/details/33bddc7f40ee5b92b2230269cc3da1dc/?utm_source=claude_code)

### Inferences
Ranking (in-house synthesis; gains are estimates to be confirmed in `single_take_simulation.py`):

| Rank | Technique | Addresses | Expected gain | Effort |
|---|---|---|---|---|
| 1 | Per-phone board intrinsics in the exact video mode, focus locked, two repeat clips; undistort keypoints; fix K in all fits | Problem (a) | Focal error from 2–2.5× to about 1–3%; angle bias from up to about 10° to under 1–2° | 30 min recording; ½–1 day code (`cv2.calibrateCamera`, held-out check, bias ratio) |
| 2 | Per-take moving-board extrinsics at the signer's position, intrinsics fixed; keypoint BA only as a prior-constrained refinement and cross-check; bone lengths held out | (a), baseline instability | Convergence-angle error to about 1° or less (≤ 2.3° angle effect per 2°, earlier figure); result no longer depends on keypoint definitions | 10 s recording per take; 1 day code (`cv2.stereoCalibrate` with `CALIB_FIX_INTRINSIC`) |
| 3 | Pre-registered refusal gates (list in Question 8), including static-background stability | (a), (c) | No accuracy gain; prevents testing on broken geometry | 1 day plus simulation to set thresholds |
| 4 | Lag standard errors (curvature, parametric bootstrap, split-half) and lag draws inside the Monte Carlo; nominal-rate check for FBX | (b), (e) | Honest bounds; about 1–2° RMS is at stake per 10 ms on fast elbows (earlier figure) | 1 day |
| 5 | Calibration uncertainty from board-frame bootstrap plus intrinsic draws, a fresh camera for every Monte Carlo draw (no recycling); compare with one-step aBS | Recycling, optimistic covariance | Tail Monte Carlo error on the calibration component falls from about 0.30σ to 0.07σ; removes the mixed-distribution issue | ½–1 day |
| 6 | Recording protocol: both phones 1080p60 constant rate, shutter ≤ 1/500 s, stabilisation off, focus/exposure locked, second phone at 60–75° on the dominant side, sync flash or slap before and after | (c), (d) | Removes the mixed-rate interpolation error and most blur; depth-noise factor about 1.1–1.25 | Recording discipline only |
| 7 | Mahalanobis Gauss–Newton triangulation with per-view σ, analytic point covariance, χ²₁ epipolar flag | (d), gross errors | Small if both views are 1080p; moderate for 480p + 1080p | ½ day |
| 8 | Rolling-shutter time correction per keypoint (measure readout once with a flashing LED; diagnostic first) | (d) | A few mm and 1–4 ms on flagship phones; more on slow-readout phones | 1 day |
| 9 | External event (slap/tap, flash) to estimate the constant suit–video delay outside the sign window | (e) | Makes absolute timing testable; precision limited by frame spacing and suit filter latency | Recording plus ½ day |

- Items 4 and 5 will widen bounds. Items 1 and 2 are the only ones expected to move point estimates materially.
- Everything here changes the analysis, so by the project's own rules it is confirmatory only for takes recorded after the commit that fixes it.

### Gaps
- None of the ranked gains has been measured on SignSure data; each needs the at-margin simulation and an internal-diagnostics check before adoption.
- The combination "two phones + board calibration + upper-limb angles during signing" has no published accuracy figure against optical motion capture.
