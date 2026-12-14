# Sign-language-specific similarity metrics and perceptual tolerances (can they justify a wider margin?)

Scope: (1) how sign language production (SLP) and signing-avatar work measures motion similarity, and (2) what is known about how much deviation in joint angle, location, handshape and timing signers tolerate. The aim is to judge whether a task-relevant margin or score could replace or sit beside SignSure's pre-registered ±15° (arm/trunk), 20° (fingers) and 90 ms (local timing) margins.

Search budget was about 15 web calls. The Consensus search failed (connection reset), and several primary PDFs (Mauk 2003, Tyrone & Mauk 2010, Harrison et al. 2004, Lu & Huenerfauth 2010) could not be read in full. Figures from those are marked as coming from abstracts or secondary descriptions.

## Q1. Metrics used in sign language production and avatar evaluation: how do they combine kinematic and perceptual similarity?

### Takeaway
SLP research scores generated motion with pose-distance metrics (DTW-MJE, nAPE), embedding metrics and back-translation (BLEU, chrF, likelihood). None of these has a perceptual tolerance in degrees. The most careful meta-evaluation (Jiang et al. 2025) checks metrics against human ratings by rank correlation, and finds that a tuned DTW distance over **hand keypoints only** tracks human judgments about as well as humans agree with each other. Avatar studies (Huenerfauth group, Kipp et al., Quandt et al.) rely on comprehension questions and Likert ratings from Deaf signers rather than on kinematic thresholds.

### Cited findings
- **DTW-MJE.** This is the mean joint error after dynamic-time-warping alignment of the pose sequences. Back-translation BLEU converts the generated poses to text with a separately trained sign-to-text model and scores that text against the reference. Pretrained back-translation models from earlier SLP work were often unavailable, so the authors of this paper retrained one, which weakens comparisons across papers. — [Teach Me Sign, arXiv 2507.10972](https://arxiv.org/pdf/2507.10972)
- **Metrics disagree.** One method beat its baselines on FGD (a Fréchet-distance metric) and BLEU-4 on PHOENIX14T but lagged NSLP-G on DTW-MJE. A gain on one metric does not imply a gain on another. — [arXiv 2309.12179](https://arxiv.org/pdf/2309.12179)
- **No standard metrics yet.** The SLRTP 2025 SLP Challenge uses BLEU-1 and DTW-MJE as its main scores, proposes a new "total distance" metric, and states that the lack of standardised metrics hampers comparison. — [arXiv 2508.06951](https://www.arxiv.org/pdf/2508.06951)
- **Recent dataset papers.** These report back-translated BLEU-n and ROUGE alongside DTW-MJE. — [SignVerse-2M, arXiv 2605.01720](https://arxiv.org/pdf/2605.01720)
- **Jiang et al. 2025, "Meaningful Pose-Based Sign Language Evaluation"** (Jiang, Leong, Moryossef, … Sennrich, Ebling). The paper compares keypoint-distance metrics (nAPE and nDTW from Ham2Pose, plus tuned DTWpp and nDTWpp), embedding metrics (SkeletonVAE, SignCLIP) and back-translation metrics (BLEU-4, chrF, BLEURT, likelihood). — [arXiv 2510.07453](https://arxiv.org/html/2510.07453v1)
  - **Hands only works best.** In the sign-retrieval meta-evaluation, using hand keypoints alone gave the best DTW results. The authors add that including non-manual features may still be desirable.
  - **Normalisation.** Poses are normalised with the shoulders as origin and shoulder width = 1.
  - **Correlation with human judgments (segment-level Spearman ρ, overall):**

    | Comparison | ρ |
    |---|---|
    | Inter-human agreement | 0.77 |
    | DTWpp | 0.76 |
    | nDTWpp | 0.43 |
    | Back-translation likelihood | 0.42 |
    | chrF | 0.42 |
    | BLEURT | 0.36 |
    | BLEU-4 | 0.21 |
    | Untuned nDTW (as reported, sign-flipped) | −0.10 |
    | Untuned nAPE (as reported, sign-flipped) | −0.41 |

    Results depend heavily on implementation details: normalisation, trimming, keypoint subset, missing values and length alignment.
  - **Sign retrieval (mAP).** Tuned DTW ≈ 53–55%, Ham2Pose nAPE 26%, SignCLIP fine-tuned on ASL 91%.
- **Huenerfauth group protocol.** Native ASL signers watch the animations, then answer comprehension questions and subjective Likert items. The group notes that ASL has no standard written form, so automatic string metrics cannot evaluate the output, and that screening for native signers and designing comprehension questions is hard. — [Kacorri, Lu & Huenerfauth 2013, TACCESS](https://huenerfauth.ist.rit.edu/pubs/kacorri-lu-huenerfauth-2013-taccess-preprint.pdf); [Lu & Huenerfauth 2010, NAACL SLPAT workshop](https://aclanthology.org/W10-1312.pdf)
- **Effect of a human-video baseline.** A 2013 TACCESS article examines whether showing a human video as an upper baseline changes Likert and comprehension responses. — [Kacorri, Lu & Huenerfauth 2013](https://terpconnect.umd.edu/~hernisa/pub/2013-taccess-kacorri-lu-huenerfauth.pdf)
- **Kipp et al. 2011 (ASSETS).** Focus groups (N=8) and an online survey; the survey size is reported as N≈317–330 depending on the source, and was mostly Deaf respondents. — [DFKI record](https://dfki.de/web/forschung/projekte-publikationen/publikation/5468)
- **Delta testing.** A companion IVA 2011 paper ("Sign Language Avatars: Animation and Comprehensibility") introduced delta testing: avatar comprehension is scored relative to a human signer. — [ASSETS 2011 programme](https://assets11.sigaccess.org/29.html); [Crossref record](https://api.crossref.org/works/10.1007%2F978-3-642-23974-8_13)
- **Quandt et al. 2022 (Frontiers in Psychology).** Survey of 191 ASL users. A motion-capture avatar was rated significantly more positively than a computer-synthesised avatar on all primary variables. Early ASL learners were the most sensitive to movement problems. — [Frontiers 10.3389/fpsyg.2022.730917](https://www.frontiersin.org/articles/10.3389/fpsyg.2022.730917)
- **"How Imperfect is Insufficient?" (CHI '20 extended abstract).** The authors report that it was difficult to identify which concrete avatar features strongly influence user perception. — [CHI EA '20](https://unpaywall.org/10.1145%2F3334480.3375222)
- **Kenyan Sign Language avatar study (sign-lang@LREC 2026, N=384 Deaf participants).** Reported a correlation of r=0.76 between joint-position precision and perceived clarity. This is from a search summary only; the full text was not read, and I could not confirm which LREC 2026 entry it is. — [sign-lang@LREC 26067](https://www.sign-lang.uni-hamburg.de/lrec/pub/26067.html) (unverified attribution)
- **SGNify (reconstructing signing avatars from video).** Naturalness ratings ranked real video highest, then SGNify, then other methods. Evaluation was by perceptual study, not by a fixed angle threshold. — [arXiv 2304.10482](https://arxiv.org/pdf/2304.10482)

### Inferences
- The field ties kinematic metrics to perception **by correlation** (Spearman ρ with ratings, or rank in retrieval), not through **tolerances**. No source gives "error below X° is imperceptible or still comprehensible." A metric that correlates with ratings ranks systems; it does not set a margin.
- The evidence for weighting the hands above the body (hands-only DTW works best) concerns **discriminating sign identity**. That points toward weighting hands and fingers *more*. Fingers are SignSure's weakest-measured part (finger RMS 8–20°, with all seven measures INCONCLUSIVE on sign 2), so a sign-relevance weighting would probably *lower* the score, not raise it.
- SLP metrics compare a generated output to a reference performance. SignSure compares two *measurements* of one performance. These are different questions: an SLP-style metric would answer "is the avatar's sign recognisable?", which is a legitimate claim, but a different one from instrument agreement.
- A defensible task-relevant score exists in principle: comprehension or recognition of the suit-driven avatar by Deaf ISL signers, scored against human video (delta testing), or recognition by an ISL recogniser. It needs new data from human participants or a trained model. It cannot be computed from existing angle RMS, and it would be a separate claim, not a relabelled margin.

### Gaps
- I found no SLP or avatar study that reports a numeric kinematic tolerance (degrees, cm or ms) below which signers judge motion equivalent or comprehensible.
- Full numbers from Lu & Huenerfauth 2010 and Kipp et al. 2011 could not be extracted (the PDF was not parseable and the paper was paywalled).
- I did not fetch Saunders et al. (Progressive Transformers, the origin of DTW-MJE) or Ham2Pose directly; they are described here through Jiang et al. 2025 and arXiv 2507.10972.

## Q2. Phonological parameters: how much deviation in handshape, location, movement, orientation or timing keeps a sign recognisable?

### Takeaway
Sign phonetics shows that signers produce large, systematic variation in location and handshape (undershoot, lowering) without changing sign identity. Categorical-perception studies show signers are **less** sensitive to within-category handshape variation and largely non-categorical for location. None of the sources I could read gives a tolerance in degrees of joint angle, so no published number translates into a wider SignSure margin.

### Cited findings
- **Mauk 2003 (dissertation, University of Texas at Austin).** When ASL signers signed faster, both handshapes and locations were undershot, and undershoot grew with signing speed, like vowel undershoot in speech. These are secondary descriptions; the full text was not read and no magnitudes are available here. — [UT repository](https://tdl-ir.tdl.org/handle/2152/762)
- **Tyrone & Mauk 2010, Journal of Phonetics 38(2):317–328.** Kinematic data from 5 Deaf ASL signers. Forehead signs (e.g. WONDER) were lowered for all signers, depending on production rate, phonetic context and position in the utterance. Lowered signs keep their identity. The magnitude in cm was not retrieved. — [dblp](https://dblp.org/rec/journals/jphonetics/TyroneM10.html); [PMC4489421](https://pmc.ncbi.nlm.nih.gov/articles/PMC4489421)
- **Russell, Wilkinson & Janzen 2011.** A corpus study testing whether sign lowering is a categorical process or articulatory undershoot of the kind Mauk 2003 suggested. — [draft PDF](https://home.cc.umanitoba.ca/~krussll/papers/Russell,%20Wilkinson,%20and%20Janzen%202011%20draft.pdf)
- **Handshape.** Emmorey, McCullough & Brentari 2003 found categorical perception for phonologically contrastive ASL handshapes in Deaf signers, but not in hearing non-signers.
- **Location.** McCullough, Brentari & Emmorey 2000 found no categorical perception for place of articulation (forehead vs chin). Overall, categorical-perception effects in sign are weaker than in speech, and Supalla & Newport (1975, as reported in Newport 1982) found none for either parameter. These are secondary summaries. — [PMC2639215](https://pmc.ncbi.nlm.nih.gov/articles/PMC2639215); [Best et al. 2010](https://lillomartin.linguistics.uconn.edu/wp-content/uploads/sites/1112/2016/11/Best_et_al_2010_APP_f.pdf)
- **Motion-capture corpus content.** ASL corpus work records handshape, hand location, palm orientation, eye gaze and joint angles, treating these as the parameters that matter. — [Huenerfauth & Lu 2010, LREC](https://huenerfauth.ist.rit.edu/pubs/huenerfauth-lu-2010-lrec.pdf)

### Inferences
- **Tolerance depends on the parameter, and is defined in sign space, not joint space.** Location variation is tolerated along a continuum (e.g. forehead→lower), while handshape is perceived more categorically. A per-joint-angle margin does not map one-to-one onto these parameters. The same hand location can be reached with different elbow and shoulder angles, so a wide elbow tolerance could be linguistically harmless. That argument would justify a **hand-position (location) metric**, not a wider *elbow-angle* margin.
- **Tolerance concerns between-token variation, not measurement error.** Phonetic variation tells us how different two *performances* can be and still count as the same sign. SignSure's claim is that two *instruments* agree on *one* performance. Importing linguistic tolerance into an instrument-agreement margin changes the question being asked: it becomes "is the suit good enough to preserve sign identity?" rather than "does the suit measure what the video measures?". It must be labelled as that different claim.
- Any perceptually or linguistically grounded margin would have to be **pre-registered in `equivalence_margins.json` before analysing new takes**, with its evidence cited. Adopting it after seeing that ±15° fails would be a post-hoc margin change, which the project rules forbid. With the evidence found here, no specific wider number (e.g. 20° or 25°) can be cited.

### Gaps
- No numeric magnitudes (cm of lowering, degrees of handshape undershoot) were retrievable from Mauk 2003 or Tyrone & Mauk 2010. These are the most promising sources for a location tolerance and should be read in full; Tyrone & Mauk report kinematic positions.
- I found no study of how many degrees of palm orientation or movement-path deviation flips a minimal pair, and no study of timing tolerance (ms) for sign recognition.
- Crasborn's work on phonetic variation (e.g. whispered or enhanced signing in Sign Language of the Netherlands, the Netherlands' sign language) was not reached within the search budget.

## Q3. Just-noticeable differences for arm posture, joint angles and motion timing, and perception studies of animation errors

### Takeaway
The available JNDs are either proprioceptive (one's own finger joint, about 1–3°) or concern limb-length changes in animation (a few percent when attended). They describe the *observer's* sensitivity under attentive, controlled conditions and are far **smaller** than ±15°. They do not justify a wider margin; if anything they say a 15° error in an isolated joint can be noticed.

### Cited findings
- **Finger joint angle (PIP joint).** JNDs were about 2.5–2.7°, roughly constant across reference angles. This is proprioceptive (own hand), not visual. — [Tan et al. 2007, ACM TAP](https://engineering.purdue.edu/~hongtan/pubs/PDFfiles/J27_Tan_etal_ACMTAP2007.pdf)
- **Finger joint position.** The discrimination threshold was about 1.05°, against matching errors of about 1.5–1.8°. — [Scientific Reports, PMC6281037](https://pmc.ncbi.nlm.nih.gov/articles/PMC6281037)
- **Perceived elbow angle.** Perceived elbow angle is biased outward: over-extended near extension and over-flexed near flexion. — [PMC4116392](https://pmc.ncbi.nlm.nih.gov/articles/PMC4116392/figure/F4)
- **Harrison, Rensink & van de Panne 2004 (ACM TOG), "Obscuring length changes during animated motion."** Five experiments on detecting limb-length changes in an animated articulated figure under varying attention. A search summary gives about 2.7% detection of arm-segment length change at 80% detection (PEST procedure) when attended; the paper's point is that much larger changes go unnoticed when attention is diverted. The full text was blocked (403), so the figure is unverified. — [Scilit record](https://scilit.com/publications/9d4475e83a6ddbceac2eb0c86a9c7c1f)

### Inferences
- Visual JNDs for the joint angles of an *observed* arm, measured with point-light figures or avatars, were not found. The proprioceptive JNDs above are the wrong modality, and they are much tighter than 15°.
- Animation-perception work shows that detection depends strongly on attention and task. A signer who watches for meaning attends to hands and face, so errors in trunk and shoulder angles are plausibly less noticed. That is a hypothesis, not a measured tolerance.

### Gaps
- I found no source for a visual JND of an observed arm's joint angles. Reitsma & Pollard 2003 (sensitivity to errors in ballistic motion) and the Hodgins, McDonnell and O'Sullivan line of animation-perception studies were not retrieved within budget.
- I found no timing JND for signing motion, so nothing tested against the 90 ms local-timing margin.

## Q4. Indian Sign Language-specific resources

### Takeaway
I found no Deaf-user comprehension or perceptual-tolerance study of an ISL avatar. The ISL resources found are synthetic (HamNoSys/SiGML) sign dictionaries.

### Cited findings
- **ISL synthetic animation dictionary (Goyal).** 1818 signs created with Sign Editor and converted to SiGML, with no reported Deaf-user comprehension evaluation. This is described in the related work of the Bangla IsharaKotha paper. — [arXiv 2511.16896](https://arxiv.org/html/2511.16896v1)
- **Comparable small-sample avatar studies:** Irish Sign Language (TU Dublin; 15 users answered comprehension questions and under-rated their own comprehension); German Sign Language (9 participants); Moroccan Sign Language (attitude predictors). — [arXiv 2508.05358](https://arxiv.org/pdf/2508.05358); [arXiv 2307.02103](https://arxiv.org/pdf/2307.02103)

### Inferences
- An ISL-specific perceptual margin would need SignSure's own study with Deaf ISL signers, for example delta testing of the suit-driven avatar against human video.

### Gaps
- ISLRTC and IIT-group ISL avatar evaluations were not found within budget.

## Q5. Would a weighted, parameter-level similarity be defensible, and how have others weighted joints?

### Takeaway
Weighting the hands above the trunk has empirical support for *sign discrimination* (hands-only DTW is best in Jiang et al. 2025). No source supports down-weighting the hands, or weighting chosen to raise agreement. A weighted composite is defensible only if the weights come from an external criterion (sign recognition or human ratings) and are fixed in advance. For SignSure it would probably lower scores, because the fingers and wrists are the least reliable measurements.

### Cited findings
- **Hands-only keypoints.** Hands-only selection gave the best DTW sign retrieval, the paper suggests adding non-manual features, and implementation choices change metric validity a great deal. — [Jiang et al. 2025](https://arxiv.org/html/2510.07453v1)
- **Hand-sensitive raters.** Early ASL learners were the most sensitive raters of movement problems, and movement quality matters to Deaf users. — [Quandt et al. 2022](https://www.frontiersin.org/articles/10.3389/fpsyg.2022.730917)

### Inferences
- A defensible weighting would come from data: for example, per-parameter weights derived from how much each parameter's error predicts recognition failure. No such published weights exist for ISL or for joint angles.
- Combining nine angles into a weighted mean score also hides failing angles. It conflicts with the pre-registered testing order (intersection–union per group), so it could only appear as a separately labelled, exploratory summary.
- **Bottom line for the "higher scores" goal.** The literature supports a *different, task-relevant claim*: hand-location or sign-recognisability agreement, or comprehension of the avatar by signers. It does not support a numerically wider angle margin. Any such claim must be pre-registered before new takes are analysed, and labelled as distinct from instrument agreement.

### Gaps
- I found no published joint-weighting scheme for sign motion that has been validated against perception, apart from keypoint subset selection.
