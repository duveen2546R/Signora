# How sign language motion capture, avatars and production systems are validated without a video recorded at the same time

Scope: methods that compare captured or avatar signing with an *independent* reference (a separately recorded human signer, a notation, a recogniser, or human judgement). Searched December 2026 using web search, a few page fetches and one Consensus query. Many findings below come from search abstracts or snippets, not full papers; they are marked "per abstract/snippet" where that matters. Two PDFs (LSF-ANIMAL 2020 and Maina et al. 2026) could not be text-extracted, so only abstract-level facts are used for them.

## 1. Perceptual and linguistic validation with Deaf signers

### Takeaway
The field mostly validates sign avatars and mocap-driven signing through **human judgement**: Deaf/native signers watch the animation, then answer comprehension questions and Likert ratings (grammaticality, understandability, naturalness), often next to a video of a human signer as baseline. This approach needs no simultaneous video. Panels are small (about 5–41 people), and the statistics are often descriptive. A small team can do this for a handful of signs.

### Cited Findings
- **Huenerfauth / Kacorri / Lu (CUNY, later RIT; ASL; 2010s):** the lab's standard protocol is that native ASL signers watch animations, then answer Likert-scale subjective questions and comprehension questions — [Kacorri, Lu & Huenerfauth 2013, TACCESS](https://terpconnect.umd.edu/~hernisa/pub/2013-taccess-kacorri-lu-huenerfauth.pdf); [LREC 2014 stimuli release](https://www.sign-lang.uni-hamburg.de/lrec/pub/14010.html)
- The LREC 2014 release provides scripted ASL passages with four comprehension questions each, plus Likert items on grammatical correctness, ease of understanding and naturalness — [sign-lang@LREC 2014](https://www.sign-lang.uni-hamburg.de/lrec/pub/14010.pdf)
- The group reports a low correlation between subjective ratings and comprehension scores, so they design comprehension questions separately (per search summary of the best-practices paper) — [Huenerfauth & Kacorri 2015, CSUN](https://terpconnect.umd.edu/~hernisa/pub/2015-csun-huenerfauth-kacorri.pdf)
- Showing videos of human signers within the same study had a small positive effect on comprehension of the animations. Baseline videos are useful but slightly change responses — [Kacorri, Lu & Huenerfauth 2013](https://huenerfauth.ist.rit.edu/pubs/kacorri-lu-huenerfauth-2013-taccess-preprint.pdf)
- Participant demographics (sub-populations) shift comprehension and subjective scores — [Kacorri et al. 2017, TACCESS](https://terpconnect.umd.edu/~hernisa/pub/2017-taccess-kacorri-et-al.pdf)
- Eye tracking was added to Likert and comprehension measures for facial expressions, because signers may not consciously notice a facial expression — [Kacorri, Harper & Huenerfauth 2014](https://terpconnect.umd.edu/~hernisa/pub/2014-uahci-kacorri-harper-huenerfauth.pdf)
- **Validating mocap data itself (Lu & Huenerfauth):** five native ASL signers rated the correctness and understandability of the glove-collected handshape data. Twelve other native signers then watched animations made from the motion-capture data and answered comprehension questions about the stories — [Lu & Huenerfauth 2013, CSL preprint](https://huenerfauth.ist.rit.edu/pubs/lu-huenerfauth-2013-csl-preprint.pdf); [corpus page](https://latlab.ist.rit.edu/downloads.html). The first corpus release has 98 passages from 3 native signers (215 min); access by request — [LATLab downloads](https://latlab.ist.rit.edu/downloads.html)
- **Kipp, Heloir & Nguyen (IVA 2011, DGS) "delta testing":** comprehensibility is measured *relative to human signers*, comparing avatar comprehension with comprehension of a human signer. The companion paper is Kipp, Nguyen, Heloir & Matthes, ASSETS 2011, "Assessing the deaf user perspective on sign language avatars" (both cited by later papers) — [sign-lang@LREC 2026 paper citing them](https://www.sign-lang.uni-hamburg.de/lrec/pub/26040.pdf); [Springer link](https://unpaywall.org/10.1007%2F978-3-642-23974-8_13)
- **Isolated sign comprehensibility test (ISIT, de Martino et al. 2017):** individual animated signs are judged against video of a sign language interpreter — [Wasserroth et al. 2025, arXiv](https://arxiv.org/html/2508.05358v1)
- **Wasserroth, Avramidis et al. 2025 (DGS avatar, HoloLens 2):** nine recruited, eight completed (seven deaf, one hearing interpreter). Sentences were split into meaning units and scored against interpreter transcripts (1 / 0.5 / 0). The authors ran no statistical test on comprehension. Fewer than 50% of sentence parts were understood on average — [arXiv 2508.05358](https://arxiv.org/html/2508.05358v1)
- **LSF-ANIMAL (Naert, Larboulette & Gibet, LREC 2020; Sign3D lineage):** a French Sign Language mocap corpus for avatar animation, recorded with Qualisys optical capture (per PDF link annotations). Its quality was judged on intelligibility, accuracy and realism by 41 participants, including native LSF signers (per abstract) — [ACL Anthology](https://aclanthology.org/2020.lrec-1.736); [Sign3D corpus page](https://www.sign-lang.uni-hamburg.de/lrec/data/sign3d.html)
- An LSF study evaluated a virtual signer animated from mocap with Deaf native signers and hearing beginners, including gaze focus (authors and year not confirmed from snippet) — [Malala, Prigent, Braffort, Berret et al., LREC 2018 workshop "Which Picture?" methodology](https://www.sign-lang.uni-hamburg.de/lrec/pub/18028.html)
- **Irish Sign Language (Smith & Nolan, SiGML/HamNoSys avatar):** 15 sign language users answered comprehension questions after avatar videos. Participants underestimated their own comprehension when asked directly (per snippet) — [CORE](https://core.ac.uk/download/426878869.pdf)
- **Maina, Wanzare & Obuhuma 2026 (Kenyan SL, sign-lang@LREC 2026), "Perceptual Validation of 3D Pose-Guided Sign Language Synthesis":** argues pose metrics such as PCK measure structural accuracy but not whether a sign's meaning survives rendering (per search snippet only) — [PDF](https://www.sign-lang.uni-hamburg.de/lrec/pub/26067.pdf)
- Deaf community involvement is described as essential in evaluating sign language systems (Kazakh-Russian SL avatar, 2026 workshop) — [sign-lang@LREC 26040](https://www.sign-lang.uni-hamburg.de/lrec/pub/26040.pdf)
- Cross-cultural predictability of avatar attitudes (Moroccan SL vs ASL findings) — [arXiv 2307.02103](https://arxiv.org/pdf/2307.02103)

### Inferences
- **Feasibility for a small team: high.** Typical panels are 5–15 Deaf signers, so a panel of about 8–15 ISL signers falls within normal practice. A suitable design: (a) open-response sign identification of the avatar sign; (b) the same for a separately recorded video of the human signer (the delta-testing baseline); (c) Likert ratings for correctness/naturalness; (d) present stimuli in randomised, counterbalanced order. Paired identification rates (avatar vs. human video) per sign can be compared descriptively or with an exact McNemar / mixed-effects logistic model.
- Neither the video nor the suit capture needs to be simultaneous. The human video is a reference for *the sign*, not for *the take*. This answers a different question from SignSure's current single-take equivalence test: whether the sign is understood, not whether two measurements of one performance agree.
- The Huenerfauth findings (ratings and comprehension disagree; baseline videos shift scores) argue for collecting both measures, and for deciding in advance whether to show human videos.

### Gaps
- The sample sizes, recognition rates and statistics of Kipp et al. 2011 delta testing were not retrieved (full text not reached).
- No ViSiCAST/eSIGN, Paula (DePaul), JASigning or MocapLab evaluation protocol was retrieved in this search. Their methods and numbers are not covered here.
- **No ISL-specific avatar evaluation with Deaf participants was found.** Searches returned Irish SL, DGS, LSF, Kenyan, Moroccan and Kazakh-Russian work instead.
- The full LSF-ANIMAL evaluation design (conditions, statistics, results) was not extracted.

## 2. Phonological-parameter validation (handshape, location, movement, orientation, non-manuals)

### Takeaway
Expert coding of phonological parameters is an established way to describe signs. On video, inter-annotator agreement is good (κ about 0.73–0.98, handshape lowest). However, no study was found that validates a mocap capture by having experts code the capture and a separate reference video and comparing the codes. 3D-LEX (2024) is the closest mocap-based work.

### Cited Findings
- On NGT video, annotators using a standard phonology framework agreed 77.9% (κ = 0.73) for handshape, up to 98.9% (κ = 0.98) for other parameters. Handshape was least reliable — [Visual Iconicity Challenge, arXiv 2510.08482 (2025)](https://arxiv.org/pdf/2510.08482)
- Two annotators labelled 500 WLASL100 samples with ASL-LEX 2.0 parameters: handshape 94.2%, location 91.8%, movement 87.4%, orientation 89.6%, Cohen's κ > 0.85 (2026 preprint, per snippet) — [arXiv 2604.08761](https://arxiv.org/pdf/2604.08761)
- 3D-LEX: a motion-capture lexicon of isolated ASL and NGT signs with semi-automatic annotation of phonetic properties (agreement statistics not retrieved) — [sign-lang@LREC 2024](https://aclanthology.org/2024.signlang-1.33.pdf)
- Single-camera classification of handshape, orientation and location: location contributes most to sign recognition, handshape least — [Classification of Phonological Parameters, arXiv 2205.12072 (2022)](https://arxiv.org/pdf/2205.12072)
- HamNoSys/SiGML is used as the *input* notation for avatar systems (e.g., the Irish SL study above) — [CORE](https://core.ac.uk/download/426878869.pdf)

### Inferences
- A feasible protocol that needs no simultaneous video: two ISL-fluent coders, blind to source, code each sign's handshape (start/end), location, movement, orientation and non-manuals. They code it once from the rendered avatar or suit skeleton and once from a separately recorded human video. Report per-parameter match rates with Cohen's κ, and coder-vs-coder agreement on the same source as the ceiling. A HamNoSys transcription can be the shared code.
- Handshape is both the hardest parameter to code reliably and the weakest part of glove capture (section 5). Report it separately.
- This catches *categorical* errors (wrong handshape or location), which matter linguistically, rather than degrees of angle error.

### Gaps
- No paper was found that reports parameter-level agreement between a mocap capture and an independent video of the same sign.
- No automatic HamNoSys/SiGML comparison of a capture with a reference transcription was found.

## 3. Automatic validation (recognisers, back-translation, DTW-MJE, FID, embeddings)

### Takeaway
Sign language production (SLP) research scores generated signing against reference signing with DTW-based keypoint errors (DTW-MJE), FID-style feature distances, embedding similarity (SignCLIP) and back-translation (a recogniser or translator run on the output). These scores need no simultaneous recording, because DTW absorbs timing differences. Recent work (2025–2026, mostly preprints) shows that untuned DTW-MJE, FID and BLEU can mislead without baselines. Tuned DTW and back-translation likelihood correlate best with Deaf ratings.

### Cited Findings
- **Jiang, Leong, Moryossef, Sennrich, Ebling et al. 2025, "Meaningful Pose-Based Sign Language Evaluation" (arXiv preprint 2510.07453):** compares keypoint-distance metrics (nAPE, nDTW-MJE, tuned DTWpp), embedding metrics (SkeletonVAE, SignCLIP) and back-translation metrics on MediaPipe poses. Meta-evaluation uses sign retrieval (ASL Citizen, Sem-Lex, PopSign; mAP) and Spearman correlation with Deaf ratings for DSGS, LSF and LIS systems — [arXiv HTML](https://arxiv.org/html/2510.07453v1)
  - Tuned DTW reached about 55% retrieval mAP. In-domain SignCLIP reached about 91%, multilingual SignCLIP about 50% — [same](https://arxiv.org/html/2510.07453v1)
  - Tuned DTWpp correlated about 0.76 with human ratings, close to the inter-human 0.77. Untuned nAPE/nDTW correlated poorly or negatively — [same](https://arxiv.org/html/2510.07453v1)
  - Back-translation likelihood was the most consistent metric. SignCLIP worked for isolated signs but not sentences. Human inter-annotator agreement was modest (Fleiss κ ≈ 0.36) — [same](https://arxiv.org/html/2510.07453v1)
  - The open-source `pose-evaluation` library and human ratings were released — [same](https://arxiv.org/html/2510.07453v1)
- A 2023 gloss-free SLP paper found DTW-MJE inconsistent and questioned its reliability — [arXiv 2309.12179](https://arxiv.org/pdf/2309.12179)
- "Auditing the Evaluation of Sign Language Production with Content-Free Baselines" (2026) argues that DTW and back-translation scores lack reference floors and ceilings and proposes measured baselines (per listing/abstract) — [NeurIPS 2026 listing](https://neurips.cc/virtual/2026/175052)
- A 2026 diagnostic preprint argues that FID and BLEU can improve while the generator ignores the input text (per search summary; exact paper mapping not verified) — [arXiv 2606.01643](https://arxiv.org/html/2606.01643)
- BackTranslation2.0, a linguistically grounded BSL metric, is proposed in a June 2026 preprint, saying existing metrics align poorly with human judgement (per search summary; mapping not verified) — [arXiv 2606.28673](https://arxiv.org/abs/2606.28673)
- Neural Sign Actors (diffusion 3D SLP) is an example of SLP evaluated with these metrics — [arXiv 2312.02702](https://arxiv.org/pdf/2312.02702)
- **Recognisers on avatar data:** in NGT200, adding avatar (synthetic signer) data to training improved recognition nearly as much as human-signer data. Accuracy dropped for unseen signers — [NGT200, arXiv 2409.15284](https://arxiv.org/pdf/2409.15284). Generated poses used for pretraining improved LSFB/DiSPLaY recognition — [HandCraft, arXiv 2508.14345](https://arxiv.org/html/2508.14345v1)
- **ISL resources:** INCLUDE has 263 ISL word signs in 15 categories, 4,287 videos (4,292 after additions). The best model reached 94.5% on INCLUDE-50 and 85.6% on INCLUDE — [Zenodo](https://zenodo.org/records/4010759); [Hugging Face](https://huggingface.co/datasets/ai4bharat/INCLUDE). A MediaPipe-Holistic pose derivative covers 261 signs, CC BY-NC-SA 4.0 (non-commercial) — [IEEE DataPort](https://ieee-dataport.org/documents/silent-voice-mediapipe-holistic-landmark-tensors-261-indian-sign-language-words-derived). iSign is an ISL benchmark — [arXiv 2407.05404](https://arxiv.org/html/2407.05404)

### Inferences
- **Feasible automatic check without simultaneous video: retrieval / identification.** Extract the same pose representation (e.g., MediaPipe or RTMW keypoints, or angles) from the rendered avatar (or suit skeleton projected) and from separately recorded human videos of the target sign plus distractor signs. Ask whether the suit sign's nearest neighbour under tuned DTW (or a pose-based ISL classifier trained on INCLUDE) is the correct sign. Report the rank or top-k, and the margin to the nearest distractor. This mirrors the retrieval meta-evaluation of Jiang et al.
- A recogniser trained on human video meets a domain gap on rendered avatars (NGT200: unseen signers drop accuracy). A failure can mean "avatar looks different", not "wrong sign". Run the classifier on the suit skeleton converted to the same keypoint format, and on held-out human videos, to separate these.
- Absolute DTW-MJE numbers are not interpretable alone. Anchor them with (a) the distance between two repetitions by the same human signer (ceiling) and (b) the distance to a different sign (floor), as the content-free-baselines critique recommends.
- INCLUDE's non-commercial licence matters if SignSure is commercial.

### Gaps
- No study was found that runs an ISL recogniser on avatar-rendered signs and reports avatar vs. human-video accuracy.
- Saunders et al. (Progressive Transformers) metric definitions were not fetched. DTW-MJE/back-translation are described from the critiques above.
- The peer-review status of the 2026 preprints is not verified.

## 4. Natural variability between repetitions of the same sign

### Takeaway
Repetitions of one sign by one signer differ measurably in duration, path and velocity, and context shortens signs considerably. Perceptual studies rarely model this explicitly. Kinematic work quantifies it with ICC/CV and trial-consistency indices. Any comparison of separately recorded takes therefore needs (a) time normalisation and (b) a within-signer repeat-to-repeat baseline.

### Cited Findings
- Harbour et al. 2026 (bioRxiv preprint): three signers (Deaf, proficient, student) across repeated sessions. Most kinematic features (duration, path length, signing-space volume, mean and peak velocity) showed good-to-excellent ICCs, assessed with ICC and coefficient of variation — [Consistency of Sign Language Movement Expression](https://consensus.app/papers/details/w:76786776-5fbe-4a06-9e20-d151ea0f9f07/?utm_source=claude_code)
- Malaia et al. 2026 (LREC): 300 Hz mocap of 8 novices vs 6 proficient Deaf signers across 71 ÖGS verbs, analysed with linear mixed-effects models. Spatial consistency across trials (STI) was comparable between groups, while temporal structure (sample entropy, duration contrast) differed — [Displacement-Velocity Dissociation](https://consensus.app/papers/details/w:04f2e432-fc0e-4d8c-856b-c7adf4b01334/?utm_source=claude_code)
- Imai et al. 2026 (LREC): in an ASL STEM mocap dataset, dialogue signs were 24.6–44.6% shorter than isolated signs, with changes across repeated mentions — [How Pragmatics Shape Articulation](https://consensus.app/papers/details/w:9975d2ce-944d-4259-bd06-d56f3308c417/?utm_source=claude_code)
- SLP metrics use DTW alignment, and tuned DTW correlated about 0.76 with human ratings — [Jiang et al. 2025](https://arxiv.org/html/2510.07453v1)
- Delta testing uses a human signer baseline rather than an absolute standard — [cited in sign-lang@LREC 26040](https://www.sign-lang.uni-hamburg.de/lrec/pub/26040.pdf)

### Inferences
- For SignSure, a separately recorded suit take and video take are two *different performances*. Their difference = measurement error + performance variability. The fair test is whether the suit–video difference is no larger than the video–video difference between two repetitions recorded in the same way. That requires at least two (preferably 3–5) video repetitions per sign and, ideally, two suit repetitions. With these, an equivalence or non-inferiority test on "between-system distance minus within-system repeat distance" becomes possible, analogous to delta testing.
- Time-normalise first (DTW or SRVF/Fisher–Rao, which SignSure already has in `elastic.py`), then compare angle curves or summary features (range, peak, held-handshape angles). Summary features with good ICC (path length, signing volume, peak velocity, held handshape) are the most robust targets.
- Isolated, citation-form recordings should be compared with isolated recordings. Mixing in sentence-context signs inflates differences (24.6–44.6% duration change).

### Gaps
- No avatar evaluation study was found that explicitly modelled within-signer repetition variability.
- No published numbers for repeat-to-repeat joint-angle RMS of the same sign were found. This would need to be measured locally.

## 5. Accuracy of inertial suits and gloves against optical mocap (simultaneous vs. not)

### Takeaway
Every suit-vs-optical validation found recorded **both systems simultaneously**. They show moderate agreement for the arms (Rokoko Smartsuit Pro vs OptiTrack: r ≈ 0.70 shoulder, 0.77 elbow; Xsens vs Vicon absolute angle differences 0.7–14.5°). No independent validation of Rokoko Smartgloves finger accuracy was found; the published figures are vendor claims.

### Cited Findings
- Rokoko Smartsuit Pro vs OptiTrack (range of motion): Pearson r ≈ 0.70 (shoulder) and 0.77 (elbow). Bland–Altman judged the data comparable (per search snippet; the snippet wrongly gave r "in degrees") — [IYTE open access PDF](https://openaccess.iyte.edu.tr:443/bitstream/11147/11818/1/bio_143_04_044504.pdf)
- A second Smartsuit Pro study compared it with OptiTrack Flex-3, with data collected from both systems simultaneously (outcomes not retrieved) — [Istanbul University record](https://avesis.istanbul.edu.tr/yayin/b6335d1a-ef27-46a3-9eff-efe6700f667f/investigation-of-wearable-motion-capture-system-towards-biomechanical-modelling)
- Perception Neuron: may not replace optical systems for raw joint angles, but is sensitive enough to detect changes in joint angles — [Leicester repository](https://figshare.le.ac.uk/articles/journal_contribution/Validity_of_the_perception_neuron_inertial_motion_capture_system_for_upper_body_motion_analysis/10245029/1/files/18494483.pdf)
- Xsens vs Vicon: absolute joint angles differed by 0.7–14.5° (per snippet) — [PLOS ONE 10.1371/journal.pone.0262730](https://doi.org/10.1371/journal.pone.0262730); [PMC8782534](https://pmc.ncbi.nlm.nih.gov/articles/PMC8782534)
- Rokoko Smartgloves: IMU + EMF fusion, 7 sensors per glove. Vendor claims fingertip accuracy improved from 1.5 mm to 0.47 mm (method not stated) — [Rokoko product page](https://www.rokoko.com/en/smartgloves). A research paper that used the gloves repeats a vendor-reported ±1° rotational accuracy — [OPENTOUCH, arXiv 2512.16842](https://arxiv.org/pdf/2512.16842)
- A user review (2020, hosted by Rokoko, before the EMF update) is not a controlled validation — [Loacher Films review](https://rokoko.com/insights/review-loacher-films-tests-the-smartgloves). A trade article advises testing occlusion, calibration drift and retargeting with representative performances — [Digital Production 2020](https://digitalproduction.com/2020/09/22/smartgloves-rokoko.md)
- Clinically accessible smart gloves have been tested for reliability and validity of joint range of motion (other gloves, not Rokoko) — [PMC7956630](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7956630/)
- Optical systems remain the reference because of their validity and reliability — [Sensors 2024](https://www.mdpi.com/1424-8220/24/17/5833/htm)

### Inferences
- Joint-angle accuracy studies depend on simultaneous recording: accuracy of a *take* cannot be separated from performance variability otherwise. Without simultaneity, one can only show that the suit reproduces the *sign* within the range of natural variation (sections 1–4), not suit accuracy.
- A ±15° arm-angle margin is consistent in scale with the 0.7–14.5° Xsens–Vicon differences. Fingers have no independent benchmark, so SignSure's own simultaneous HaMeR/video comparison is among the few available checks for the glove.

### Gaps
- **No accuracy study was found that compares an inertial suit or glove with optical mocap or video recorded at a different time.** All studies found were simultaneous.
- No independent, peer-reviewed Rokoko Smartgloves finger-angle validation against optical or marker-based capture was found.
- No sign-language-specific accuracy study of an inertial suit was found.
