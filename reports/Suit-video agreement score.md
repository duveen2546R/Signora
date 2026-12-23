# Suit–video agreement score

Added 2026-12-14. Descriptive. Nothing in `equivalence_margins.json`, the testing order or `decision` changes.

## Why

The single-take protocol gives an equivalence verdict per item (EQUIVALENT / NOT EQUIVALENT / INCONCLUSIVE). The verdict says whether a gap larger than the margin is ruled out. It does not say how close the suit and the video are. Readers asked for a number. The score restates the existing RMS results as a 0–100% agreement. It is not a new test.

## Definition (`backend/app/validation/similarity.py`)

For an item with bias-corrected RMS error `e`, RMS interval `[lo, hi]` and pre-registered margin `m`:

    S(e) = 100 · 2^-((e/m)²)        range = [S(hi), S(lo)]

- 100% means no difference, and **50% falls exactly at the margin**. This is a Gaussian keypoint-similarity curve, the same form as COCO's OKS for pose estimation, with its width fixed by the margin instead of chosen separately.
- S only goes down as `e` goes up, so `S(hi) > 50` ⇔ `hi < m` ⇔ the RMS claim is EQUIVALENT, and `S(lo) < 50` ⇔ NOT EQUIVALENT. The score cannot contradict the RMS decision (property test in `tests/test_similarity.py`).
- Inputs per group:
  - Arms & trunk: each angle's `rms_deg` / `rms_ci_deg` (15°). The group shows the mean score, the weakest angle, and a range in which every angle sits at its bound. That range is conservative and is not a confidence interval.
  - Timing: the Fisher–Rao weighted shift (90 ms).
  - Handshape: the HaMeR measures (20°), with pre-registered exclusions skipped.
- An item gets no score when the test judged the measurement unusable: too many failed Monte Carlo draws, a noise-dominated finger measure, or too few frames. A number there would claim a precision the test refused. When another check overrides the interval (the pose-model replicate check), the item carries a note and the decision takes precedence.

## Methods considered

- **Coefficient of multiple correlation (Ferrari et al. 2010)**: the standard waveform-similarity index for comparing joint-angle curves between systems (IMU vs. optical). Rejected as the headline because it becomes undefined or complex when an angle barely moves (trunk twist, wrists). It could be added later as a shape diagnostic for angles with a large range of motion.
- **Pearson r / cross-correlation**: blind to offsets; already reported (`pearson_r`).
- **ICC, Bland–Altman**: need many subjects or takes. Within one autocorrelated take (effective n ≈ 2–7) they are not meaningful.
- **Error mapped to similarity (OKS-style)**: works for every angle and inherits the bias correction and Monte Carlo interval. Chosen.

## Sign 2 (`validation/validationDataset/Two/results-position`, position offset rule: exploratory)

| Item | Agreement | Range | Decision |
|---|---|---|---|
| Left wrist deviation | 99% | 98–100 | EQUIVALENT |
| Left shoulder abduction | 99% | 98–100 | EQUIVALENT |
| Left elbow flexion | 96% | 94–100 | EQUIVALENT |
| Right shoulder abduction | 79% | 68–100 | EQUIVALENT |
| Right elbow flexion | 10% | 6–14 | NOT EQUIVALENT |
| **Arms & trunk** | **77%** | 73–83 | weakest: right elbow 10% |
| Timing | 49% | 27–80 | INCONCLUSIVE |
| Handshape (HaMeR, right hand) | 52% | 48–67 | weakest: pinky flexion 4% |

All 16 stored reports (After, Action, Two) score without error, and no angle's score disagrees with its RMS decision.

## How to word it

"Suit–video agreement for this take". It is agreement between two measurements of one performance. It is not suit accuracy, not generalisation to other takes, and not a judgement of whether the sign was performed correctly. A low score can come from the video, as with sign 2's right elbow, where the video elbow keypoint is offset from the joint centre. The confirmatory statement remains the pre-registered equivalence decision.
