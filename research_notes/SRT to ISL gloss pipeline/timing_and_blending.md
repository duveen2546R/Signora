# Timing to subtitles and blending isolated mocap signs

Scope: (a) aligning an avatar's ISL output to an existing SRT cue timeline; (b) concatenating isolated
Rokoko/Mixamo FBX sign clips (60 fps) into fluent sequences in Unity WebGL. Numbers are cited inline;
anything without a source is in *Inferences* or *Gaps*. Research done 2026-12-01 with a limited
search budget (about 20 tool calls), so some leads are listed under Gaps rather than resolved.

## Subtitle segmentation and lag: regrouping SRT cues and how far signing may trail

### Takeaway
SRT cues are too short and split mid-sentence (about 2.6 s on average), so systems first merge cues
into sentences (about 7.3 s on average) and align at that level. Human interpreters trail speech by
about 2–4 s, and a fixed shift of about 3.5 s often but not always lines up subtitles with
interpreted sign. Even so, one-to-one sentence pairing fails when interpreters merge or condense
utterances.

### Cited Findings
- Matignon-LSF corpus (French government broadcasts with subtitles plus interpreted LSF): original
  subtitle cues average **2.56 s**. After regrouping them into sentences, following the BOBSL approach
  of Albanie et al. 2021, the average is **7.33 s**. Sign data is usually aligned at sentence level,
  which is why they regrouped. — [Halbout & Fabre, TALN/RECITAL 2025](https://aclanthology.org/2025.jeptalnrecital-recital.6.pdf)
- Same paper: in one worked example the interpreted LSF started **3.6 s** after the subtitle segment,
  and the two signed utterances lasted **4.64 s** against **3.9 s** spoken. Shifting the subtitle
  segment alone therefore cannot align the end. — [Halbout & Fabre 2025](https://aclanthology.org/2025.jeptalnrecital-recital.6.pdf)
- Same paper: a manual shift of **3.5 s** "could sometimes" align segment starts, but not always.
  Utterances run up to **50 s**. Interpreters wait for enough content because French utterances can
  open with low-information words. They also sometimes **merge three spoken utterances into two
  signed ones** to remove redundancy and catch up, which breaks one-to-one pairing. Their automatic
  aligner, based on Bull et al. 2021 (Transformer plus DTW), needs a prior on the mean offset. It
  was tuned on Mediapi-RGB with synthetic **0–3.5 s** timecode noise and was not yet good enough to
  evaluate quantitatively. — [Halbout & Fabre 2025](https://aclanthology.org/2025.jeptalnrecital-recital.6.pdf)
- Cokely (1986) found an inverse relationship between interpreter lag and errors: longer lag went
  with fewer errors, and forcing near-synchrony increases errors. — [The Effects of Lag Time on Interpreter Errors (CNLSE record)](https://cnlse.es/es/recursos/biblioteca/effects-lag-time-interpreter-errors)
- ASL interpreting processing time is **2–4 s** (Cokely 1986), in line with spoken-language
  interpreting at **2–5 s** (Timarová 2011). English to International Sign studies reported
  **10–16 s**. — [Comparing IS and NGT interpreting processing time (CNLSE record)](https://cnlse.es/es/recursos/biblioteca/comparing-is-and-ngt-interpreting-processing-time-a-case-study)
- Ofcom's best-practice guidance (UK) says signing should keep pace with the spoken language where
  possible. Audience research reports viewer frustration with the timing, clarity and visibility of
  signing. — [Ofcom Plain English Summary Best Practice Guidelines](https://www.ofcom.org.uk/__data/assets/pdf_file/0029/282809/Plain-English-Summary-Best-Practice-Guidelines.pdf); [Ofcom audience expectations report](https://www.ofcom.org.uk/__data/assets/pdf_file/0029/282764/Audience-expectations-of-access-services-across-TV-and-Video-on-Demand-services-report.pdf)
- India: the Ministry of Information and Broadcasting issued Accessibility Standards for TV in
  September 2019, covering captioning and ISL. A November 2021 draft revision followed, and OTT
  accessibility guidelines were finalised in February 2026, listing ISL interpretation by a
  certified interpreter among the accessibility features. — [MIB accessibility standards 11.09.2019](https://www.mib.gov.in/sites/default/files/2025-06/accessibility-standards-11.09.2019.pdf); [MIB OTT guidelines 2026](https://www.mib.gov.in/sites/default/files/2026-02/finalized-accessibility-guidelines-for-ott-platforms_0.pdf)

### Inferences
- Practical pipeline: (1) parse the SRT; (2) merge consecutive cues until sentence-final punctuation,
  or a clause boundary if the merged span is over about 10 s, keeping the union window
  `[first.start, last.end]`; (3) translate each unit to gloss; (4) schedule each unit to start at
  `unit.start + lag`, with lag around 1–3 s (for an avatar with pre-translated text there is no
  comprehension delay, so a lag smaller than a live interpreter's 2–4 s is defensible); (5) let a
  unit overrun into the following gap or the next unit's window, rather than force it to fit.
- Because the avatar knows the whole script in advance, as in the BOBSL pre-scripted news case,
  it can anticipate sentence ends and does not need the 3.5 s live-interpreting lag. Lag is a
  tuning parameter to test with Deaf viewers, not a constant to copy.
- Keep a running "debt" (how far the avatar is behind the cue clock) and repay it in gaps longer
  than about 1 s (silence, music) by shortening holds or idles. If the debt exceeds a cap (for
  example 4–5 s, the upper end of human lag), apply compression or dropping (next section).

### Gaps
- I did not find a Deaf-viewer study giving a *maximum tolerable* subtitle-to-sign lag for
  avatars. The 2–5 s range comes from human interpreting practice, not from viewer tolerance tests.
- I could not read the numeric clauses of the Indian 2019 TV standards or the 2026 OTT guidelines
  (the PDFs were scanned or unreadable through fetch). Check them for interpreter window size,
  synchronisation and caption timing rules.
- Ofcom's current numeric rule on signer size (an older review suggested at least about 1/6 of the
  picture) was not verified in the current Code.

## Signing rate vs speech rate, and how much time-scaling is acceptable

### Takeaway
Sign languages carry propositions at about the same rate as speech, using fewer but longer signs.
Isolated dictionary signs are slower than signs in running signing (ASL corpus: 1.28 s per sign in
human signing, against avatars' 1.62 s, which users preferred), so concatenated isolated signs will
overrun speech windows unless trimmed and transitions are short. Users tolerate avatar timing at or
slightly slower than human timing; strong speed-ups were rated worse.

### Cited Findings
- Bellugi & Fischer (1972): ASL and spoken English sentences with the same number of propositions
  take roughly the same time, while Signed English takes at least 50% longer. Cited second-hand. —
  [PMC2837852](https://pmc.ncbi.nlm.nih.gov/articles/PMC2837852)
- Signers change global rate mainly by changing articulation time. At higher signing rate, sign
  duration, number of pauses, pause duration and non-manual durations all decrease. These two
  findings come from search-result summaries; which listed URL holds each one is **unverified**, and
  the pages were not opened. — [Springer BF01067141](https://link.springer.com/article/10.1007/BF01067141) or [BF01067358](https://link.springer.com/article/10.1007/BF01067358); [JSLHR 42(3):568](https://pubs.asha.org/doi/abs/10.1044/jslhr.4203.568)
- Al-khazraji, Dingman & Huenerfauth (CHI 2020 LBW), ASL animation timing preferences:
  - **Sign duration**: average human sign length was **1.28 s**, measured on 30 signs from a corpus.
    Stimuli ranged from **0.41 to 6.48 s** (×¼ to ×4 of the default). Users preferred the default
    **1.62 s**, slightly slower than human.
  - **Transition time**: human mean **0.23 s**. Users preferred **0.25 s or 0.5 s** (no significant
    difference), over 0.125, 1.0 and 2.0 s.
  - **Pause duration**: human sentence-boundary pause about **229 ms**. 0.125, 0.25 and 0.5 s were
    equally preferred, and 1–2 s pauses were rated worse.
  - **Pause frequency**: humans pause at about **25%** of inter-sign gaps. Users preferred pausing
    after every sentence, which was **14%** of gaps in their stimuli.
  - The default commercial system (SSS) used **0.25 s** transitions and **0.5 s** sentence pauses.
  - Source: [Al-khazraji et al., CHI 2020](https://par.nsf.gov/servlets/purl/10170036)
- The same paper describes a gradient-boosting model that predicts a per-sign speed factor from
  linguistic context (for example slowing near sentence end), trained on ASL mocap. —
  [Al-khazraji et al., CHI 2020](https://par.nsf.gov/servlets/purl/10170036)
- Sign Stitching resamples each dictionary sign to a predicted per-gloss duration (linear
  interpolation). Users judged resampling less important than filtering: **37.5%** had no
  preference between resampled and normal sequences. — [Walsh, Saunders & Bowden, BMVC 2024](https://arxiv.org/html/2405.07663v2)

### Inferences
- With isolated mocap signs at roughly 1–1.6 s each plus 0.25 s transitions, an avatar produces
  about 0.6–0.8 signs/s. An English subtitle at a typical broadcast rate carries several words per
  second, so gloss reduction (dropping articles, copulas and auxiliaries, which ISL gloss already
  omits) is the main source of compression, more than playback speed.
- Uniform playback speed-up should stay modest. The ASL study's ×0.5 duration step (0.81 s per sign)
  was already outside the preferred band, so speed-ups beyond about 1.2–1.3× need testing with
  signers. This is an inference, not a measured threshold. Prefer trimming rest-pose lead-in and
  lead-out, shortening holds and shortening transitions toward the human 0.23 s before scaling
  sign cores.
- Priority for fitting an overlong unit: (1) trim onset and offset rest and holds; (2) shorten
  transitions to about 0.2 s; (3) borrow the gap before the next cue; (4) carry over into the next
  unit's window while the debt is under cap; (5) speed up sign cores by at most about 1.2×; (6) drop
  low-information glosses such as repeated pronouns, intensifiers and redundant temporal adverbs,
  mirroring interpreters' merging of redundant utterances (Halbout & Fabre); (7) summarise or
  fingerspell less.

### Gaps
- No ISL-specific signing-rate figures (signs/s) were found. No source confirmed the often-quoted
  ASL figures (about 2–2.5 signs/s against about 4–5 words/s). Treat them as unverified.
- No published threshold was found for the time-scale factor at which sign intelligibility drops.

## Transitions and co-articulation when concatenating isolated signs

### Takeaway
Plain concatenation looks robotic. What works: trim each clip's rest-pose start and end by
wrist-motion onset, insert a short velocity-matched interpolation (about 0.2–0.5 s), and low-pass
the stitched stream. Context-dependent transition durations (scaled by hand travel distance) did
not measurably improve comprehension over a constant duration, but signers preferred them.

### Cited Findings
- **Sign Stitching** (Walsh, Saunders & Bowden, Surrey, BMVC 2024):
  - Signs are stored as joint angles on a canonical skeleton, with the hip midpoint at the origin
    and the shoulders in a fixed plane.
  - **Cropping**: the dominant wrist's cumulative distance is tracked, and leading frames are removed
    until the movement exceeds a threshold α_crop. The trailing end is handled by reversing the
    frame order and repeating.
  - **Stitching**: the number of transition frames is the smallest that keeps velocity between the
    end velocity of sign A and the start velocity of sign B. Ties go to the value with the minimum
    velocity standard deviation. Gaps are filled by linear interpolation.
  - **Smoothing**: a 4th-order low-pass Butterworth per keypoint, with the cutoff **predicted per
    sentence** from a ground-truth search over **1–25 Hz**.
  - **User study**: **87.5%** preferred the stitched output to the Progressive Transformer baseline
    (the rest had no preference), and **100%** agreed the filter improved realism.
  - Numeric α_crop and velocity bounds are not in the main text.
  - Source: [arXiv 2405.07663](https://arxiv.org/html/2405.07663v2); [Surrey PDF](https://personalpages.surrey.ac.uk/r.bowden/publications/2024/WalshBMVA2024.pdf)
- **Portuguese SL dynamic transitions** (Lacerda, Nicolau & Coheur 2023):
  - Transition duration is linearly interpolated between **0.3 s and 1.1 s** according to the
    squared hand displacement between the last keyframe of sign A and the first keyframe of sign B,
    normalised 0–100% over the dictionary's closest and furthest sign pairs.
  - Signs within a composite utterance or negation use a fixed **0.2 s**.
  - Signs overlap slightly, with offset = 1.2 s − transition rather than 1.0 s.
  - With **11** native signers: comprehension was **81.56%** overall, and dynamic and constant
    transitions did not differ (t(10) = −1.379, p = 0.198). Naturalness was about **51%**
    (n.s., p = 0.432) and transition-speed optimality about **83%** (n.s.). Dynamic transitions
    helped composite utterances and negatives.
  - A second study tested **mouthing** with 20 *beginner* LGP signers (not the 11 native signers of
    the transitions study):
    - Comprehension was higher with mouthing (Wilcoxon Z = −2.029, p = 0.043; 70.94% overall).
    - Naturalness was higher with mouthing: **80.40 vs 76.10** (t(19) = −2.094, p = 0.050).
    - Mouthing was preferred in **45 of 60** trials (χ²(1, N = 60) = 15, p < 0.001).
  - Source: [arXiv 2307.06124](https://arxiv.org/pdf/2307.06124)
- Human ASL transitions average **0.23 s**, and users prefer 0.25–0.5 s in avatars. — [Al-khazraji et al. 2020](https://par.nsf.gov/servlets/purl/10170036)
- The Sign3D / IRISA group (Gibet, Naert, Larboulette) studied LSF mocap concatenation. They found
  that inter-sign transitions depend strongly on the neighbouring signs, and proposed several
  methods to compute transition duration from mocap. The numeric results were not retrieved. —
  [Naert, Larboulette & Gibet, UAHCI 2017](https://link.springer.com/10.1007/978-3-319-58703-5_5); [Sign3D project](https://www.sign-lang.uni-hamburg.de/lrec/project/sign3d.html)
- The LSF-ANIMAL mocap corpus was evaluated perceptually by **41** participants, including native
  signers, for intelligibility, accuracy and realism. — [LREC 2020](https://preview.aclanthology.org/moar-dois/2020.lrec-1.736.pdf)

### Inferences (implementation for SignSure)
- **Onset and offset trimming** can reuse the project's existing rule in
  `app/validation/multiview.py`: a sign window is sustained for at least 0.2 s above 10% of peak
  wrist speed, and 5% mistook pre-sign sway for signing. Apply it to both wrists (max of the two),
  then pad about 2–4 frames (33–67 ms at 60 fps) so the hold-to-move onset is not clipped. Store
  `onset_frame` and `offset_frame` per sign in the library at import time.
- **Transition**: duration T = clamp(0.2 + k·d, 0.2, 0.5) s, where d is the distance the
  wrist or knuckle-centre travels between the end pose of A and the start pose of B. This is the
  Portuguese scheme, narrowed toward the ASL-preferred 0.25–0.5 s. Use 0.2 s inside compounds.
  Blend joint rotations with quaternion slerp and ease-in-out timing, or better, a cubic Hermite
  spline using the end velocity of A and the start velocity of B (Sign Stitching's velocity-matching
  idea).
- **Unity**:
  - `Animator.CrossFadeInFixedTime(state, T)` gives a linear-weight crossfade. It is fine for
    0.2–0.3 s, but it crossfades two *moving* poses, so the hands can sag through the body between
    distant locations.
  - A Playables graph (`AnimationMixerPlayable` with two inputs, weights driven by script) allows
    custom easing and starting B at its trimmed onset time (`SetTime`). Either way, set each clip's
    start time to its onset frame.
  - These are standard Unity APIs; their docs pages were not fetched in this session.
- **Post-filter**: the stitched stream can be low-pass filtered offline (for example
  pre-baking a sentence in the backend). Sign Stitching's cutoffs were chosen in the 1–25 Hz range,
  and the project already uses a 6 Hz zero-lag Butterworth for video. For mocap playback a higher
  cutoff (about 8–12 Hz) is safer so handshape and contact detail survive. This is an inference;
  test it.
- **Inverse kinematics**: for long transitions (hands moving between distant locations), an IK
  pass in the blend (`OnAnimatorIK`, or Animation Rigging two-bone IK) can keep the wrist path
  straight and avoid body interpenetration. No study numbers were found specifically on IK
  transitions.

### Gaps
- Numeric α_crop and velocity bounds from Sign Stitching (supplementary material not read).
- Naert et al.'s measured LSF transition durations (paywalled chapter not read).
- No comparison of motion-graph transitions against interpolation for sign avatars was found in
  this session. No Paula (DePaul) or Signapse technical timing numbers were found.

## Non-manual features (facial expression, head) as overlay layers

### Takeaway
Non-manual features are where avatars lose most comprehension. Mouthing alone measurably improves
naturalness and preference. In Unity, non-manual features fit an additive or masked Animator layer
(head and face) over the manual base layer.

### Cited Findings
- Unity Animator layers: **Override** replaces lower layers for masked body parts, while
  **Additive** adds the layer's motion on top. Avatar Masks restrict a layer to body parts. For an
  additive layer, the animation must contain the same properties as the previous layers. —
  [Unity Manual: Animation Layers](https://docs.unity.com/en-us/engine/current/manual/animation-section/animation-mecanim/animation-animator-controller/animation-state-machines/animation-layers)
- Mouthing improved LGP avatar naturalness and was strongly preferred (see the previous section). —
  [Lacerda et al. 2023](https://arxiv.org/pdf/2307.06124)
- Sign Stitching predicts a discrete facial-expression token per gloss (NSVQ codebook) and resamples
  it to the sign's duration. Face and manual channels are therefore generated separately and fused
  in time. — [Walsh et al. 2024](https://arxiv.org/html/2405.07663v2)
- JASigning's lack of control over mouth shapes, prosody and transitions was named as the reason
  for lower sentence comprehension in the NGT healthcare study. — [Esselink et al. 2024, UAIS](https://www.hu.nl/onderzoek/publicaties/exploring-automatic-texttosign-translation-in-a-healthcare-setting)

### Inferences
- Structure in Unity:
  - **Layer 0**: manual clips (arms and hands, from mocap).
  - **Layer 1**: head and neck mask, Additive, carrying clauses such as a negation headshake or a
    yes/no question head tilt. Weight ramps over about 0.2 s and spans the whole clause, not one
    sign.
  - **Layer 2**: face blendshapes for brows and mouthing, driven per clause by the gloss parser's
    sentence type (wh-question: furrowed brows; yes/no question: raised brows).
  - Because the SignSure Rokoko captures do not track head, neck or face (per `CLAUDE.md`), these
    layers must be authored or procedurally generated.

### Gaps
- No ISL-specific study of non-manual timing (onset lead or lag relative to manual signs) was found.

## Evaluating avatar comprehensibility

### Takeaway
Isolated signs from avatars are recognised almost as well as human signs, but sentence
comprehension drops. The usual causes are transitions, prosody and non-manual features. Mocap
avatars are rated above synthesised ones. Users prefer humans, but task performance can match.

### Cited Findings
- NGT healthcare study (Esselink et al., UAIS 2024): individual signs from the avatar were recognised
  almost as often as from a human signer. Sentence comprehension and clarity were substantially
  lower, attributed to JASigning's mouth, prosody and transition control. Exact percentages not
  retrieved (403 and 502 on the full text). — [HU summary](https://www.hu.nl/onderzoek/publicaties/exploring-automatic-texttosign-translation-in-a-healthcare-setting); [DOI 10.1007/s10209-023-01042-6](https://link.springer.com/article/10.1007/s10209-023-01042-6)
- Quandt et al. 2022 (Frontiers in Psychology): a **motion-capture** ASL avatar was rated
  significantly more positively than a computer-synthesised avatar on all primary variables,
  including comprehension. — [Frontiers 10.3389/fpsyg.2022.730917](https://www.frontiersin.org/articles/10.3389/fpsyg.2022.730917)
- Deaf young adults preferred a human signer, but their mathematics performance was equal with
  human and avatar presenters (Hansen et al. 2018). From a search summary; the URL attribution is
  **unverified**. — [Gallaudet VL2 center paper (unverified)](https://vl2.gallaudet.edu/center-papers/596)
- Methods used in these studies:
  - Gloss-level comprehension questions: Lacerda 81.56% gloss recall with n = 11.
  - 1–5 Likert naturalness and speed scales.
  - Side-by-side preference (Al-khazraji).
  - Back-translation BLEU (Sign Stitching).
  - Sources: [Lacerda et al. 2023](https://arxiv.org/pdf/2307.06124); [Al-khazraji et al. 2020](https://par.nsf.gov/servlets/purl/10170036); [Walsh et al. 2024](https://arxiv.org/html/2405.07663v2)

### Inferences
- Factors that matter most, ranked by these sources: (1) transitions and prosody (pauses at
  sentence boundaries, sentence-final slowing); (2) mouthing and facial non-manual features;
  (3) sign speed close to or slightly below human speed; (4) mocap rather than synthesised motion.
- For SignSure, a small within-subject study with native ISL signers would answer the open tuning
  questions: lag (1, 2.5 or 4 s), transition rule (constant 0.25 s or distance-scaled), speed-up cap,
  and filter on or off. Score it with gloss recall and 1–5 naturalness.

### Gaps
- Exact Esselink percentages were not retrieved. No ISL avatar comprehension study was found in this
  session.
- A search summary reported an eye-tracking result (Kacorri et al. 2014): native signers fixate the
  face longer on human signers than on avatars. The source page was not identified or opened, so the
  claim is uncited.
- Unity API behaviour (`CrossFadeInFixedTime`, `AnimationMixerPlayable`, `SetTime`, IK hooks) in the
  Transitions section is from general knowledge and was not checked against the Unity docs in this
  session.
