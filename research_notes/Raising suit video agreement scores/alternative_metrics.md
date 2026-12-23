# Alternative similarity / agreement metrics for suit vs. video joint-angle curves

Scope: one take, nine upper-body angles over a ~1–3 s sign window. Current score
S(e) = 100·2^-((e/m)²), where e is the bias-corrected RMS and m is 15° (50% at the margin).
The question was which metrics would give a higher score, and what they give up to get it.

Conventions in these notes:
- [SIM] marks an illustrative simulation of my own. It is not a published source. Its setup and formulas are at the end of the first section.
- [SIGN2] marks numbers read from `validation/validationDataset/Two/results-position/single_take_report.json`.

## What each candidate metric ignores, and how it moves the score for patterns (a)–(e)

### Takeaway
Every metric that scores sign 2's right elbow higher does so by ignoring one of two things:
- **Constant offset**: Pearson r, CMC after offset removal, the linear-fit R², centred cosine/Procrustes, and offset-removed RMS.
- **Timing**: DTW and SRVF.

Other metrics reward small ranges of motion or loose tolerances instead. Only two kinds actually down-weight noise rather than real error: a correctly anchored error map, and offset correction estimated *independently* (the pre-registered pre-sign-hold rule). On sign 2 the real lever is not the metric: the elbow offset differs between the hold and the sign, so it is pose-dependent.

### Cited findings
- **CMC (Kadaba 1989; Ferrari, Cutti & Cappello 2010).** The 2010 paper, *Gait & Posture* 31:540–542, reformulates CMC so it can compare waveforms recorded at the same time by different protocols. That removes between-cycle variability from the index. [cris.unibo.it record](https://cris.unibo.it/handle/11585/92576); [search summary](https://iris.unimore.it/handle/11380/1206159)
  - It is described as measuring overall waveform similarity under the combined effects of offset, correlation and gain. [Di Marco et al. 2018 summary](https://iris.uniroma1.it/retrieve/e383532e-b86b-15e8-e053-a505fe0a3de9/Di%20Marcoa_how-to-choose_2018.pdf) (PDF returned 403; claim from the search snippet)
- **CMC bands (Garofalo et al. 2009, cited by Di Marco 2018):** poor below 0.60; moderate 0.60–0.75; good 0.75–0.85; very good 0.85–0.95; excellent 0.95 or above. [Di Marco 2018 snippet](https://iris.uniroma1.it/retrieve/e383532e-b86b-15e8-e053-a505fe0a3de9/Di%20Marcoa_how-to-choose_2018.pdf)
- **Di Marco 2018 on robustness:**
  - CMC and the linear-fit coefficients are independent of range of motion.
  - CMC values differed between joints, which leads to misinterpretation.
  - Linear-fit coefficients "should not be adopted when time shift increases".
  - RMSD and mean absolute variability were sensitive to all the confounding factors tested.

  [Di Marco 2018 snippet](https://iris.uniroma1.it/retrieve/e383532e-b86b-15e8-e053-a505fe0a3de9/Di%20Marcoa_how-to-choose_2018.pdf)
- **Al-Amri et al. 2018** (Xsens MVN vs Vicon, *Sensors* 18:719):
  - Method: CMC per Ferrari, computed before (CMC1) and after (CMC2) removing each signal's whole-cycle mean.
  - The paper states that CMC "is not a real number" when range of motion is comparable to the offset. It was non-real for at least one participant in most frontal- and transverse-plane joints.
  - CMC2 was above 0.9 for all sagittal joints.
  - Linear-fit R²: above 0.8 sagittal; 0.4–0.8 frontal/transverse for squat and jump; about 0.1 for transverse and frontal ankle in walking.
  - The thresholds are internally inconsistent: the methods say "excellent above 0.75", while the results use 0.9. No source is given for the CMC/R² bands.
  - The Ferrari reference it cites is the 2010 *Med Biol Eng Comput* "Outwalk" paper, not the 2010 *Gait & Posture* CMC paper.

  [MDPI full text](https://www.mdpi.com/1424-8220/18/3/719)
- **Linear fit method (Iosa et al. 2014).** It regresses one curve on the other: a1 is the gain, a0 the offset, and R² equals Pearson r². The identical case is a1 = 1, a0 = 0, R² = 1. Di Marco treats a1 and a0 as interpretable only when R² > 0.5. [Iosa 2014, PMC4122015](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4122015/); [Di Marco snippet](https://iris.uniroma1.it/retrieve/e383532e-b86b-15e8-e053-a505fe0a3de9/Di%20Marcoa_how-to-choose_2018.pdf)
- **Lin's CCC (1989, *Biometrics* 45:255–268)** penalises correlation, location shift and scale shift together.
  - McBride (2005) bands: poor below 0.90; moderate 0.90–0.95; substantial 0.95–0.99; almost perfect above 0.99.
  - These bands come from secondary sources only. [MedCalc](https://www.medcalc.org/en/manual/concordance.php); [Wikipedia](https://www.wikipedia.org/wiki/Concordance_correlation_coefficient)
- **OKS (COCO).** OKS = Σ exp(−dᵢ²/(2s²κᵢ²)) / N.
  - κᵢ = 2σᵢ, where σᵢ is the human annotation SD. That gives similarity of about 0.88, 0.61 and 0.32 at 1, 2 and 3 σ.
  - AP@OKS .50 is called "loose" and .75 "strict"; median human OKS is about 0.91.
  - Elbow σ = 0.072 and wrist σ = 0.062 (scale-relative).

  [COCO keypoint eval](https://raw.githubusercontent.com/cocodataset/cocodataset.github.io/master/dataset/keypoints-eval.htm)
- **Published IMU-vs-optical values for the upper limb (Li et al. 2024 meta-analysis, *Wearable Technologies* 5:e11).**

  | Measure | Pooled values |
  |---|---|
  | Pearson r | elbow F/E 0.954; shoulder F/E 0.969; shoulder ab/ad 0.919; wrist F/E 0.974 |
  | Pearson r, complex tasks | shoulder ab/ad 0.774; elbow 0.910 |
  | ICC | shoulder F/E 0.935; elbow F/E 0.929 (one study, n = 10) |
  | Mean differences | wide CIs, e.g. elbow F/E +10.6° [−12.3, 33.5] (I² = 89%); shoulder IR/ER −11.0° (p = 0.005) |

  - RMSE was not pooled because reporting was inconsistent.
  - Per-study elbow RMSE ranged from 1.9° to 27.1°. Poitras et al. report shoulder 0.2–64.5°, elbow 0.2–30.6° and wrist 2.2–30°.
  - The meta-analysis set no RMSE cutoff. It cites "<5°" (Walmsley 2018) as achievable only with significant customisation.
  - Thresholds used: ICC excellent ≥ 0.90; r "very strong" above 0.8.

  [Li et al. 2024](https://www.cambridge.org/core/product/92EA831951DF80B7F9700715C573F267/core-reader)
  - **Point to cite:** pooled r of about 0.95 coexists with ±20–30° CIs on the mean difference. Correlation-type indices look "excellent" while offsets are large.
- **Robert-Lachaîne et al. 2017** (Xsens vs optical, whole body):
  - Error from the biomechanical-model definition was significantly larger than technological error.
  - RMSE averaged 2.8° in a long complex task and 1.2° in short movements, with technological error under 5°.
  - A 2020 follow-up reports RMSE under 5°, CMC above 0.9 and LoA under 10° for many joints and axes, with up to 10.5° on the longitudinal axis.

  [IRSST record](https://pharesst.irsst.qc.ca/etudes-primaires/139); [IRSST 2020](https://pharesst.irsst.qc.ca/etudes-primaires/261)
- **DTW** uses a pointwise distance, so it cannot handle serially correlated noise and struggles with amplitude differences. It can overfit, producing more complex warps than alternative registration methods. [arXiv 1601.02775](https://arxiv.org/pdf/1601.02775)
  - In one gait comparison, piecewise alignment beat time-normalisation, DTW and derivative DTW. [search summary, Queen's JAM](https://smithengineering.queensu.ca/mme/faculty/deluzio/jam/files/7127.pdf)
  - Elastic shape analysis (SRVF) treats horizontal (timing) variation as potentially meaningful rather than as nuisance. [arXiv 2409.13938](https://arxiv.org/pdf/2409.13938)
- **Functional limits of agreement (Røislien, Rennie & Skaaret 2012, *Gait & Posture* 36:495–499).** Bland–Altman limits are extended to whole curves using functional data analysis. The result is a band in degrees over time, not a single index. [citation via search](https://aminer.org/pub/55a4c65a65ceb7cb02d825d7/functional-limits-of-agreement-a-method-for-assessing-agreement-between-measurements-of)

### Inferences

**Metric-by-pattern matrix.** In the table:
- "↑" means the metric scores this pattern more leniently than RMS-vs-margin.
- "≈" means about the same.
- "↓" means harsher.
- "n/a" means undefined.

| Metric | (a) const. offset | (b) random noise | (c) local timing slip | (d) gain | (e) low-ROM angle | What it ignores |
|---|---|---|---|---|---|---|
| RMS → S (current) | penalised fully | penalised (bias-corrected) | penalised | penalised | absolute degrees, so lenient | nothing; the scale is fixed by the margin |
| Offset-removed RMS / CMC2 / centred cosine | **ignored** ↑↑ | ≈ | ≈ | penalised | ↑ | any constant error, estimated from the same samples |
| Pearson r, cross-correlation, LFM R² | **ignored** ↑↑ | ↓ for low ROM | partial (xcorr absorbs a global lag) | **ignored** ↑ | ↓↓ (noise dominates a small signal) | offset and gain |
| CMC with offset (Ferrari) | penalised but bounded (0.60 at 25°) | ≈ | ≈ | partly | n/a when offset is near ROM | relative, not absolute, error |
| Lin's CCC | penalised (0.51 at 25°) | ≈ | ≈ | penalised | ↓↓ | nothing, but it scales by variance, so low ROM is punished |
| nRMSE (RMS / ROM) | relative | relative | relative | relative | ↓↓ (91% for a 5° offset on a 6° ROM) | absolute size |
| DTW distance, SRVF elastic distance | ≈ | ↑ (warping fits noise) | **ignored** ↑↑ | SRVF partly | ≈ | timing (all of it, including real slips) |
| Fraction of frames within ±m ("PCK") | 0% for a 25° offset, harsher | ↑ (outliers count once) | ↑ | ↑ if inside m | ↑ | the size of errors beyond m and below m |
| OKS-type map with a wider κ | ↑ | ↑ | ↑ | ↑ | ≈ | nothing; it just rescales the tolerance |
| Procrustes / similarity-aligned positions | ↑ (removes rigid and scale offsets) | ≈ | ≈ | ↑ | ≈ | global pose, orientation and scale |

**Simulated values [SIM].** Elbow curve 60–100° plus a 15° 1.5 Hz component, 2 s at 60 fps.

| Case | RMS | S | Offset-removed S | Pearson r | CCC | CMC | CMC after offset removal | PCK at 15° |
|---|---|---|---|---|---|---|---|---|
| (a) 25° constant offset | 25° | 15% | 100% | 1.00 | 0.51 | 0.60 | 1.00 | 0% |
| (b) 10° white noise | 10.6° | 71% | | 0.88 | 0.87 | 0.93 | | 88% |
| (c) 100 ms delay | 9.8° | 74% | | 0.85 | | 0.92 | | 83% |
| (d) gain 0.7 | 5.5° | 91% | | 1.00 | 0.94 | 0.97 | | 100% |
| (e) trunk-twist-like, ±3° ROM, 5° offset + 2° noise | | 91% | | 0.67 | 0.21 | not real | 0.80 | |

Case (e) reproduces Al-Amri's "not a real number" finding.

**Sign 2 [SIGN2]. These numbers answer the question directly.**
- **Right elbow flexion, as reported** (pre-sign-hold offset rule applied):
  - RMS 27.6° [25.5, 30.3], so S = 10%.
  - Mean difference −24.7°.
  - Pearson r 0.952.
  - 87.6% of frames outside ±15°, so PCK@15 ≈ 12%.
  - The static (hold) offset was +14.0° [12.7, 16.3]. The raw curves, without the hold offset, have RMS 13.6° and mean −10.6°.
- **What alternative metrics would show for the elbow:**

  | Variant | Elbow score |
  |---|---|
  | Offset-removed RMS, from the reported curves | √(27.6² − 24.7²) = 12.3°, so S ≈ 63% |
  | Raw RMS, no offset rule | S ≈ 57% |
  | Raw curves, offset removed | 8.5°, so S ≈ 80% |
  | Pearson r | 0.95, "very strong" on the Li et al. scale |
  | CMC after offset removal | would likely read as "very good" |

- **Why removing the offset is not justified here.** The offset seen in the still hold (+14°) and the offset during the sign (−10.6° raw) differ by about 25° and have opposite sign. The video–suit elbow discrepancy therefore depends on pose. That fits the CLAUDE.md note that the elbow keypoint offset cannot be measured with a straight arm.
  - Removing the whole-window mean would hide an error that the independent estimate says is *not* constant.
  - This is the clearest case of "a more lenient number", not "a better measure".
- **Right shoulder abduction.** The pre-registered hold-offset rule already raises it: raw RMS 15.2° (S ≈ 49%) becomes 8.7° (S = 79%). Removing the whole-window offset instead would give about 93%. Removing an independently estimated offset is the legitimate version of this move.
- **Circularity.** Removing a mean estimated from the same samples that are then tested makes any constant error vanish by construction. That applies to CMC2, Pearson r, LFM R² and centred cosine. Offset removal is defensible only if:
  1. the offset is estimated independently (a still hold, or a calibration pose), and
  2. it is plausibly a *definition* difference, such as a skin keypoint vs. joint centre, or anatomical-frame conventions. Robert-Lachaîne's finding that model-definition error exceeds technological error supports the definition-difference interpretation in general.

  If the claim is "the suit's curve *shape* matches", an offset-free metric answers a different, weaker question. It should be labelled as shape agreement, not as agreement.
- **Down-weighting noise honestly.** Noise is legitimately down-weighted by the existing bias correction of the RMS and by better recording, not by changing the metric. PCK and DTW look kinder to noise only because they discard error magnitude or fit the noise.

**Formulas used in [SIM]**, for reproduction:
- Two curves Y (2×T).
- CMC (Ferrari form): CMC = √(1 − [Σ(Y − ȳ_t)²/(T(G−1))] / [Σ(Y − ȳ)²/(TG−1)]), with G = 2. It is NaN when the radicand is negative.
- CCC = 2·cov(a,b) / (var a + var b + (ā − b̄)²), using biased moments.
- S(e) = 100·2^-((e/15)²).
- PCK = % of frames with |a − b| ≤ 15°.

### Gaps
- I could not fetch the full text of Di Marco 2018 (PDF returned 403). Its numerical sensitivity results are known only from snippets.
- I did not fetch Kadaba 1989 or Røislien & Skare 2012, "Evaluating the properties of the CMC" (*J Biomech*). The latter's specific findings on CMC and range of motion are unverified.
- Al-Amri's numeric CMC1 vs CMC2 values are only in figures, so the size of the offset-removal lift is not quoted.
- I found no published IMU-vs-video study using DTW, SRVF or OKS as a headline agreement score for joint angles. Their typical published values are unknown.
- DTW, SRVF, Procrustes and cosine were reasoned about qualitatively, not simulated.

## Mapping function and anchor: how sensitive is the headline number?

### Takeaway
Any monotone map anchored at 50% equal to the margin keeps the score consistent with the EQUIVALENT / NOT EQUIVALENT decision. Within that family the sign-2 group mean moves only between about 71% and 80%. Moving the anchor to 2× the margin lifts the group to 90% and the elbow to 56%, but then a "56%" sits on a NOT EQUIVALENT angle. Aggregation (mean, geometric mean or minimum) moves the headline as much as the mapping does.

### Cited findings
- **COCO OKS anchors its Gaussian width to measured human annotation noise** (κ = 2σ). It does not anchor it to a tolerance. Interpretation comes from thresholds (0.50 "loose", 0.75 "strict") and averaging AP over thresholds 0.50–0.95, not from a single number. [COCO](https://raw.githubusercontent.com/cocodataset/cocodataset.github.io/master/dataset/keypoints-eval.htm)
- The CMC, CCC, ICC and r bands come from different authors and are mutually inconsistent:
  - CMC "excellent" ≥ 0.95 (Garofalo) vs. > 0.75 (Al-Amri methods).
  - CCC needs > 0.99 for "almost perfect".

  Sources: [Di Marco snippet](https://iris.uniroma1.it/retrieve/e383532e-b86b-15e8-e053-a505fe0a3de9/Di%20Marcoa_how-to-choose_2018.pdf); [MDPI Al-Amri](https://www.mdpi.com/1424-8220/18/3/719); [MedCalc](https://www.medcalc.org/en/manual/concordance.php)

### Inferences

**Sign 2 per-angle RMS values**, back-computed from the scores: left wrist 1.8°, left shoulder 1.8°, left elbow 3.6°, right shoulder 8.7°, right elbow 27.3°. They match the report's RMS to rounding.

**Group score under different maps [SIM, using these RMS values].** The five values in each row are in the angle order above.

| Map | Per-angle scores | Mean | Geometric mean | Minimum |
|---|---|---|---|---|
| 2^-((e/m)²), 50% at m (current) | 99 / 99 / 96 / 79 / 10 | **77** | 59 | 10 |
| exp(−e²/2m²), OKS form with s·κ = m (61% at m) | 99 / 99 / 97 / 84 / 19 | 80 | 69 | 19 |
| Linear 1 − e/(2m) (50% at m) | 94 / 94 / 88 / 71 / 9 | 71 | 55 | 9 |
| Logistic, 50% at m, slope m/5 | 99 / 99 / 98 / 89 / 2 | 77 | 42 | 2 |
| 2^-((e/2m)²), 50% at 2m | 100 / 100 / 99 / 94 / 56 | **90** | 88 | 56 |

**Single-angle anchors.**
- At e = m (15°) the score is 50%, 61% or 84% depending on the map.
- At e = 9°, which CLAUDE.md gives as the true RMS needed to pass at 3 px, the score is 70–94%.

**Conclusions.**
- The anchor matters far more than the curve shape. Changing the anchor or the κ is a cosmetic leniency unless it is tied to an external quantity, such as measured noise as in COCO, or a clinically meaningful tolerance.
- The current anchor ties 50% to the pre-registered margin. That is what makes the property test in `tests/test_similarity.py` (score > 50 ⇔ EQUIVALENT bound) possible.
- An OKS-faithful alternative would set the width from the measured noise (Monte Carlo SD), not from the margin. That would give a *different* quantity: agreement relative to measurement precision, not relative to the tolerance.
- **Aggregation is a hidden choice.** Mean (77) hides the failed elbow, the minimum (10) is the most honest worst case, and the geometric mean (59) sits between them. The existing report already shows the mean plus the weakest angle. Any change to aggregation should be pre-registered too.

### Gaps
- I found no published composite "similarity %" for kinematics that documents an anchoring convention, beyond OKS. Whether the motion-analysis literature has a standard anchor is unknown.

## Risks: metric shopping and pre-registration

### Takeaway
Choosing the metric after seeing sign 2's scores is a researcher degree of freedom. Picking among metrics that disagree mainly on offset handling can turn a 10% elbow into 60–100%. Any new headline metric must be fixed, or reported alongside the existing ones, before new takes are analysed. The equivalence decision stays primary.

### Cited findings
- Simmons, Nelson & Simonsohn (2011), *Psychological Science*: flexibility in data collection, analysis and reporting "dramatically increases actual false-positive rates" above the nominal 5%. Choosing among dependent variables is one of the four flexibilities they simulated. [PubMed 22006061](https://pubmed.ncbi.nlm.nih.gov/22006061/)
  - The often-quoted combined ~61% figure comes from a secondary APS write-up; I did not verify it in the paper. [APS](https://www.psychologicalscience.org/news/were-only-human/scientific-freedom-and-the-fountain-of-youth.html)
- The researcher-degrees-of-freedom concept applies beyond psychology. [Wikipedia](https://www.wikipedia.org/wiki/Researcher_degrees_of_freedom)
- Functional limits of agreement report the disagreement band in degrees over the whole curve rather than one index. It is an alternative to index shopping that shows where and when the systems disagree. [Røislien 2012 via search](https://aminer.org/pub/55a4c65a65ceb7cb02d825d7/functional-limits-of-agreement-a-method-for-assessing-agreement-between-measurements-of)
- Published IMU validations report several metrics side by side, so offset and shape are visible separately:
  - Al-Amri: CMC1, CMC2 and LFM a0/a1/R² together. [MDPI](https://www.mdpi.com/1424-8220/18/3/719)
  - IRSST 2020: RMSE, CMC and LoA together. [IRSST](https://pharesst.irsst.qc.ca/etudes-primaires/261)

### Inferences
- **Recommended honest reporting.** Keep S (RMS vs. margin, 50% at margin) as the headline. Beside it, report labelled diagnostics:
  - "shape agreement" (offset-removed RMS, or CMC2 for angles with enough range of motion);
  - "offset" (mean difference and hold offset);
  - "gain" (LFM a1);
  - "timing" (the existing Fisher–Rao shift).

  This reproduces the published IMU-validation practice and tells readers *why* the elbow fails: constant-plus-pose-dependent offset, r = 0.95. It does this without relabelling the failure as a pass.
- **Pre-registration.** If an offset-free "shape" score, a different anchor or a different aggregation is to become a claim, commit it to `equivalence_margins.json` (or a sibling file) before the next take. Sign 2, After and Action would be exploratory under it, as with the knuckle-centre and testing-order changes.
- **What would legitimately raise the elbow score:**
  1. an independently measured, pose-dependent keypoint-to-joint-centre correction (for example, a slow elbow bend in the protocol, as CLAUDE.md already recommends);
  2. a better video elbow estimate.

  Both change the measurement, not the metric.

### Gaps
- I did not obtain the exact false-positive numbers from the Simmons paper's Table 1 (the PDF mirror required a login).
- I found no study that quantifies how often metric choice flips IMU-vs-optical validity conclusions.
