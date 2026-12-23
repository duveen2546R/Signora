# Statistical framework for comparing a suit FBX and a video that were NOT recorded simultaneously

Scope: what can still be validated when the Rokoko suit take and the two-phone video take are
different performances of the same sign by the same signer. In that design every suit–video
difference mixes measurement error with genuine repetition-to-repetition (performance) variability.
Written 2026-12-15 for SignSure. The current pipeline (single-take TOST on bias-corrected RMS, ±15°,
nine angles, Monte Carlo error model) is described in `/Users/duveen/Projects/SignSure/CLAUDE.md`.

Notation used in the Inferences sections (a standard measurement-error decomposition, written here
for this design rather than quoted from a source). For an angle curve at normalised time t,
take i by system m (s = suit, v = video):
`y_mi(t) = θ(t) + β_m(t) + p_i(t) + e_mi(t)`. θ is the signer's typical performance, β_m is the
system's systematic bias, p_i is the performance deviation of take i (variance σ_p²), and e_mi is
measurement error (variance σ_es² or σ_ev²). In a simultaneous take, the suit and video share the
same p_i. In separate takes they do not.

## 1. How does the method-comparison literature handle measurements that are not of the same instance? Is unpaired method comparison possible, and what does it estimate?

### Takeaway
Classical agreement statistics (Bland–Altman limits of agreement, CCC, ICC for agreement) are
defined for paired measurements of the same true value. Replicates may be unpaired only when the
true value is constant across them. A repeated sign is a quantity that changes from one
performance to the next, so unpaired takes identify only (a) the systematic difference between
systems (the mean curve difference) and (b) each system's total within-system variance
(performance plus measurement). They do not identify per-performance agreement or each system's
own measurement error. That needs at least some simultaneous ("linked") takes.

### Cited Findings
- Bland and Altman's 2007 paper on multiple observations per individual separates two cases. In
  the first the true value does not change over the observation period, and the 1986 approach
  handles it. In the second the underlying quantity changes, and the 1999 work handles it. Equal
  replication is not required in the constant case but is required in the non-constant case —
  [Bland & Altman 2007 (York preprint)](https://www-users.york.ac.uk/%7Emb55/meas/bland2007.pdf); summarised via search excerpts because the PDF text could not be extracted.
- Treating repeated pairs from one subject as independent subjects makes the limits of agreement,
  and their confidence intervals, too narrow — [Bland & Altman 2007](https://www-users.york.ac.uk/%7Emb55/meas/bland2007.pdf).
- Averaging all observations on a subject gives limits for the mean of several measurements,
  which are too narrow for a single measurement — [Bland & Altman 2007](https://www-users.york.ac.uk/%7Emb55/meas/bland2007.pdf).
- The 1999 paper (Stat Methods Med Res 8:135–160) gives estimates for equal and for unequal
  numbers of replicates per method, and for replicated data collected in pairs where the
  underlying value changes. Its paired-replicate case requires pairing — [Bland & Altman 1999, course copy](https://www-users.york.ac.uk/%7emb55/msc/clinimet/week3/uogpap.pdf) (via search excerpt; full text not opened).
- Carstensen's book separates *exchangeable* replicates (replicates within an item may be
  reordered freely: no link between method A's k-th and method B's k-th measurement) from *linked*
  replicates (replicate k by both methods was taken under the same conditions). It builds
  random-effects models for each and warns against averaging replicates or treating replicates as
  items. It also covers repeatability, reproducibility, CCC, ICC, and the total deviation index as
  ratios of variance components, plus sample size for mean and variance parameters —
  [Carstensen 2010, *Comparing Clinical Measurement Methods*](https://consensus.app/papers/details/w:7a7b22e8-68f2-4ea0-8c2f-cf460c892fa8/?utm_source=claude_code); [McClish 2011 review](https://consensus.app/papers/details/w:bd240d61-d80f-4a3a-a35c-324fb0ff73e1/?utm_source=claude_code).
- The MethComp R package implements these models, including linked replicates and random-rater
  extensions — [Ekstrøm et al. 2024](https://consensus.app/papers/details/w:8a8ba987-2dbb-4ca2-ab3e-cfb3a9ca8ac2/?utm_source=claude_code).
- In Carstensen's account, CCC, ICC and similar indices are ratios of subsets of the variance
  components in the general model, not independent concepts — [McClish 2011 review](https://consensus.app/papers/details/w:bd240d61-d80f-4a3a-a35c-324fb0ff73e1/?utm_source=claude_code).
- A closely matching published design is Fogarty & Small (Ann. Appl. Stat. 2014, 8(4):2002–2026).
  It extends TOST to functional data with a nonparametric bootstrap, adds a Bayesian functional
  ANOVA with Gaussian processes, and applies both to comparing a new pulmonary-function device
  with spirometry. A later paper notes that the test addresses only the overall mean-function
  difference — [Fogarty & Small, arXiv 1407.5079](https://arxiv.org/pdf/1407.5079); [Project Euclid](https://projecteuclid.org/euclid.aoas/1419001733); [follow-up arXiv 1504.08164](https://arxiv.org/pdf/1504.08164).

### Inferences
- **What unpaired takes identify (derived from the model above).** For two curves taken from
  different performances and aligned in time, the expected squared difference is
  `E[(y_s − y_v)²] = (β_s − β_v)² + 2σ_p² + σ_es² + σ_ev²`.
  For two suit takes it is `2σ_p² + 2σ_es²`, and for two video takes `2σ_p² + 2σ_ev²`.
  Hence `E[D²_between] − ½(E[D²_suit,suit] + E[D²_video,video]) = (β_s − β_v)²`.
  The "between minus mean within" contrast is an unbiased estimate of the squared *systematic*
  difference, and it is the only agreement quantity unpaired data identify. This is the Bland–Altman
  "difference in means" plus "compare variances" result, applied to curves.
- σ_p, σ_es and σ_ev are not separately identifiable from unpaired takes: two observable variances
  (within-suit, within-video) against three unknowns. Simultaneous takes add a third equation,
  `Var(y_s − y_v | same performance) = σ_es² + σ_ev²`, which makes the system identifiable. This is
  Carstensen's linked-replicate structure, and it is related to Grubbs-type estimators (no source
  retrieved for Grubbs; see Gaps).
- **The current single-take RMS TOST does not transfer.** A suit–video RMS between different
  performances estimates `sqrt((β_s−β_v)² + 2σ_p² + σ_es² + σ_ev²)`, averaged over time. It is
  inflated by performance variability, so a ±15° RMS margin tuned for one performance would be
  failed by honest systems whenever the signer's own variation is large. It could also be passed
  only by chance, if a repetition happened to resemble the other take. It must not be reused with
  the same margin or wording.
- Bland–Altman limits of agreement for a *single new performance* cannot be estimated from
  unpaired takes, because the 1999/2007 changing-quantity methods need pairing.
- Signs act as Carstensen's "items" and repetitions as exchangeable replicates (separate takes) or
  linked replicates (simultaneous takes). With one signer, every variance component is
  signer-specific, and population claims are impossible.

### Gaps
- The exact variance formulas of Bland & Altman 1999 (§5) and 2007 could not be quoted: the PDFs
  could not be text-extracted in this session (no PDF tooling installed), so formulas here are
  derived, not quoted.
- I did not retrieve a source for Grubbs (1948) estimators or for Lin's CCC with replicates
  (Lin, Hedayat & Wu, Barnhart et al.), so their treatment of unpaired replicates is not cited.
- I found no paper that explicitly validates a motion-capture system against video using *only*
  non-simultaneous takes. Published cross-system kinematic validations record simultaneously.

## 2. Can one test that the suit–video difference is no larger than the signer's own repetition-to-repetition variability?

### Takeaway
Yes, as a distributional claim: suit takes and video takes are *indistinguishable within this
signer's natural variation*. The statistically sound route is an equivalence test with a
pre-specified margin. Candidates are TOST on per-angle mean differences (or on the mean-curve
difference, functional TOST), a curve-distance equivalence test (Dette et al. 2018), or a kernel
equivalence test of distributions (Liu & Gandy 2026). A failed difference test (SPM two-sample t,
permutation test) is not evidence of equivalence. spm1d provides two-sample tests on curves but
no built-in equivalence test.

### Cited Findings
- TOST rejects effects at least as large as a pre-specified smallest effect size of interest
  (SESOI). A non-significant difference test must not be read as absence of an effect —
  [Lakens 2017](https://consensus.app/papers/details/w:5c1ce7c6-9baf-44e4-9b80-a3f0a940c703/?utm_source=claude_code); [Lakens, Scheel & Isager 2018](https://consensus.app/papers/details/w:ada19435-8716-45b3-a4b9-69814105d10c/?utm_source=claude_code).
- Three-sided testing extends TOST to decide among meaningfully below, within, and above the
  margins without extra error-rate penalty — [Isager et al. 2026](https://consensus.app/papers/details/w:6a5bad60-a374-4baf-9792-a9afa90bb9ec/?utm_source=claude_code).
- Fogarty & Small give a functional TOST, bootstrap-calibrated, for comparing two devices' mean
  curves — [arXiv 1407.5079](https://arxiv.org/pdf/1407.5079).
- Dette, Möllenhoff, Volgushev & Bretz (JASA 2018) test `H0: d(m1,m2) ≥ ε` against
  `H1: d(m1,m2) < ε` for a distance between two curves, chiefly the maximum deviation, with a
  non-standard bootstrap for small samples. They argue earlier simultaneous-band tests are very
  conservative. A follow-up uses the L1 (area-between-curves) distance —
  [arXiv 1505.05266](https://ar5iv.arxiv.org/html/1505.05266); [L1 follow-up arXiv 2302.01121](https://arxiv.org/pdf/2302.01121).
- Liu & Gandy's kernel tests of equivalence (arXiv 2603.10886, March 2026) test whether two
  distributions differ by at least a pre-defined margin in MMD or kernel Stein discrepancy, with
  asymptotic or bootstrap critical values. They state that a failed goodness-of-fit test may
  reflect low power rather than equivalence. The abstract does not say whether the method applies
  to functional data — [Liu & Gandy 2026](https://arxiv.org/abs/2603.10886).
- SPM / spm1d computes a test-statistic continuum and sets thresholds from random field theory.
  Pataky describes "trajectory equivalence" as a valid null hypothesis but one that needs a 1D
  noise model. His 1D power paper speaks of searching for "non-rejectable hypotheses". None of the
  retrieved spm1d papers documents a formal margin-based equivalence test —
  [Pataky 2016 PeerJ ROI](https://peerj.com/articles/2652); [Pataky 2017 power](https://researchonline.ljmu.ac.uk/id/eprint/7610/1/Pataky2017-JournalOfBiomechanics-power.pdf); [Pataky nonparametric 2015](https://researchonline.ljmu.ac.uk/id/eprint/966/1/Pataky2015-nonparam.pdf).
- Markerless video adds variability. Simultaneously recorded OpenCap data had 6.6–22.0% higher
  inter-trial variability than marker-based data across four gait patterns. The authors recommend
  averaged rather than single waveforms and caution against variability-based metrics on markerless
  data — [Horsak et al. 2024](https://consensus.app/papers/details/w:6fdc6f3c-a130-494f-bdc9-f70dfe7eea84/?utm_source=claude_code).
- The *variability ratio* (inter-session over inter-trial variability) is a published template for
  "is the extra source of difference large relative to trial-to-trial variation". Kanko et al.
  found an average of 1.1 for markerless gait kinematics, i.e. sessions added about 10% to
  inter-trial variability — [Kanko et al. 2021](https://consensus.app/papers/details/w:515ce731-5037-4027-98a9-4db550ec6e49/?utm_source=claude_code).

### Inferences
- All items below are exploratory unless pre-registered in `equivalence_margins.json` before analysis.
- **Recommended primary claim (separate takes):** for each of the nine angles, the absolute
  systematic suit–video difference `|β_s − β_v|`, estimated from the mean curves of n_s suit and
  n_v video takes after pre-specified alignment, lies within a pre-registered margin. Test it with
  TOST on a per-take scalar (for example the RMS of the take's curve minus the pooled mean curve,
  or the mean angle over the sign window), or with Fogarty–Small or Dette-style curve TOST. The
  within-system spread enters only through the standard error, which is exactly what the design
  supports.
- **"Indistinguishability" claim, choice of reference distance.** Under the model in the
  preamble:
  - `E[D²_between] − ½(E[D²_ss] + E[D²_vv]) = (β_s−β_v)²`. This pooled-within contrast is exactly
    unbiased for the systematic difference and should be the **primary** estimand.
  - `E[D²_between] − E[D²_ss] = (β_s−β_v)² + (σ_ev² − σ_es²)`. This suit–suit reference is
    **conservative** by the video's excess noise. It charges video noise to the suit and can fail
    with zero bias, because SignSure's video noise is large (around 3 px keypoint noise, wrists
    around 10°). Report it as a stricter secondary contrast.
  - `E[D²_between] − E[D²_vv] = (β_s−β_v)² − (σ_ev² − σ_es²)`. This video–video reference is
    **lenient**, because video adds inter-trial variability even when recorded simultaneously
    (Horsak 2024). Do not use it as the reference.
  - The term `σ_ev² − σ_es²` can be estimated from bridge (simultaneous) takes or from the
    pipeline's existing Monte Carlo video-noise model. That allows the secondary contrast to be
    interpreted.
  A between/pooled-within ratio near 1 means the systems differ no more than the signer differs
  from themself. The ratio margin (for example ≤ 1.25, in
  the spirit of Kanko's variability ratio) must be fixed before analysis. Any value chosen now
  would be a provisional, exploratory margin.
- **Permutation tests of exchangeability** (shuffle system labels across takes, statistic = mean
  between-minus-within distance) are exact but test *difference*, so they can only refute
  indistinguishability. Their resolution is coarse. A pooled-within statistic is unchanged when
  all S and V labels are swapped, so each grouping is counted twice. That leaves C(6,3)/2 = 10
  distinct groupings for 3 suit + 3 video takes, so the smallest achievable p is 0.1: no 3+3
  design can reach 0.05. With 4+4 there are 35 groupings (p ≥ 0.029), and with 5+5 there are 126
  (p ≥ 0.008). The counts C(n,k) = 20/70/252 apply only to a signed, one-sided statistic. Inverting a permutation test with a
  margin (shift the video curves by ±margin and test), or using a kernel equivalence test with a
  margin, turns it into an equivalence statement.
- **Time registration must be pre-specified and applied identically** to every within-system and
  between-system pair. Separate takes have different tempo, and alignment absorbs genuine timing
  differences, so a warp that is more flexible between systems than within would bias the test
  toward equivalence. The repo's `app/validation/elastic.py` (one shared SRVF warp, ±0.25 s, slopes
  1/3–3) already provides such a rule. Timing itself becomes a performance property and is not
  testable as a measurement claim in unpaired takes.
- **Definition offsets:** the `pre_sign_hold` offset rule assumes suit and video see the same hold.
  With separate takes the holds are different postures, so a per-take hold offset removes some
  performance variance too. Either fix the offset from a simultaneous bridge take (see Q4) or
  report raw and offset-corrected results, with the offset version labelled exploratory.
- SPM two-sample t (spm1d) is useful descriptively, to show *where* in the sign the mean curves
  differ, but its non-significance must not be reported as equivalence.

### Gaps
- No retrieved source documents an equivalence (TOST) mode in spm1d. Whether recent spm1d versions
  added one was not verified.
- Liu & Gandy's applicability to curve data and small samples (n ≈ 5 per group) is unverified.
- No published, validated margin exists for "suit–video difference relative to sign-repetition
  variability". It would have to be chosen and pre-registered by the project.

## 3. What can test–retest reliability concepts (SEM, MDC, CMC, ICC) contribute?

### Takeaway
They supply the reference scale for "natural variation": within-system, between-repetition SEM or
inter-trial SD per angle, and the MDC that follows from it. They also offer a vocabulary
(inter-trial, inter-session, variability ratio) that matches the unpaired design. CMC and similar
waveform-similarity indices are confounded by range of motion, offset and time shift, so they
should be descriptive only, not decision statistics.

### Cited Findings
- The McGinley et al. 2009 systematic review (23 reports) found that most studies estimating gait
  kinematic error reported values (SD or SE) below 5°, except hip and knee rotation. Reliability was
  highest in sagittal hip and knee and lowest in the transverse plane — [McGinley et al.](https://consensus.app/papers/details/w:f2464bd3-f16e-4e5a-8682-8ecd14d8c52a/?utm_source=claude_code).
- A 2026 systematic review (34 studies, 762 participants) reports median inter-session SEM for
  overground marker-based joint kinematics of 2.4° sagittal, 1.9° frontal and 3.3° transverse. It
  provides SEM/MDC lookup tables explicitly as a benchmark for validating markerless systems —
  [Horsak et al. 2026](https://consensus.app/papers/details/w:f67b64c9-83e3-4c33-83d9-ffd16f9afa0d/?utm_source=claude_code).
- Kanko et al. used 3 sessions × 5 trials (8 participants) and reported inter-trial variability of
  2.5°, inter-session variability of 2.8° and a variability ratio of 1.1 for markerless gait
  angles — [Kanko et al. 2021](https://consensus.app/papers/details/w:515ce731-5037-4027-98a9-4db550ec6e49/?utm_source=claude_code).
- KinaTrax reliability used 9 subjects × 5 trials × 3 sessions, with ICC, SEM and MDC for scalars
  and the coefficient of multiple determination (CMD) for waveforms. Between-session CMD was
  0.969 sagittal, 0.554 frontal and 0.327 transverse — [Schoenwether et al. 2025](https://consensus.app/papers/details/w:8de3a1d2-563f-4c5c-af84-8728e6f445bd/?utm_source=claude_code).
- A study comparing Kinect with marker-based capture used RMSE, CMC and ICC(2,k) over two
  occasions. Cross-system CMC ranged from below 0.001 to 0.70, while within-system day-to-day CMC
  was much higher (hip sagittal 0.97). This illustrates cross-system versus test-retest
  comparison — [Ma et al. 2019](https://consensus.app/papers/details/w:78a1acb8-e0e0-4bda-beed-15f37309b043/?utm_source=claude_code).
- Simulation study: CMC and linear-fit-method coefficients are independent of range of motion, but
  CMC differs between joints because of curve shape, leading to misinterpretation. RMSD and mean
  absolute variability are sensitive to range of motion, amplitude variability, offset, time shift
  and curve shape. The authors recommend linear-fit coefficients combined with RMSD or MAV —
  [Di Marco et al. 2018](https://consensus.app/papers/details/w:839c230f-270f-480c-bae0-c76a820e5779/?utm_source=claude_code).
- Systematic reviews of markerless validity (against marker-based capture) report between-system
  differences from 0.2° to 28.6° depending on task, plane and joint, while most SEMs were below
  5° — [Yoma et al. 2025](https://consensus.app/papers/details/w:5c8a9199-9a61-4626-bba2-353bb3ef1d9b/?utm_source=claude_code); [Scataglini et al. 2024](https://consensus.app/papers/details/w:36c7ef2e-7baa-4d04-aa08-8c98187d7bdf/?utm_source=claude_code).

### Inferences
- Within-suit SEM per angle (from repeated suit takes) estimates `sqrt(σ_p² + σ_es²)`. It is the
  natural unit for the margin of the indistinguishability claim. A margin stated as "systematic
  difference ≤ 1 × within-suit SD" or "≤ suit MDC95 = 1.96·√2·SEM" ties the claim to natural
  variation. This anchoring is exploratory unless the multiplier is pre-registered.
- Do not use CMC (or the CCC, which `similarity.py` already rejected because it reads ~0 for angles
  that barely move) as a decision statistic. ISL angles often have small ranges, which is exactly
  where Di Marco et al. show CMC is unstable.
- The gait SEMs (2–3°) come from cyclic, highly practised walking with markers. Sign repetitions
  are likely more variable and must be measured, not borrowed.

### Gaps
- I found no published test–retest SEM for upper-limb joint angles during signing (ISL or other
  sign languages). The signer's own σ_p is unknown until measured.
- Ferrari et al. (2010) and Kadaba et al. (1989) on CMC were not retrieved directly. CMC claims
  here rest on Di Marco et al. 2018 and the studies that applied CMC.

## 4. How many repetitions per modality are needed, and how should repetitions be designed?

### Takeaway
At minimum use about 5 suit and 5 video takes per sign, interleaved and randomised, in one session,
with the same rest pose and holds. The strongest design adds a small number of simultaneous
suit+video takes (a "bridge"). Their paired differences estimate measurement error directly and
make performance variability identifiable. SignSure already has simultaneous takes (Hi, Three,
Two) that serve this role. Comparing variances between systems needs far more takes than comparing
means.

### Cited Findings
- Published cross-session reliability designs use about 5 trials per session and 3 sessions per
  participant — [Kanko et al. 2021](https://consensus.app/papers/details/w:515ce731-5037-4027-98a9-4db550ec6e49/?utm_source=claude_code); [Schoenwether et al. 2025](https://consensus.app/papers/details/w:8de3a1d2-563f-4c5c-af84-8728e6f445bd/?utm_source=claude_code).
- Horsak et al. compared inter-trial variability on *simultaneously* recorded systems, which keeps
  performance variability common to both and isolates the system's added variability —
  [Horsak et al. 2024](https://consensus.app/papers/details/w:6fdc6f3c-a130-494f-bdc9-f70dfe7eea84/?utm_source=claude_code).
- Carstensen's book has a dedicated chapter on sample size for mean and for variance parameters,
  and on repeated-measures designs, in method comparison — [Carstensen 2010](https://consensus.app/papers/details/w:7a7b22e8-68f2-4ea0-8c2f-cf460c892fa8/?utm_source=claude_code).
- Repo context: Hi, Three and Two in `validation/validation-results/` are synchronised suit + two-phone video
  takes of one performance, and the pipeline's Monte Carlo model already estimates video
  measurement noise — `/Users/duveen/Projects/SignSure/CLAUDE.md`.

### Inferences
- The calculations below are illustrative, with the assumptions stated.
- **Mean-difference TOST power (illustrative).** Suppose the per-take summary SD is σ ≈ 5° in each
  system and n_s = n_v = 5. Then SE = 5·√(2/5) ≈ 3.2° with about 8 df (t₀.₉₅ ≈ 1.86), so equivalence
  at ±15° needs `|bias| + 1.86·3.2 ≈ |bias| + 5.9° < 15°`, i.e. it passes a true bias up to roughly
  9°. With σ ≈ 8° the slack drops to about 5.6°. With 3+3 takes (SE ≈ 4.1°, df 4, t ≈ 2.13), only
  bias up to about 6° passes. The figures depend on the assumed σ, which must be measured first
  (pilot of the signer's repetitions).
- **Variance comparison is impractical at small n.** With 5 takes per system the variance ratio has
  4 and 4 df, and the 95% interval of an F ratio spans a factor of about 9.6 in each direction
  (F₀.₉₇₅(4,4) ≈ 9.60). Claims of equal within-system spread need tens of takes, so keep them
  descriptive.
- **Permutation resolution** (Q2): with the symmetric pooled-within statistic, 3+3 takes can
  never reach p < 0.05 (minimum p = 0.1). 4+4 is the bare minimum (p ≥ 0.029), and 5+5
  (p ≥ 0.008) leaves room for a margin-shifted test.
- **Design recommendations:**
  1. Interleave suit-only and video-only takes in a randomised order (S V V S V S …) within one
     session, so fatigue, learning and drift are not confounded with system.
  2. Use the same start/end holds (1–2 s), tempo cue (metronome) and camera set-up as the existing
     protocol (`docs/recording-checklist.md`).
  3. Add 2–3 **simultaneous bridge takes** per sign, suit worn while filmed. These give
     `σ_es² + σ_ev²` and the per-performance agreement that unpaired takes cannot. The separate
     takes then give `σ_p² + σ_e²` per system, so `σ_p²` follows by subtraction (variance
     components, Carstensen's linked versus exchangeable replicates). The existing single-take TOST
     remains the confirmatory agreement test on the bridge takes.
  4. If the "video" must come from a signer who never wears the suit (for example natural signing
     without the suit), add suit-free versus suit-worn video takes to measure the suit's effect on
     the movement itself. That effect is otherwise confounded with system bias.
  5. Pre-register in `equivalence_margins.json`, before analysis: summary statistic, alignment
     rule, reference (suit–suit), margin (degrees or multiple of within-suit SD), number of takes,
     and testing order.

### Gaps
- No published sample-size table exists for curve-level equivalence with n ≈ 5 per group from one
  signer. Simulation with the existing `single_take_simulation.py` machinery (extended with a
  performance-variability term) would be needed to confirm type I error and power.
- The signer's repetition variability σ_p for ISL signs is unknown, so the power figures above are
  illustrative only.

## 5. What exactly can and cannot be claimed?

### Takeaway
From separately recorded takes one can claim at most this: for this signer and this sign, the
suit's typical (mean) performance curve does not differ from the video's typical curve by more than
a pre-specified margin, and suit takes are indistinguishable from video takes within the signer's
natural repetition-to-repetition variation. One cannot claim that the suit measured any particular
performance accurately, cannot give limits of agreement for a single take, and cannot attribute
differences to measurement error versus performance.

### Cited Findings
- Bland–Altman limits of agreement for a changing quantity require paired replicates —
  [Bland & Altman 2007](https://www-users.york.ac.uk/%7Emb55/meas/bland2007.pdf).
- Equivalence tests support statements of absence of an effect larger than the SESOI, and only
  relative to that pre-specified bound — [Lakens 2017](https://consensus.app/papers/details/w:5c1ce7c6-9baf-44e4-9b80-a3f0a940c703/?utm_source=claude_code).
- The Fogarty & Small functional TOST addresses the overall mean-function difference, not regions
  or individual curves — [arXiv 1504.08164](https://arxiv.org/pdf/1504.08164).
- Project rules: a pass means agreement with the video reference for that take only, never
  "proven"; margins must be committed before analysing a take, otherwise results are exploratory —
  `/Users/duveen/Projects/SignSure/CLAUDE.md`.

### Inferences
- **Can claim (if pre-registered and passed):**
  - "Mean-curve equivalence": the systematic suit–video difference in each angle is within ±X°
    (TOST, n_s and n_v takes).
  - "Indistinguishability": suit–video distances exceed the pooled within-system (suit–suit and
    video–video) distances by no more than a pre-registered margin. Suit–suit alone is a stricter
    secondary reference. In plain words, the suit reproduces the sign within the signer's natural
    range of variation as seen by video.
  - With bridge takes: variance components (σ_p, σ_es, σ_ev). With the existing single-take TOST,
    per-performance agreement on those bridge takes only.
- **Cannot claim:**
  - "The suit measures this performance accurately" or any per-take accuracy, including the
    current RMS TOST wording, from unpaired takes.
  - Limits of agreement or a similarity score (`similarity.py`) for a single performance.
  - Generalisation to other signers or signs (n = 1 signer). The summary across signs stays
    descriptive, as the project already does.
  - Timing agreement as a measurement property, since tempo varies between takes.
  - That the suit does not alter the movement, unless suit-free video takes are included.
- **Exploratory labels:** any margin, ratio threshold, alignment rule or offset rule chosen after
  seeing separate-take data. Also any reuse of the ±15° single-take margin for unpaired
  comparisons, which was pre-registered for a different estimand.

### Gaps
- No published precedent was found for wording claims from non-simultaneous cross-system kinematic
  comparisons. The wording above is derived from the statistical structure, not quoted from a
  guideline.
