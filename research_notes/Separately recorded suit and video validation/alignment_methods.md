# Alignment and comparison methods for separately recorded suit FBX and video of the same sign

Scope: how to align in time and space, and then compare, two recordings of the same sign by the same
signer that were *not* captured at the same time (suit FBX on one occasion, phone video on another).
Each technique is judged by what it does to the validity of the comparison. Researched December 2026,
in about 15 tool calls. Some foundational claims (for example Procrustes algebra, DTW boundary
conditions) are standard textbook material that was not re-retrieved. Those are marked as inferences,
not cited findings.

**Central point for the report writer.** With separate performances, *any* suit-vs-video difference
mixes two things: (a) measurement disagreement between the systems, and (b) genuine variation between
the two performances (speed, rhythm, amplitude, placement). Alignment can remove some of (b), but it
cannot tell (b) apart from (a). It can also hide (a). So validity rests on a **baseline**: how far
apart two performances measured by the *same* system are (suit-vs-suit repeats, video-vs-video
repeats). The useful question becomes "is suit-vs-video no further apart than repeat-vs-repeat?" and
no longer "do the curves match?"

---

## 1. Temporal registration (DTW, constrained DTW, SRVF/Fisher–Rao, FDA landmark/penalised registration, key-pose alignment): how much do they over-fit, and how to report phase vs amplitude separately?

### Takeaway
All warping methods can make different curves look alike. Unconstrained DTW is the worst: it is
asymmetric in practice, produces "pinching" and pathological many-to-one matches, and its residual is
not a proper distance. SRVF/Fisher–Rao elastic registration is the principled option. It gives a proper
metric on the quotient space and splits the difference cleanly into a phase distance (how much warping
was needed) and an amplitude distance (residual after warping). Even so, it still over-aligns noise
unless the warp is penalised or limited. Report phase and amplitude as two separate numbers, constrain
the warp (band/penalty/slope limits), and calibrate both numbers against same-system repeat performances.

### Cited Findings
- **Phase vs amplitude framework.** FDA calls lateral displacement of curve features "phase variation", as opposed to amplitude (vertical) variation. The reference overview is Marron, Ramsay, Sangalli & Srivastava (2015), "Functional Data Analysis of Amplitude and Phase Variation", *Statistical Science* — [Marron et al. 2015 (PDF)](https://re.public.polimi.it/retrieve/handle/11311/971939/75723/2015_Marron-Ramsay-Sangalli-Srivastava_StatSci.pdf); [arXiv 1512.03216](https://arxiv.org/pdf/1512.03216)
- **Leaving phase unaligned inflates variance.** Unregistered phase variability "can artificially inflate variance and can defeat any statistical analysis", especially ANOVA-type analysis — [Guo, Wu & Srivastava, arXiv 2203.14810](https://arxiv.org/pdf/2203.14810.pdf)
- **Fisher–Rao / SRVF.** Srivastava et al. use the Fisher–Rao Riemannian metric to get a proper distance on the quotient space of functions modulo time warping. The square-root velocity function (SRVF) turns that metric into ordinary L2, which makes registration tractable — [Srivastava, Wu, Kurtek, Klassen & Marron, arXiv 1103.3817](https://arxiv.org/pdf/1103.3817)
- **Pinching and asymmetry of plain L2 registration.** Plain L2 registration has major deficiencies, including the "pinching effect" (distorted amplitude) and asymmetry. The SRVF approach avoids them — [arXiv 1912.05125](https://arxiv.org/pdf/1912.05125)
- **Penalties only limit the search space.** Srivastava's lecture notes call L2 alignment degenerate (pinching). The usual fix of adding a penalty "only reduces the search space, not really solving the problem." The Fisher–Rao metric avoids pinching without external constraints — [Srivastava lecture notes](https://www.asc.ohio-state.edu/kurtek.1/Lecture2_Srivastava.pdf) (search-snippet attribution, not confirmed against the paper)
- **Penalty trade-off.** At λ = 0 the solution is symmetric but pinches. As λ grows, the pinching disappears but alignment weakens, and the penalty "simply curtails the amount of warping, irrespective of function shapes" — [arXiv 2203.14810](https://arxiv.org/pdf/2203.14810.pdf) (search-snippet attribution, not confirmed against the paper)
- **SRSF warp penalty.** The squared L2 distance between the SRSF of the warp and the identity warp is used as a penalty that pulls the estimated phase towards identity — [Spatially penalised registration, arXiv 2207.10914](https://arxiv.org/pdf/2207.10914)
- **Over-alignment shows up in practice with fdasrsf.** A movement-data study (gait, knee osteoarthritis, IDEA cohort) using the fdasrsf Python package found that λ = 0 gives "sharp staircase-like patterns indicative of over-alignment". λ = 4 gave warps clustered tightly around identity, and λ = 2 was chosen by grid search plus visual inspection. That choice is ad hoc and specific to the data (search-snippet attribution, not confirmed against the paper). The full PDF was too large to fetch — [search summary of Borgert et al., "Elastic Shape Analysis of Movement Data", arXiv 2409.13938](https://arxiv.org/pdf/2409.13938). (The arXiv abstract page confirms authors Borgert, Hannig, Tucker, …, Marron and the IDEA gait data. It also reports that shape-based curve features were more strongly associated with OA severity than discrete landmark summaries — [arXiv abs](https://arxiv.org/abs/2409.13938))
- **Penalised continuous registration (Ramsay & Silverman).** This approach adds a penalisation term that "forces the choice of the warping functions toward functions that do not differ significantly from the identity" — [search snippet, Marron/Ramsay/Sangalli/Srivastava material](https://www.mate.polimi.it/biblioteca/add/qmox/27-2015.pdf) (search-snippet attribution, not confirmed against the paper)
- **Landmark registration needs unambiguous landmarks.** "While landmarks are useful when they exist in a natural way, in many situations these cannot be found or unambiguously located" — [arXiv 2203.14810](https://arxiv.org/pdf/2203.14810.pdf). The R `fda::landmarkreg` documentation says it is essential that every landmark is clearly defined in each curve and in the template — [fda landmarkreg docs](https://search.r-project.org/CRAN/refmans/fda/html/landmarkreg.html)
- **Soft alignment with landmarks plus shape.** Guo, Wu & Srivastava propose data-driven "soft" alignment that combines shape and landmarks, for cases where landmarks are uncertain — [arXiv 2203.14810](https://arxiv.org/pdf/2203.14810.pdf)
- **Separate generative models for phase and amplitude.** Tucker, Wu & Srivastava (CSDA 2013) fit joint phase and amplitude distributions after SRVF separation. This is a template for a phase-amplitude noise model built from repeat performances — [arXiv 1212.1791](https://arxiv.org/pdf/1212.1791); [published PDF](https://ani.stat.fsu.edu/%7Ewwu/papers/TuckerCSDA13.pdf)
- **Phase and amplitude distances as proper metrics.** Phase distance measures the warp needed and the residual SRVF distance gives amplitude distance. Both are proper metrics, invariant to shape-preserving transforms — [Dimensionality Reduction using Elastic Measures, arXiv 2209.04933](https://arxiv.org/pdf/2209.04933)
- **Constrained DTW is almost always more accurate than unconstrained DTW.** It prevents pathological warpings, for example one heartbeat mapped onto a dozen. The Sakoe–Chiba band is "by far the most used constraint" and cuts the cost from O(L²) to O(W·L). In Ratanamahatana–Keogh work the band width is "often set to 10%" — [Elastic bands across the path, arXiv 1808.09617](https://arxiv.org/pdf/1808.09617); [Ratanamahatana & Keogh, learned constraints (PDF)](https://www.cs.ucr.edu/~eamonn/RATANAMC.pdf) (search-snippet attribution, not confirmed against the paper). (Keogh's "DTW myths" PDF could not be extracted in this session, so it is not cited as support.)
- **DTW in sign-language pose evaluation.** DTW-MJE (DTW plus Mean Joint Error) is the standard keypoint-distance metric in sign language production (SLP), but there is no single canonical definition or normalisation. One paper defines it as the average frame-pair distance along the optimal warping path — [SignVerse-2M, arXiv 2605.01720](https://arxiv.org/pdf/2605.01720). Ham2Pose proposed a normalised nDTW-MJE — [Ham2Pose, arXiv 2211.13613](https://arxiv.org/pdf/2211.13613). DTW-MJE is used in the SLRTP challenge — [arXiv 2606.22959](https://arxiv.org/pdf/2606.22959)

### Inferences
- **Fit for SignSure.** The existing `elastic.py` (one shared warp across all nine angles, ±0.25 s, slopes 1/3–3) already matches the literature's advice: Fisher–Rao metric plus explicit bounds on the warp. With separate performances the useful outputs are its two numbers. (i) Phase distance or warp RMS shift: how differently timed the two performances were. (ii) Amplitude/shape RMS after alignment. Neither number on its own shows measurement error. Both have to be compared with the same quantity computed between two suit repeats or between two video repeats.
- **Sign windows will no longer match.** The project's finding that only *local* timing is testable (a constant delay is absorbed by global sync) gets worse with separate takes. Global duration will differ too, so a first stage should normalise each sign window to [0, 1]: start and end from each recording's own wrist-speed threshold, the same rule `multiview.py` uses for the FBX. Elastic warping then handles within-window rhythm. In other words, landmark registration on the onset, peak and offset of wrist speed, then a constrained elastic refinement.
- **Warp in one direction only.** Over-fitting risk grows with the number of channels warped independently. One shared warp for all angles, as implemented, is much more conservative than a per-angle warp. A per-angle warp lets every angle "find" its own best match, which biases toward agreement.
- **Pre-register the constraints.** Window, slope and λ should be fixed before analysing takes, like the existing margins. Tuning them on suit-vs-video pairs would choose the warp that makes the two systems agree.
- **Key-pose / hold alignment** needs no warping inside the movement. Only the start/end holds and the peak or extreme poses are matched. It is the least prone to over-fitting, but it discards trajectory information (see question 3).
- **Unconstrained DTW-MJE should not be the primary metric** for a validation claim. It is unbounded in warping, so its distance is biased low, and its scale depends on implementation choices (see question 4).

### Gaps
- No source found that quantifies how much elastic registration lowers the residual between two *truly different* curves as a function of noise level, with numbers usable directly for joint angles at 30–60 fps. The project's own simulation (`single_take_simulation.py` with a `delay_s` and amplitude change) is the best way to get this.
- Could not extract the specific window-size vs accuracy numbers from Keogh's "DTW myths".
- No fdasrsf-specific guidance on the λ argument was found. Check the package documentation.

---

## 2. Spatial alignment: Procrustes/similarity alignment, invariant features, different body placements and camera views. Is single-view (monocular) 3D pose acceptable?

### Takeaway
For separate recordings, the safest spatial comparison is in **invariant features**. That means joint
angles between segment vectors (SignSure's nine angles are already frame-, scale- and
handedness-invariant), plus positions normalised by shoulder width in a body-fixed (trunk) frame.
Procrustes/similarity alignment is useful but has to be fitted on a pre-registered subset (trunk/hips
in a static hold) and not on the moving joints, or it absorbs real differences. Monocular 3D pose is
**not** an acceptable reference for degree-level validation. Published benchmarks put monocular elbow
flexion error at roughly 16–29° MAE against marker capture, and depth error at 2–3× the in-plane error.
That is above the project's ±15° margin. Monocular 2D can be used only for angles that lie in the
image plane, with a controlled camera orientation.

### Cited Findings
- **Monocular benchmark (Rode et al., Scientific Reports 15:38767, Nov 2025).** 11 open-source estimators (OpenPose, AlphaPose, HRNet, Detectron2, BlazePose, RTMPose, RTMO, **RTMW**, plus 3D lifters MotionBERT, PoseFormerV2, MotionAGFormer) were tested against marker capture with four webcams (frontal and sagittal, two heights). Elbow flexion MAE was 21.5–28.9° in 2D and 16.3–26.0° in 3D. 3D depth errors were about 2–3× larger than in-plane errors, and the authors advise keeping measured angles in the image plane. They conclude monocular HPE "is not accurate enough to achieve clinically relevant measurements in its current state" and suggest 2D with optimal camera orientation, or multi-view, for higher accuracy — [Rode et al. 2025, PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC12589393/). (The 28.9/26.0 upper bounds come from the search summary. The fetched text gave only the lower bounds, and the upper bounds sit in tables.)
- **Camera placement and participant orientation drive monocular accuracy.** Kim, Jung & Mo (IEEE Access 2025) found shoulder accuracy best at 135°, 180° and 315° camera positions and elbow best at 90° and 135° — [IEEE Access via DOAJ](https://doaj.org/article/bbd796d1b42c43c994aa24a51ec1ec64). An ICORR 2025 study found BlazePose elbow-flexion accuracy significantly influenced by participant orientation to the camera, and less accurate than IMUs — [ETH research collection](https://www.research-collection.ethz.ch/items/62b944dd-2f46-401c-acdc-b9d98ee4d441)
- **Frontal camera best for reachable workspace.** Monocular markerless capture agreed best with marker capture from a frontal configuration — [Donahue et al., arXiv 2602.13176](https://arxiv.org/html/2602.13176)
- **Large framework comparison against synchronised mocap.** 16 frameworks were compared on exercise videos from two camera views. MeTRAbs was best overall, and AlphaPose, rtmlib and YOLOv7 were the top 2D performers (weighted MAE and ICC on joint angles) — [Kahl et al. 2026, IEEE TPAMI (Consensus)](https://consensus.app/papers/details/w:2f901b0b-bdb3-46dd-9d68-115c086f6d61/?utm_source=claude_code)
- **Shoulder normalisation in sign pose metrics.** Sign-pose evaluation metrics normalise "by pose shoulder": shoulder midpoint as origin, shoulder width = 1 — [Meaningful Pose-Based Sign Language Evaluation, arXiv 2510.07453](https://arxiv.org/html/2510.07453v1)
- **Spatial plus temporal alignment comes first in dance scoring.** An automated dance-scoring system performs space and time alignment first "to avoid misjudgment from misalignment", then compares relative joint locations, velocities, orientations and inter-limb areas — [Fan et al. 2025, ECICE (Consensus)](https://consensus.app/papers/details/w:2bf6e778-e762-4e90-8064-2d62c1d114f7/?utm_source=claude_code)

### Inferences
- **Keep the second phone if at all possible.** When the suit and video are separate, the video still needs its own 3D reconstruction. Two synchronised phones are needed for each *video* take; the two phones do not need to be synchronised with the suit. The existing self-calibration, triangulation and RTMW pipeline can be reused unchanged on the video-only take. The only change is that the suit-to-video temporal coupling is replaced by registration.
- **Monocular fallback, as exploratory only.** If only one phone exists, the defensible choice is a 2D, image-plane comparison: project the suit's 3D skeleton into the camera view after a pose fit, like the existing `fingers_front.suit_placement`. Restrict it to angles roughly parallel to the image plane, for example elbow flexion from a side view or shoulder abduction from a front view. Treat it as exploratory. Monocular 3D lifters' depth errors would dominate the ±15° margin.
- **Procrustes in this setting.** A similarity (scale + rotation + translation) Procrustes fit between suit and video skeletons, using the trunk and hip points in the pre-sign hold, places both in a common body frame. Applied per frame or on the moving joints, it would absorb real differences in arm position. Fit it once per take (or on the hold), then compare. The nine angles do not need it at all, because they are already invariant. It matters only for position- or trajectory-based metrics (question 3).
- **Different body placement is handled by trunk-relative frames.** Express hand and wrist positions relative to the trunk frame, normalised by shoulder width. This removes where the signer stood and how they faced the camera, but keeps signing-space differences, which are linguistically meaningful and should be reported, not normalised away.
- **Definition offsets need a hold in both recordings.** The existing per-angle `pre_sign_hold` offset rule still works if *both* recordings contain a still hold. Separate occasions may change suit fit and calibration, so the offset has to be re-estimated per recording, not carried over.

### Gaps
- No published study found that validates monocular 3D *upper-body* angles for signing specifically (fast, close-to-body, self-occluding hand movements). The available benchmarks use exercise or gait movements.
- Shoulder-angle MAE for monocular methods was not reported in the Rode et al. text.

---

## 3. Shape-level comparisons that do not need frame correspondence (key poses/holds, range of motion, trajectory shape, path curvature, handshape at the hold, angle distributions)

### Takeaway
Features that summarise a performance without frame-by-frame matching are the most robust to tempo
and rhythm differences, and the least prone to over-fitting through warping. Examples: the held end
pose, the pre-sign hold, the extreme pose, range of motion, path length, curvature or shape of the
wrist trajectory in the trunk frame, the handshape at the hold, and empirical angle distributions.
The price is lost information and a few scalars per take, so their agreement margins and repeat
baselines must be set per feature. Waveform similarity from repeat studies (for example CMC/CMD, RMSE
after offset correction) gives a template for reporting them.

### Cited Findings
- **Offset-corrected waveform plus range-of-motion agreement between two systems.** An IMU (RehaGait) vs Vicon study reported, after offset correction, CMC > 0.95 and waveform RMSE < 5° for walking and < 8° for running, plus range-of-motion RMSE of 4–9°. Test–retest repeatability of the IMU waveforms was CMC > 0.937 with RMSE about 3° (walking) and 3–7° (running). Inter-system error is therefore reported next to the same system's repeat error — [Nüesch et al. 2017, J Biomech (Consensus)](https://consensus.app/papers/details/w:698de323-c3bd-4386-8333-8ec040ce8173/?utm_source=claude_code)
- **Repeat reliability of markerless kinematics differs strongly by plane.** Between-session waveform CMD for joint angles was 0.969 (sagittal), 0.554 (frontal) and 0.327 (transverse) for KinaTrax markerless gait, with SEM and minimal detectable change (MDC) for scalar parameters — [Schoenwether et al. 2025, PLoS ONE (Consensus)](https://consensus.app/papers/details/w:8de3a1d2-563f-4c5c-af84-8728e6f445bd/?utm_source=claude_code)
- **Combining SPM, Bland–Altman, ICC and intra-subject variability.** A 2026 IMU workflow study used SPM, Bland–Altman, ICCs, intra-subject variability and paired comparisons together, and reported repeated-trial ICC 0.945–0.996 next to inter-workflow agreement — [Rattanakoch et al. 2026, PLoS ONE (Consensus)](https://consensus.app/papers/details/w:12aae2b1-e619-4a50-bd74-ff9745c44d90/?utm_source=claude_code)
- **Curve-shape agreement plus correlation/regression in signing.** An early sign-language study compared video-derived descriptors with marker mocap by checking that curve shapes resemble each other, then by correlation and regression of the descriptors on mocap variables — [Karppa et al. 2012, LREC (Consensus)](https://consensus.app/papers/details/w:06cf3939-2041-47ad-a5d1-8ea32cb999d7/?utm_source=claude_code)
- **Kinematic parameters separate sign types.** In Israeli Sign Language, motion capture showed lexical signs differ from constructed action and classifier forms on several kinematic parameters — [Stamp et al. 2023, Language and Speech (Consensus)](https://consensus.app/papers/details/w:b25c1b11-c946-427c-8d10-f0d4ce4449b9/?utm_source=claude_code). In ASL, signers' communicative movements were more rhythmic and smoother than their non-communicative ones — [Liu et al. 2025, Open Mind (Consensus)](https://consensus.app/papers/details/w:9c62f2e4-2eed-488b-bae3-97ab04caca4f/?utm_source=claude_code)
- **Hands-only features retrieve the same sign best.** In sign retrieval across signers, hands-only keypoint selection gave the best DTW-based metric (mAP 55%, P@10 53%), vs 45%/41% for padding-based mean joint error (APE) — [arXiv 2510.07453](https://arxiv.org/html/2510.07453v1)
- **Shape features beat discrete summaries in gait.** Elastic shape features of full gait curves were more strongly associated with OA severity than discrete landmark summaries. So reducing to scalars loses real information — [Borgert et al., arXiv 2409.13938](https://arxiv.org/abs/2409.13938)

### Inferences
- **Recommended hierarchy for SignSure with separate takes:**
  1. **Static key poses** (no correspondence problem): the nine angles averaged over (a) the pre-sign hold, (b) the held handshape or end pose of the sign (`held_frames` already exists for fingers), and (c) the post-sign hold. These are directly comparable and close to the existing TOST machinery (one value per angle per take, with a noise model from still frames).
  2. **Extremes and range**: per-angle min, max and range over the sign window. These are robust to tempo, but each is a single noisy extreme. Use a robust percentile (for example the 5th–95th percentile range) rather than the absolute min and max.
  3. **Trajectory shape in the trunk frame**: wrist/knuckle-centre path normalised by shoulder width, compared with an elastic *curve* (shape) distance on the 3D path. That distance is invariant to speed by construction (SRVF of a parametrised curve), which separates the spatial path from timing.
  4. **Time-normalised waveforms with constrained elastic registration** (question 1): the richest comparison, and the one most prone to over-fitting.
  5. **HaMeR handshape at the hold**: already compares held frames, so it carries over to separate recordings almost unchanged, as long as the held window is identified independently in each recording.
- **Angle distributions** (for example a histogram or kernel density of each angle over the sign window, compared by Wasserstein-1 distance) need no correspondence and are tempo-invariant. They are also blind to order: a reversed movement gives the same distribution. Use them only as a supplement.
- **Path curvature and jerk** are highly noise-sensitive in video (second and third derivatives). The project's 6 Hz filter helps, but these should stay descriptive.

### Gaps
- No published sign-language study found that compares the *held handshape* or end pose between a suit recording and a separately recorded video.
- No margins found in the literature for range-of-motion or end-pose agreement in signing. They would have to be pre-registered from repeat data.

---

## 4. How these methods behave as a validation metric: null distributions, same-signer repeat baselines vs suit-vs-video distance

### Takeaway
Raw alignment distances (DTW-MJE, elastic distances) have no absolute meaning. Their scale depends
on implementation details (normalisation, padding, keypoint subset, path-length normalisation), and
warping biases them low. The literature validates such metrics by ranking or retrieval (same sign vs
other signs) and by correlation with human judgment, not by absolute thresholds. For SignSure the
defensible design is a **repeatability-anchored comparison**. Record several repeats of the sign with
the suit (and with video), compute the chosen distance within each system (repeat-vs-repeat) and
across systems (suit-vs-video), using the identical alignment pipeline, and bound the
systematic suit–video disagreement b̂² = D_SV² − ½(D_SS² + D_VV²) (squared units) by a pre-registered
margin.

### Cited Findings
- **Implementation details drive the result.** In a 2025 meta-evaluation of pose-based sign-language metrics, the authors state that "the devil is in the implementation details". Fill values for missing keypoints, padding (zeros vs first frame vs DTW), trimming inactive frames, keypoint subsets and path-length normalisation all changed results — [arXiv 2510.07453](https://arxiv.org/html/2510.07453v1)
- **Retrieval-based meta-evaluation.** That evaluation pooled ASL Citizen, Sem-Lex and PopSign ASL (169 signs, ≤ 20 samples each). Every same-sign sample was a target, and distractors were sampled 4:1. Best DTW variants reached mAP 53–55% and P@10 52–53%. Ham2Pose nAPE and nDTW reached only 26–27% mAP. A learned embedding (SignCLIP, ASL fine-tuned) reached 91% mAP — [arXiv 2510.07453](https://arxiv.org/html/2510.07453v1)
- **Correlation with human judgment varies widely.** Segment-level Spearman correlations were −0.41 (nAPE), −0.10 (nDTW), 0.76 (tuned DTWpp), 0.43 (nDTWpp), vs inter-human 0.77. The same DTW family can range from negative to near-human correlation depending on settings. Path-length normalisation helped one learned-latent DTW metric overall (SVAE 0.07 → SVAEn 0.38) — [arXiv 2510.07453](https://arxiv.org/html/2510.07453v1)
- **Known DTW-MJE limitation.** One SLP paper notes its method lagged a baseline on DTW-MJE while winning other metrics, and attributes this to the metric's evaluation behaviour — [arXiv 2309.12179](https://arxiv.org/pdf/2309.12179)
- **Linguistic blind spots of distance metrics.** Distance metrics ignore linguistically important properties such as signer speed variation and hand dominance — [arXiv 2510.07453](https://arxiv.org/html/2510.07453v1)
- **Repeat error alongside inter-system error.** Gait-validation practice reports test–retest repeatability (for example RMSE 3°) next to inter-system RMSE (< 5–8°) — [Nüesch et al. 2017](https://consensus.app/papers/details/w:698de323-c3bd-4386-8333-8ec040ce8173/?utm_source=claude_code). Some studies use SEM and MDC as the "smallest real difference" — [Schoenwether et al. 2025](https://consensus.app/papers/details/w:8de3a1d2-563f-4c5c-af84-8728e6f445bd/?utm_source=claude_code)
- **Reference-template systems show method-dependent differences.** A smartphone physiotherapy app compared patient MediaPipe keypoints with physiotherapist reference videos using cosine similarity and DTW, and validated it against optoelectronic mocap (QTM). It found statistically significant differences between methods across exercises and stressed choosing the method per exercise — [Pereira et al. 2023, Sensors (Consensus)](https://consensus.app/papers/details/w:1364535d-0e9d-45d6-8686-a7919978c14b/?utm_source=claude_code)

### Inferences
- **Proposed design (to pre-register):** for each sign record k ≥ 3 suit repeats and k ≥ 3 two-phone video repeats in one session. Ideally the suit is worn during the video repeats too. That gives *synchronised* pairs (the current pipeline) **plus** separate pairs, so the extra error from separate recording can be measured directly.
  - Within-suit distance D_SS: all repeat pairs, the same alignment and metric.
  - Within-video distance D_VV: all repeat pairs.
  - Cross distance D_SV: suit repeat i vs video repeat j, for i ≠ j (separate) and, when available, i = j (synchronised).
  - **Claim, as a bias bound in squared units.** Model each recording as true performance + system noise, with performance variance σp², suit noise σs², video noise σv² and suit–video bias b. Then E[D_SS²] = 2σp² + 2σs², E[D_VV²] = 2σp² + 2σv², and E[D_SV²] = 2σp² + σs² + σv² + b². So **b̂² = D_SV² − ½(D_SS² + D_VV²)** estimates the systematic disagreement, with performance variation and both noise terms removed. The equivalence claim is √b̂² (an RMS-type bias) < Δ, with Δ pre-registered in degrees to match the project's RMS framing. Test it by TOST or by a bootstrap over *repeats* (not frames, which are autocorrelated with effective n ≈ 2–7 per the project's own findings). Do **not** use D_SV − max(D_SS, D_VV). It over-subtracts whenever σv > σs, which is the expected case because video is noisier, so real disagreement gets absorbed into the noisier system's repeat distance. A permutation null that shuffles "system" labels among repeats is a supplementary check. It is valid only with enough repeats (k = 3 per system gives just C(6,3) = 20 label permutations, so k ≥ 4–5 is advisable). b̂² can come out negative by chance. Report it truncated at zero, along with its interval.
- **Variance decomposition.** A mixed model (angle summary ~ system + (1 | repeat)) splits the variance into between-performance variance and system bias. That is the cleanest way to say how much of the separate-recording disagreement is performance variation. The project already has `app/validation/mixed_effects`.
- **Use the same warp constraints everywhere.** D_SS, D_VV and D_SV must use identical warp constraints. That makes the over-alignment bias *comparable* across the three distances, but it does not make it cancel. A warp can absorb a systematic suit-vs-video difference that looks like timing (for example a consistently later elbow peak caused by a definition offset), and that absorption appears only in D_SV. So also report the unwarped (window-normalised only) b̂², and the phase component separately.
- **The synchronised design stays the primary evidence.** It measures system disagreement with performance variation removed by construction. Separate-recording comparisons answer a different question ("would a video of a later performance reproduce the suit recording within normal repeat variation?") and should be labelled that way. A pass there must not be worded as suit accuracy.
- **Report phase and amplitude baselines separately.** For example: "suit-vs-video warp RMS shift 60 ms vs suit-vs-suit 55 ms", and "amplitude RMS after alignment 9° vs repeat 7°".

### Gaps
- No published null distribution of DTW or elastic distances between same-signer repeats of a single sign was found. It must be measured locally.
- No published study was found that compares mocap and video of the *same signer recorded at different times* for sign language and uses a repeat baseline. The closest are reference-template exercise and dance systems (question 5) and synchronised mocap-vs-video validation (Karppa et al. 2012).

---

## 5. Published examples of comparing mocap/reference and video recorded at different times (sign language, dance, sport, rehabilitation templates)

### Takeaway
Comparing a live performance with a reference recorded separately is common in exercise-feedback and
dance-scoring systems. They almost always use DTW (sometimes on joint angles, sometimes with
confidence weighting) and report interpretable joint-level deviations. They are designed for
*feedback*, not measurement validation: few of them separate performer variation from measurement
error or report a repeat baseline. In sign language, published mocap-vs-video comparisons use
synchronised recordings. Sign-production metrics (DTW-MJE) compare *different* performances, often by
different signers, which is close to SignSure's separate-recording problem. They are known to be
sensitive to implementation choices and to correlate only moderately with human judgment.

### Cited Findings
- **Exercise form, monocular.** Pose estimation feeds joint-angle trajectories; confidence-aware DTW aligns learner to reference before computing interpretable per-joint deviations. Designed to tolerate noisy poses and speed differences — [Smakova et al. 2026, IEEE SIST (Consensus)](https://consensus.app/papers/details/w:2cfa14bd-aba0-42d6-9d0e-6ef2bd45e2d5/?utm_source=claude_code)
- **Home physiotherapy.** MediaPipe keypoints were compared with physiotherapist reference videos by cosine similarity and DTW, and validated against QTM mocap. The methods gave significantly different results by exercise — [Pereira et al. 2023, Sensors](https://consensus.app/papers/details/w:1364535d-0e9d-45d6-8686-a7919978c14b/?utm_source=claude_code)
- **Dance against a gold-standard performance.** Kinect skeleton tracking with signal-processing and soft-computing methods temporally aligned dance movements from two different users and scored one against the other (ACM MM 2011, ~230 citations) — [Alexiadis et al. 2011](https://consensus.app/papers/details/w:642f9c2e-eb23-44aa-9868-6b16e071279d/?utm_source=claude_code)
- **Dance with music-beat sync.** Time synchronisation was calibrated from music beats, with reference-pose and key-frame selection and time-offset correction. Reported key-frame matching accuracy was > 95% — [Tan 2026 (Consensus)](https://consensus.app/papers/details/w:05b32a86-5559-4602-b2f4-251572603650/?utm_source=claude_code). This is an example of an external timing cue (a landmark) replacing signal-based alignment.
- **Dance scoring with explicit space and time alignment** before feature comparison — [Fan et al. 2025](https://consensus.app/papers/details/w:2bf6e778-e762-4e90-8064-2d62c1d114f7/?utm_source=claude_code)
- **Sign-language video vs mocap (synchronised).** Karppa et al. 2012 compared computer-vision descriptors with marker mocap by curve-shape resemblance, correlation and regression — [Karppa et al. 2012, LREC](https://consensus.app/papers/details/w:06cf3939-2041-47ad-a5d1-8ea32cb999d7/?utm_source=claude_code)
- **Sign-production evaluation across performances.** DTW-MJE / nDTW-MJE compare generated with reference pose sequences, and the open-source pose-evaluation toolkit from arXiv 2510.07453 is the closest reproducible implementation — [Ham2Pose](https://arxiv.org/pdf/2211.13613); [arXiv 2510.07453](https://arxiv.org/html/2510.07453v1)

### Inferences
- **None of the template systems found validates a measurement claim** the way SignSure does (pre-registered equivalence margins, noise model). Their methods (DTW on angles, per-joint deviation) are reusable, but their validity arguments are not. SignSure would need the repeat-baseline design in question 4 to make a defensible separate-recording claim.
- **An external timing cue makes temporal landmarks unambiguous** without fitting them to the signals being compared. Examples are music beats in dance, or, for SignSure, a clap or metronome tone recorded in both sessions. The signer could start each take on a beep, with a deliberate hold before and after. This greatly reduces reliance on warping.

### Gaps
- No peer-reviewed study was found that uses a mocap suit recording as a reference template and a later video as the test, with a repeatability baseline, in any domain (sign language, dance, sport or rehab). This appears to be a genuine gap. Search coverage was limited (Consensus free tier returned 3 papers per query).
- Sport-technique examples (for example golf or throwing compared with a mocap template) were not covered in this session.
