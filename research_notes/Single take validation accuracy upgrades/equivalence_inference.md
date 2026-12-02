# Equivalence inference for one autocorrelated take: evaluation of the current rule and candidate upgrades

Scope and method notes (2026-11-10).
- Read first, not re-derived: the six existing reports and their notes (`reports/Single take equivalence *.md`, `Improving…`, `Software only…`, `Fisher-Rao…`). Items already settled there (HAC/block-bootstrap failure, JCGM 101/106 framing, fixed-sequence vs graphical procedures, TDI/CP/CCC scope, COSMIN/GRRAS) are only referenced.
- Code read: `backend/app/validation/conditional_equivalence.py` (`_rms_bounds`, `conditional_tost`, `scalar_bound_tost`, `replicate_scalar_tost`, `sequential_decision`, `evaluate_conditional`: `draws=1000`, `calibration_refits=50`, camera pool recycled by `index % len(pool)`), `equivalence_margins.json`, `tools/simulate_conditional_equivalence.py` (default `--draws 200`).
- Web search was rate-limited mid-session and Consensus returns 3 results per query, so several primary papers were confirmed only at abstract/record level. Anything marked **[background, not verified this session]** is a lead, not a cited fact.
- **Own toy simulation** (labelled "toy" throughout): a linear-Gaussian surrogate of the RMS claim, NOT the SignSure pipeline. 240 frames at 60 fps; noise = AR(1) (phi 0.8) then 6 Hz zero-lag Butterworth, scaled to a stated per-frame SD; the pre-sign offset is the mean of the same noise over a 1 s hold, subtracted from the sign window (so the offset error is a constant-in-time error component, SD about 2.2° when the per-frame SD is 5°); 10,000–20,000 simulated takes per row, bootstrap bank of 2,000–4,000 draws shared within a run (so between-run scatter is somewhat larger than the binomial Monte Carlo SE of about 0.2 percentage points at 5%). Code is reproduced at the end of the first section. Every toy number must be re-checked in `single_take_simulation.py` before it is relied on.

## 0. Overall evaluation of the current estimator and ranked upgrades (the objective)

### Takeaway
The current RMS rule is close to the best simple rule available: in a linear-Gaussian toy it sits at the nominal 5% for the least-favourable error shape (a constant-like offset) and is conservative for oscillating or local errors, and every "less conservative" variant tried (subtracting the noise mean square, a Dette-type boundary bootstrap with the observed shape) broke the 5% limit at that least-favourable shape. The realistic gains are therefore not a new RMS estimator but (i) a valid, much less conservative whole-curve test, (ii) Monte Carlo precision and calibration-refit count, (iii) a longer or two-sided hold for the offset, (iv) certifying the test with far more simulated takes at least-favourable and misspecified scenarios, and (v) reshaping the replicate gate and the multiplicity graph.

### Cited Findings
- Testing H0: d(m1, m2) ≥ ε against H1: d < ε for a distance between two curves, with a bootstrap in which "data have to be generated under the null hypothesis, which implicitly defines a manifold for the parameter vector", is the published route to equivalence of curves; the authors report it "substantially improve[s] currently available approaches with respect to power and approximation of the nominal level". — [Dette, Möllenhoff, Volgushev & Bretz 2018, JASA](https://consensus.app/papers/details/f83099d7c8f550cda0003df23981e57b/?utm_source=claude_code); [arXiv 1505.05266](https://arxiv.org/abs/1505.05266)
- The closest regulatory analogue of "an equivalence decision on the mean squared difference between two noisy curves" is the dissolution similarity factor f2 (a monotone function of the mean squared difference over time points). There, the naive estimate and the BCa bootstrap interval "are unable to control the type I error rate"; the plain bootstrap interval controls it but is conservative; a bootstrap bias-corrected interval was proposed as a compromise. — [Liu, Cai, Shen & Tsong, J Biopharm Stat 34(1):78–89](https://informahealthcare.com/doi/abs/10.1080/10543406.2023.2171429); independent simulation with the same BCa finding and "low power" for expected-f2 estimators: [Xu et al., bootstrap f2 estimators and intervals](https://www.simulations-plus.com/resource/estimators-and-confidence-intervals-of-f-2-using-bootstrap-methodology-for-the-comparison-of-dissolution-profiles/)
- A bias-corrected f2 (mean squared difference minus the variance terms) goes back to Shah, Tsong, Sathe & Liu (1998) and is implemented, with a "variance- and bias-corrected" variant, in current software. — [bootf2 vignette](https://cran.nics.utk.edu/cran/web/packages/bootf2/vignettes/bootf2.html)
- With the f2 statistic "the type I error cannot be controlled"; the EDNE test (Euclidean Distance between the Non-standardized Expected values) tests whether "the quadratic mean of the differences" between two mean profiles is significantly below the margin and is asymptotically valid under a multivariate CLT. — [EDNE.EQ documentation, citing Hoffelder, Gössl & Wellek 2015, J Biopharm Stat 25:417–437](https://rdrr.io/cran/EDNE.EQ/man/EDNE.EQ.dissolution.profiles.html)
- For functional equivalence over a whole domain, pointwise TOSTs need no multiplicity compensation: "the lack of compensation in the significance level of the individual tests … follows immediately from the theory of Intersection-Union Tests". — [Fogarty & Small 2014, Ann Appl Stat 8:2002–2026](https://projecteuclid.org/euclid.aoas/1419001733); restated in [Dette & Kokot, arXiv 2004.12364](https://arxiv.org/pdf/2004.12364)

### Inferences
**What the current RMS rule actually does (algebra, own derivation).** Write the bias-corrected curve as c = d + e (d = true difference, e = zero-mean measurement error), S = mean(c²), σ̄² = E mean(e²). Then E[S] = θ² + σ̄² with θ = RMS(d). The code's upper bound is U² = S − q_α(F), F = draw_square − mean(draw_square) = 2·mean(c·e*) + (mean(e*²) − σ̄²). Hence U² = [2S − q_α(draw_square)] + σ̄²_boot: the basic-bootstrap upper bound **plus** the bootstrap noise mean square. The lower bound `2·square − q_{1−α}(draw_square)` is the plain basic-bootstrap bound (noise removed). So the docstring's description ("the upper bound keeps the noise inflation") is exact.

**Why that inflation is needed, not optional (toy).** The width term is not pivotal: sd(F) ≈ 2·|c|-weighted noise, so when noise happens to shrink the observed curve the bound also narrows. At the least-favourable shape this anti-conservative effect almost exactly consumes the σ̄² cushion:

| Toy, correct noise model | per-frame SD 5° (≈3 px) | 7.4° (≈4.5 px) | 2.5° |
|---|---|---|---|
| A = current rule, P(pass) at true RMS 15°, constant / leading-eigenvector shape | 0.051–0.058 | 0.045–0.050 | 0.047–0.049 |
| A, sine / 3-cycle sine / narrow bump at 15° | 0.008 / 0.005 / 0.014 | 0.002 / 0.002 / 0.004 | 0.018 / 0.024 / 0.029 |
| B = debiased `S − σ̄² − q_α(F)`, constant-like shapes at 15° | 0.10–0.11 | 0.14 | — |
| C = boundary bootstrap (observed shape scaled to RMS 15, debiased), constant-like at 15° | 0.073–0.076 | 0.094–0.095 | 0.047–0.049 |
| C, sine at 15° | 0.055 | 0.054 | 0.043 |
| L = exact test at the known least-favourable shape, sine at 13° (power) | 0.03 (A: 0.24) | 0.009 (A: 0.04) | — |

Reading: (1) A is at nominal size where it matters and is **not** "conservative by the noise mean square"; the project's own 100-take boundary runs (4% and 5% at 3 px) agree. (2) Naive debiasing (B) is invalid (10–14%). (3) A Dette-type boundary bootstrap (C) is valid for oscillating shapes and at low noise but reaches 7–9.5% for constant-like shapes at 3–4.5 px, because the plug-in shape is itself noisy with n = 1. (4) The exact least-favourable-shape test (L) is valid but never more powerful than A. This mirrors the f2 literature above (BCa/naive bias-corrected fail type I; the plain bootstrap is safe but conservative).

**Where A is conservative and what that costs (toy power at 3 px-equivalent).** Constant shape: P(pass) 0.89 at 8°, 0.66 at 10°, 0.35–0.50 at 11–12° (matches the project's "pass needs ≤ ~9°"). Sine shape: 0.95 at 10°, 0.55 at 12°, 0.24 at 13°; a size-5% shape-adaptive test would give about 0.81 at 12° and 0.53 at 13°. So the theoretical head-room is only for non-constant error shapes, and only if a shape-adaptive rule can be made valid at the least-favourable shape — not shown here.

**Sensitivity to a wrong noise model (toy, at the least-favourable shape, true RMS 15°).** Analyst SD = 0.7 × truth: A passes 10–11% (C 12%). Analyst SD = 1.3 × truth (what a 95% upper-bound noise model does): A 2.7–3.3%. The earlier statement that under-modelled noise "mostly costs power on the RMS claim" does not hold for constant-like errors in the toy: the 95% upper-bound noise model and worst-case TTA rule are what protect the size, and motion-time noise that the hold cannot see is a validity issue for the RMS claim too.

**Keep (sound):** conditional-on-the-take estimand; parametric bootstrap through the whole chain including calibration refits and per-draw offset re-estimation; Monte Carlo bias removal before squaring; noise mean square kept in the upper bound; upper-bound noise model (95% bound, worst case with TTA); RMS as primary and the mean claim as descriptive only; TOST-as-interval decision with a three-way outcome; intersection–union within a group and fixed-sequence across groups; pre-sign-hold offset with raw RMS always reported; exploratory status of everything changed after After/Action were seen.

**Ranked upgrades (expected gain in correctness/power ÷ effort).** All are confirmatory only for takes analysed after a dated commit.

| Rank | Change | Gain | Effort | Evidence / risk |
|---|---|---|---|---|
| 1 | Certify the test: ≥ 2,000 (ideally 5,000–10,000) simulated takes per boundary scenario, with least-favourable shapes (constant from onset, ramp/drift, leading principal component of the Monte Carlo draws), several motions and camera geometries, and misspecification rows (motion noise ×1.5–2, heavy tails, wrong AR, focal bias, lag error) | Correctness: today's 100-take rows cannot distinguish 5% from 10% | Compute only (days of background jobs; a linear-Gaussian surrogate makes the shape/misspecification sweep cheap) | Section 6 |
| 2 | Monte Carlo precision: report the Monte Carlo SE of each bound (bootstrap of draws clustered by camera refit); raise `calibration_refits` from 50 to ≥ 200–400 or stop recycling; make "within 2 MCSE of the margin" trigger more draws (pre-registered) | Correctness and repeatability of near-margin verdicts (After right elbow 14.4°, Action shoulder 14.8°) | Hours | Section 6; formula-based |
| 3 | Whole-curve claim: replace the simultaneous studentised-maximum band by the pointwise (1 − 2α) band (intersection–union over time) | Large, free power for a secondary claim: toy pass rate with no true error at 2.5° noise 0.34 → 0.99, false pass at a curve touching 15° ≤ 0.3% | Minutes of code | Fogarty & Small 2014; Section 2 |
| 4 | Offset precision: 2–3 s hold, and/or average of pre- and post-sign holds with the pre–post difference reported as a drift diagnostic | Shrinks the constant-direction error that sets the bound's width at the least-favourable shape (toy: offset error SD ≈ 2.2° vs ≈ 1° for the sign-window mean) | Protocol + small code | Section 5; needs simulator confirmation |
| 5 | Replicate gate: keep as a reported diagnostic, remove from the decision (or fold replicate spread into the single noise model, which already takes the worst case with TTA) after quantifying its power cost in the simulator | Power only; no type I change | Hours + simulation | Section 6/7 |
| 6 | Multiplicity: graphical/fallback procedure instead of strict fixed sequence (already analysed in `research_notes/Improving single take equivalence/statistical_design.md`) | Power after an early failure | Hours + simulation | Section 7 |
| 7 | Report set: raw RMS, offset, offset-corrected RMS, mean-removed SD, max |diff|, % frames outside margin, ROM error, linear-fit gain, functional LoA; explicit "upper bound on combined disagreement" wording | Honest uncertainty, reviewer acceptance | Hours | Section 4 |
| 8 | Research item, not ready: shape-adaptive boundary bootstrap or double-bootstrap (prepivoting) calibration of the RMS rule | Up to +25–30 points of power for oscillating errors near 12–13° in the toy | Days + full simulation | Invalid at the constant-like shape in the toy at ≥ 3 px; do not adopt without proof of size ≤ 5% |
| — | Not recommended: debiasing the upper bound by the noise mean square; BCa; flat-prior Bayesian posterior for the RMS; Dette–Kokot sup-norm tests (need many curves) | — | — | Sections 1–3 |

**Toy code (reproducible core).**
```python
import numpy as np
from scipy.signal import butter, filtfilt
FPS, T, REST, GAP, MARGIN, ALPHA = 60, 240, 60, 9, 15.0, 0.05
rng = np.random.default_rng(20261110); FILT = butter(2, 6.0 / (FPS / 2))
def noise(n, sd, phi=0.8):                      # sign-window noise minus the rest-hold mean
    z = rng.standard_normal((n, REST + GAP + T + 120)); x = np.empty_like(z)
    x[:, 0] = z[:, 0] / np.sqrt(1 - phi**2)
    for i in range(1, z.shape[1]): x[:, i] = phi * x[:, i - 1] + z[:, i]
    x = filtfilt(*FILT, x, axis=1)[:, 60:-60]; x *= sd / x.std()
    return x[:, REST + GAP:] - x[:, :REST].mean(axis=1, keepdims=True)
def pass_rates(d, sd, model_scale=1.0, nsim=10000, nboot=2000):
    bank = noise(nboot, sd * model_scale); q = (bank**2).mean(1); s2 = q.mean()
    y = d + noise(nsim, sd); S = (y**2).mean(1); cross = 2 * (y @ bank.T) / T
    qF = np.quantile(cross + (q - s2), ALPHA, axis=1)
    A = S - qF < MARGIN**2                       # current rule
    B = S - s2 - qF < MARGIN**2                  # noise mean square removed
    k = MARGIN / np.sqrt(S)                      # observed shape put on the null boundary
    C = S - s2 - np.quantile(k[:, None] * cross + (q - s2), ALPHA, axis=1) < MARGIN**2
    return A.mean(), B.mean(), C.mean()
```

### Gaps
- The toy is linear and Gaussian with one noise spectrum; the real chain is nonlinear (calibration, triangulation, unsigned angles) and its bias correction is evaluated at the noisy observation. The ranking of A/B/C must be re-run in `single_take_simulation.py`.
- No published optimality result (uniformly most powerful or admissible test) was found for "bound on the Euclidean norm of a Gaussian mean with known, non-spherical covariance and n = 1"; the toy comparison is the only evidence that A is near the efficient frontier.
- Dette et al. (2018) full text (L2 vs maximal-deviation statistics, constrained estimator details, comparison with the confidence-band tests of Liu et al. 2009 / Gsteiger et al. 2011) was not readable (publisher 403; arXiv abstract only). **[background, not verified this session]** for those details.

## 1. Equivalence testing of an RMS / mean-squared difference; noise deconvolution; the right bootstrap

### Takeaway
The literature offers three families for a bound on E[d²] — moment-based "aggregate" criteria with modified-large-sample (Howe/Cornish–Fisher) upper bounds, exact noncentral tests for a Mahalanobis distance (T²-equivalence), and bootstrap tests generated on the null boundary — and all of them subtract variance components only with a compensating widening of the bound. Applied to one take with a known error process, none dominates the current rule; subtracting the noise mean square without that compensation is anti-conservative, exactly as BCa and naive bias-corrected f2 are in the dissolution literature.

### Cited Findings
- FDA's population/individual bioequivalence criteria are "based on the comparison of an expected squared distance" between test and reference to that between two reference administrations (an aggregate, moment-based criterion mixing mean difference and variances). — [FDA 2001, Statistical Approaches to Establishing Bioequivalence](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/statistical-approaches-establishing-bioequivalence)
- The standard small-sample upper bound for such linearised criteria is Hyslop, Hsuan & Holder (2000, Stat Med 19:2885–2897), built on "Howe's approximation I to a Cornish–Fisher expansion": compute a confidence bound for each component, then combine the component bounds into a bound for the sum. — [record](https://acnpsearch.tweb-dev.unibo.it/singlejournalindex/76448675); [Certara Phoenix documentation of the method](https://onlinehelp.certara.com/phoenix/8.3/topics/popindbioeq.htm)
- FDA's population-BE test was later shown to be asymptotically conservative: "a size smaller than the nominal level and thus … low power". — [Chow, Shao & Wang 2003, Statistical tests for population bioequivalence](https://scholars.duke.edu/publication/765395)
- Wellek's T²-test for equivalence uses the Mahalanobis distance, compares a rescaled Hotelling T² with the α-quantile of a **noncentral F** distribution, and is documented as exact and uniformly most powerful invariant for multivariate normal data. — [T2EQ package documentation](https://rdrr.io/cran/T2EQ/man/T2EQ.html)
- The EDNE test targets the unstandardised Euclidean (quadratic-mean) distance and is only asymptotically valid. — [EDNE.EQ documentation](https://rdrr.io/cran/EDNE.EQ/man/EDNE.EQ.dissolution.profiles.html)
- Hall & Wilson's two guidelines for bootstrap tests: resampling should reflect the null hypothesis, and the statistic should be (approximately) pivotal; ignoring them affects power and level accuracy. — [Hall & Wilson 1991, Biometrics 47:757–762](https://pengdsci.github.io/STA506/w12/two_guidelines_for_bootstrap_hypothesis_testing.pdf)
- A quadratic form y′y with y ~ N(d, Σ) follows a generalized chi-square distribution (weighted sum of noncentral chi-squares); its CDF and quantiles are computable by Imhof–Davies inversion, Ruben's series or ray-tracing, with a Python port (`pip install gx2`, `gx2.cdf(x, w, k, l, s, m, method='imhof')`). — [Das 2024, arXiv 2404.05062](https://arxiv.org/html/2404.05062v2); [gx2 on PyPI](https://pypi.org/project/gx2/)
- Outside biostatistics, the same "score against a noisy reference" problem is handled by error-corrected scores that are unbiased for the score against the truth (e.g. squared-error-type scores minus the observation-error variance). — [Ferro 2017, QJRMS](https://consensus.app/papers/details/w:a94df7f0-e41b-48d5-8b3a-fef89dde5e87/?utm_source=claude_code); [Bessac et al. 2021](https://consensus.app/papers/details/w:14fd9ac7-6e5b-44a6-a07d-5419d0ed0058/?utm_source=claude_code)

### Inferences
- **Exact structure in the linearised model.** If c ~ N(d, Σ) (Σ = covariance of the angle-error curve, estimable from the 1,000 draws), then T·S = c′c = Σ_i λ_i χ²₁(ν_i), ν_i = (u_i′d)²/λ_i, with mean T(θ² + σ̄²) and variance 2Σλ_i² + 4 d′Σd. For fixed θ the variance is largest when d is parallel to the leading eigenvector of Σ. With AR-type low-passed noise plus a hold-offset error and calibration error, that eigenvector is nearly constant in time. **So the least-favourable configuration on the boundary RMS = 15° is a constant-like offset appearing at sign onset** (toy: constant, ramp and leading-eigenvector shapes give the highest pass rates; sine and bump the lowest). This explains the project's boundary table (constant: bound − truth 5th percentile +0.3°; sine: conservative).
- **Is keeping the noise inflation optimal?** In the toy, yes to within what simple rules can do: removing it gives 10–14% at the least-favourable shape; replacing it by a boundary-variance evaluation gives 7–9.5%. The MLS logic (Hyslop et al.) says a subtracted variance term must enter the bound with its *lower* confidence limit and its uncertainty added in quadrature; trying that in the toy (debias with 0.8 × SD, width from 1.3 × SD, truth 1.0) gave 4.6–4.8% at the least-favourable shape and more power than A (sine at 12°: 0.50–0.57 vs 0.36–0.38; constant at 12°: 0.32 vs 0.24). But the same rule with the true noise at the top of the analyst's interval degenerates toward rule B (invalid). **A noise-debiased upper bound is only valid if the noise variance is known to lie strictly below the value used for the width — which is the opposite of what a "95% upper bound" noise model guarantees.** Recommendation: do not debias the confirmatory bound. Report the debiased point estimate √max(S − σ̄², 0) as a descriptive "noise-corrected RMS" next to the current value (the code's lower bound already uses it).
- **Bootstrap variants.** (a) The current construction is a basic (reflection) bootstrap for the fluctuation with a deliberately retained first-moment inflation; it resamples around the noisy observation ("double noise"), which in the toy adds the harmless term mean(e·e*) to the width. (b) BCa and bootstrap-t are the textbook cures for non-pivotality, but the f2 evidence (Liu et al.; Xu et al.) is that BCa fails type I control for a mean-square statistic near the boundary. (c) Null-boundary (constrained) parametric bootstrap à la Dette et al. is consistent as noise → 0 (toy: valid at 1.7–2.5°) but not at the present noise with one curve. (d) Double bootstrap / prepivoting could calibrate the nominal level; cost is draws², feasible only on the linear-Gaussian surrogate; unproven here.
- **Exact surrogate check (cheap, recommended as a diagnostic, not as the decision).** From the bias-centred draws estimate Σ̂ (low rank after the 6 Hz filter), then compute the exact α-quantile of S at d = 15°·u₁ (leading eigenvector, scaled to RMS 15) by `gx2` or by 10⁵ Gaussian draws. If the observed S is below that critical value the take passes the exact least-favourable test; disagreement with the pipeline's decision flags Monte Carlo noise or strong non-Gaussianity.
```python
def lfc_critical_value(centred_draws, margin=15.0, alpha=0.05, n=200_000, rng=np.random.default_rng(0)):
    """alpha-quantile of the mean square if the true curve were margin * (leading error direction)."""
    cov = np.cov(centred_draws.T)                      # (frames, frames) from draws - draws.mean(0)
    w, v = np.linalg.eigh(cov); w = np.clip(w, 0, None)
    u = v[:, -1] / np.sqrt(np.mean(v[:, -1] ** 2))     # RMS-normalised least-favourable shape
    z = rng.standard_normal((n, len(w))) * np.sqrt(w)  # noise in the eigenbasis
    return np.quantile(np.mean((margin * (v.T @ u) + z) ** 2, axis=1), alpha), u
```

### Gaps
- Schall & Luus (1993) and the FDA appendix formulas, Kent & Hainsworth (1995) noncentral chi-square intervals, Lin's TDI/CP papers and Wellek's textbook chapter were not opened this session. **[background, not verified this session]**
- Hoffelder et al. (2015) full text (EDNE variance formula) not read; only the package documentation.
- No source found that treats a known-covariance, single-realisation noncentral quadratic form as an equivalence problem with a composite (shape-unknown) null.

## 2. Equivalence of curves / functional data with n = 1 and a known error process

### Takeaway
Fogarty & Small's intersection–union argument applies directly to one curve with a Monte Carlo error process and removes the need for a simultaneous band in the whole-curve claim; Dette-type direct distance tests and simultaneous-band methods (Liebl–Reimherr, Telschow–Schwartzman, Degras, interval-wise testing) estimate their covariance from many curves and add nothing a parametric Monte Carlo of a known error process does not already give.

### Cited Findings
- Fogarty & Small extend TOST to functional data by testing equivalence at each t and combining by the intersection–union principle, with no α compensation; they use the nonparametric bootstrap over subjects and also give a Bayesian functional-ANOVA version with Gaussian-process priors. — [Ann Appl Stat 2014](https://projecteuclid.org/euclid.aoas/1419001733); [arXiv 1407.5079](https://arxiv.org/abs/1407.5079)
- Dette & Kokot state that intersection–union-based functional equivalence tests "lead to rather conservative decision procedures with low power" and propose a direct test on the maximal deviation in a two-sample setting with many curves. — [arXiv 2004.12364](https://arxiv.org/pdf/2004.12364)
- Liebl & Reimherr's "fast and fair" simultaneous bands use random-field (Kac–Rice) tools, have a near-closed form, "do not require an estimate of the full covariance function", and balance false-positive rates across parts of the domain; case study in sports biomechanics. — [arXiv 1910.00131](https://arxiv.org/abs/1910.00131v5)
- An L1 (area between curves) version of the Dette programme exists with a bootstrap "specifically designed for equivalence testing". — [Bastian et al. 2023](https://consensus.app/papers/details/20a0aa77e2ff5fd683814807676913eb/?utm_source=claude_code)
- Functional limits of agreement extend Bland–Altman limits to curves via functional data analysis, demonstrated on an inter-rater gait study (many curves). — [Røislien, Rennie & Skaaret 2012, Gait & Posture 36:495–499](https://doi.org/10.1016/j.gaitpost.2012.05.001)

### Inferences
- **Whole-curve claim should use the pointwise band.** H0 = ∪_t {|d(t)| ≥ δ}. Rejecting only when every pointwise level-α TOST rejects is level α under arbitrary dependence (Berger's intersection–union theorem; Fogarty & Small). The current `conditional_tost` requires the *simultaneous* studentised-maximum band (multiplier ≈ 3.1–3.2 in the toy) to lie inside ±15°; the valid requirement is the pointwise band (multiplier 1.645, or per-frame Monte Carlo quantiles):
```python
lo = corrected - np.quantile(error - bias,  1 - alpha, axis=0)   # pointwise, per frame
hi = corrected - np.quantile(error - bias,  alpha,     axis=0)
curve_equivalent = bool(np.all(lo > -margin) and np.all(hi < margin))
```
  Toy: no true error, 2.5° noise → pass 0.34 (simultaneous) vs 0.99 (pointwise); 1.7° → 1.00 both; 5° → 0 both. False pass when the true curve touches 15° at one bump: 0.000 vs 0.002–0.003; constant 15°: 0 both. The simultaneous band stays the right tool for *display* ("where could the curve be") and for the functional LoA, not for the equivalence decision. The sentence in `primary_claim_rationale` that the band "needs about 1 px" would become roughly 1.5–2 px; still out of reach at 3 px, so RMS remains primary.
- Dette–Kokot/Dette et al. sup-norm tests are more powerful than the pointwise IUT only through an estimated extremal set, which needs replication; not applicable to one take.
- Liebl–Reimherr and Telschow–Schwartzman bands approximate the distribution of a supremum that the Monte Carlo already samples exactly; their one usable idea is *fairness* (equal error allocation across pre-set phases of the sign) if a simultaneous display band is kept.
- Interval-wise testing (Pini & Vantini) and SPM cluster inference test "no difference" and need curves as units; no single-curve equivalence version was found.

### Gaps
- Telschow & Schwartzman (2022), Degras (2011) and Pini & Vantini (2017) were not opened. **[background, not verified this session]**
- Liebl & Reimherr's journal reference (JRSS-B 2023) was not confirmed by the search; only the arXiv versions.
- The Røislien abstract does not state coverage properties; single-take "functional LoA" in the code is a different object (measurement-error spread, not between-take spread), as its docstring already says.

## 3. Single-series inference with autocorrelation; model-based and Bayesian alternatives

### Takeaway
Model-based or Bayesian inference of the true difference curve cannot beat the parametric Monte Carlo without importing prior information about the curve, and a flat-prior posterior for the RMS is *more* conservative than the current bound; Bayesian decision rules, once calibrated to the same type I error, reproduce frequentist ones.

### Cited Findings
- Linde et al. found the interval-null Bayes factor compares favourably with TOST and HDI-ROPE in power, especially at small n. — [Linde, Tendeiro, Selker, Wagenmakers & van Ravenzwaaij 2023, Psychol Methods 28:740–755](https://dare.uva.nl/id/403cf67e-6e84-4540-83f3-3f88f7d2c66c)
- Campbell & Gustafson's response, as summarised by Linde et al.'s reply: "the performances of the three approaches can approximate one another when they are calibrated to have the same Type I error rate". — [Reply to Campbell and Gustafson, Psychol Methods 2024](https://dare.uva.nl/id/bdfb81a0-c61f-454a-828f-83f77ec27823)
- A reanalysis reports the interval Bayes factor's power advantage "can be compensated by adapting the other methods' thresholds" and that it has "an overall bias toward equivalence". — [Göppert, Meyen & Franz, conference abstract (source as returned by search; not opened)](https://coms.events/teap-2023-trier/data/abstracts/en/abstract_0451.html)
- Simulation-based calibration: for a correct Bayesian computation the rank of the prior draw among L posterior draws is uniform on 0…L; histograms outside a uniform band reveal miscalibration. — [Talts, Betancourt, Simpson, Vehtari & Gelman, arXiv 1804.06788](https://arxiv.org/abs/1804.06788)
- Stein (1959), "An example of wide discrepancy between fiducial and confidence intervals", Ann Math Stat 30:877–880 — the classical warning about fiducial/flat-prior inference for the norm of a multivariate normal mean. — [record](https://scilit.com/publications/3971714222fa82a6183526012495a02e)

### Inferences
- **Flat-prior Bayes is doubly inflated (own derivation).** With c ~ N(d, Σ) and a flat prior on the curve, d | c ~ N(c, Σ), so E[mean(d²) | c] = S + σ̄² = θ² + 2σ̄² on average. The frequentist-unbiased value is S − σ̄²; the current rule is centred on S. So P(RMS < 15° | data) under a flat prior on d is more conservative than the current bound, increasingly so as the curve has more independent components — the Stein phenomenon. The raw `draw_square` distribution in the code has exactly this double inflation; the code avoids it by using only its centred fluctuation. A "posterior probability that RMS < margin" read directly off the draws would be mis-centred and should not be reported as such.
- **Priors that help are priors that assume the answer.** A Gaussian-process or state-space prior that shrinks d toward zero or toward smoothness lowers the posterior RMS only to the extent the prior, not the data, says the difference is small. Smoothness is already imposed on both signals by the common 6 Hz filter. A lower pre-registered cut-off would reduce the noise mean square but changes the estimand (RMS of the band-limited difference) and removes fast real disagreement; speculative gain because AR-type detector noise is already concentrated at low frequency.
- **What Bayes can legitimately add:** (a) a reference-prior or matching-prior posterior for θ whose credible bound is checked to match frequentist coverage in the simulator (then it is the same test); (b) hierarchical pooling across takes/signs (future multi-take design); (c) an interpretable secondary statement. Any Bayesian rule used for a confirmatory verdict must be calibrated at the least-favourable boundary like the current rule (Campbell & Gustafson's point).
- Effective-n, HAC and block-bootstrap approaches remain inapplicable (already established in `single_trial_equivalence_statistics.md`); nothing found this session changes that.

### Gaps
- No paper was found on Bayesian or state-space equivalence of a single curve pair with an external measurement-error model.
- The claim about Stein's example and the flat-prior norm was not verified from the paper text; the algebra above is self-contained.
- Morey & Rouder (2011) interval Bayes factors and Kruschke's ROPE papers were not re-opened (covered at record level in the earlier `statistical_design.md`).

## 4. Agreement when neither instrument is a gold standard; indices and reporting norms

### Takeaway
Because the claim is conditional on the FBX curve as recorded and all randomness is assigned to the video, no errors-in-variables correction is needed for the test itself; what the literature asks for is a fuller descriptive panel (bias, RMSE, range-of-motion error, limits of agreement, waveform similarity with its known pitfalls) and wording that the result bounds combined disagreement, plus equivalence testing rather than "no significant difference".

### Cited Findings
- Equivalence testing "is more appropriate than conventional tests of difference" for validating measures; the primer includes a worked case of "two field-based measures … with no known reference method" and a regression-based equivalence (intercept and slope each inside an equivalence region). — [Dixon et al. 2018, Med Sci Sports Exerc](https://consensus.app/papers/details/fc8357acfa615b1bb34fa750f8a46fec/?utm_source=claude_code)
- In 23 activity-monitor validation studies, 87% reported correlation coefficients, 52% the recommended mean absolute percent error and only 22% equivalence testing; guidelines call for standardised analytic methods and reporting. — [Welk et al. 2019, Med Sci Sports Exerc](https://consensus.app/papers/details/c34582c00b1b579982ee6932f2f308fb/?utm_source=claude_code)
- The International Society of Biomechanics issued reporting recommendations for IMU joint kinematics in five categories (sensor characteristics and calibration, experimental protocol, kinematic model and subject-specific calibration, analysis of joint kinematics, quality assessment) with a checklist, deliberately not prescribing algorithms. — [Cereatti et al. 2024, J Biomech](https://consensus.app/papers/details/640309e2c9435762a5f73904c4e0a095/?utm_source=claude_code)
- Typical IMU-vs-optical validation reports RMSE, range-of-motion error, Bland–Altman analysis and the coefficient of multiple correlation together (28 subjects; RMSE and ROM error < 3° with a shared model, +2.3–2.6° with independent anatomical definitions). — [Teufl et al. 2019, PLoS ONE](https://consensus.app/papers/details/a258f1a5557b51b88f5ea57dcb81737f/?utm_source=claude_code)
- A 2025 meta-analysis pools RMSE against "the commonly cited threshold ≤ 5°" and finds heterogeneity I² = 90–96% from hardware, placement, calibration and processing. — [Bissenov et al. 2025](https://consensus.app/papers/details/90654c7e026b514fbe4b84baf8d3f54b/?utm_source=claude_code)
- The CMC is widely used for waveform similarity but different CMC values arise across joints, "leading to misinterpretation"; a comparative study of similarity indices is available. — [How to choose and interpret similarity indices for gait joint kinematics, PMC7857465](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7857465/); CMC properties paper: [Røislien, Skare, Opheim & Rennie 2012, J Biomech 45:2014–2018](https://doi.org/10.1016/j.jbiomech.2012.05.014)

### Inferences
- **No Deming/errors-in-variables step is required for the confirmatory test**: d(t) is defined as (noise-free video measurement of this performance) − (FBX as exported), so suit error is part of the estimand, not a nuisance. An errors-in-variables model would only be needed to *attribute* disagreement to one system, which one take cannot do.
- **Descriptive panel to add per angle (all margin-free, always legitimate):** raw RMS; hold offset with its Monte Carlo interval; offset-corrected RMS (confirmatory); mean-removed SD of the difference; maximum |difference| and % frames beyond 15° (already present); range-of-motion error (video ROM − FBX ROM); within-take linear fit of video on FBX (gain, intercept, R²) as a range-compression indicator, explicitly not an agreement test; noise-corrected RMS √max(S − σ̄², 0). CCC and CMC should not be headline numbers (scaled by this sign's range of motion; earlier notes).
- Dixon et al.'s regression-equivalence example suggests a possible future secondary claim "gain within 1 ± g" from a dedicated slow full-range calibration clip; with one sign's limited range it is poorly identified.
- Wording consistent with these norms: "upper bound on the combined suit-plus-video disagreement for this take, after a pre-registered constant definition offset"; never "validity of the suit".

### Gaps
- Carstensen's and Bland–Altman's repeated-measures agreement papers were not re-opened (covered in earlier notes); no "equivalence when neither is a gold standard" method specific to curves was found.
- The Linear Fit Method reference (Iosa et al. 2014) and Ferrari et al.'s CMC formulation were not retrieved. **[background, not verified this session]**
- No STARD-like checklist specific to markerless-vs-IMU agreement was found; the ISB document covers IMU reporting only.

## 5. Nuisance offset from a short baseline

### Takeaway
Subtracting a pre-specified baseline offset and propagating its uncertainty is legitimate and already done correctly; its cost is that the offset error is a constant-in-time error — the least-favourable direction — so the hold length directly sets the width of the RMS bound, and its risk is that any real constant error present during the hold is removed, which only complementary reporting and a pre/post drift check can expose.

### Cited Findings
- Agreement tutorials ask for bias and variance components to be reported separately and for the model and acceptable difference to be pre-specified. — [Parker et al. 2020, BMC Med Res Methodol](https://pmc.ncbi.nlm.nih.gov/articles/PMC7291585/) (from the earlier project notes)
- With independent anatomical definitions, IMU-vs-optical RMSE rises by 2.3–2.6° on average relative to a shared definition, i.e. definition offsets are a recognised, separable component. — [Teufl et al. 2019](https://consensus.app/papers/details/a258f1a5557b51b88f5ea57dcb81737f/?utm_source=claude_code)
- The ISB recommendations treat sensor-to-segment and subject-specific calibration as a reporting category of its own. — [Cereatti et al. 2024](https://consensus.app/papers/details/640309e2c9435762a5f73904c4e0a095/?utm_source=claude_code)

### Inferences
- **Decomposition (exact).** With raw difference r(t), sign-window mean m, time-variance v and hold offset o: offset-corrected mean square = v + (m − o)². Hence (i) √v, the mean-removed SD, is the smallest RMS any constant offset could give — report it as "best-case constant offset", never test it (subtracting the take's own mean empties the claim, as the 15° report says); (ii) m − o is the change in mean disagreement between hold and sign; a large |m − o| means posture-dependent bias (the shoulder-elevation finding), a small one means the offset rule is doing its job; (iii) raw RMS² = v + m².
- **Uncertainty propagation.** Re-estimating the offset in every draw is the right method (a profile/plug-in treatment would ignore that the hold has an effective sample size of only 1–3 at lag-1 correlation 0.8–0.9). In the toy a 1 s hold contributes an offset-error SD of about 2.2° against about 1° for the mean of the 4 s sign window, so the hold dominates the constant-direction error and therefore the gap between the bound and the truth at the least-favourable shape (bound − truth ≈ 1.645·2·δ·SD/(2δ) ≈ 1.645·SD in degrees near the margin). Halving the offset variance (2–3 s hold, or mean of pre- and post-sign holds) would cut that gap by roughly a third; speculative until run in the simulator.
- **Risk of absorbing real error.** Anything constant during the hold is removed: suit heading drift present at rest, a video depth bias in the rest pose, a calibration-induced angle bias. Three safeguards, all pre-registrable: report raw RMS and the offset with interval (done); report the post-sign-hold offset and the pre–post difference as a drift diagnostic (a negative control: the two should agree within their Monte Carlo interval); state an a-priori plausible range per angle (e.g. carrying angle for elbows) and flag takes outside it.
- A two-sided baseline also gives a pre-registered fallback for takes like Action (no pre-sign hold) instead of refusing them — but only for future takes.

### Gaps
- No methodological paper was found on baseline-offset removal inside an equivalence test for single curves; the bioequivalence baseline-correction literature (endogenous compounds) was not searched for lack of budget.
- The split between hold-offset error and sign-window error in the real pipeline (also calibration-driven) is unknown; one diagnostic run storing per-draw offsets would give it.

## 6. Validating the test itself

### Takeaway
The existing evidence (20–100 takes per scenario, one motion, one geometry, Gaussian AR(1) noise) cannot certify a 5% size: 100 takes give a Monte Carlo SE of 2.2 points, and the 1,000-draw bound has a quantile error that is small for pixel noise but can be several tenths of a degree for the calibration component because only 50 camera refits are recycled. Certification needs thousands of takes at least-favourable boundary configurations, misspecification rows, p-value uniformity checks and explicit Monte Carlo SEs.

### Cited Findings
- Simulation studies should report Monte Carlo standard errors for every performance measure and choose the number of repetitions to reach a target Monte Carlo SE; in a review of Statistics in Medicine most simulation studies did not report them. — [Morris, White & Crowther 2019, Stat Med 38:2074–2102](https://pmc.ncbi.nlm.nih.gov/articles/PMC6492164); [arXiv 1712.03198](https://arxiv.org/pdf/1712.03198)
- For a Monte Carlo/bootstrap test the number of draws B should make α(B + 1) an integer for exactness (e.g. 199, 399, 999), finite B costs power, and a pretest procedure can choose B. — [Davidson & MacKinnon 2000, Econometric Reviews 19:55–68](https://russell-davidson.research.mcgill.ca/articles/howmany.pdf)
- A sequential algorithm bounds, uniformly over p, the probability that a Monte Carlo test decides differently from the exact test; expected effort is finite unless p sits exactly on the threshold (R package `simctest`). — [Gandy 2009, JASA 104:1504–1511](https://arxiv.org/abs/math/0612488)
- A "warp-speed" method evaluates bootstrap procedures in Monte Carlo experiments at far lower cost, with formal conditions. — [Giacomini, Politis & White 2013, Econometric Theory 29:567–589](https://cemmap.ac.uk/publication/a-warp-speed-method-for-conducting-monte-carlo-experiments-involving-bootstrap-estimators/)
- Simulation-based calibration checks rank uniformity over many simulated datasets. — [Talts et al., arXiv 1804.06788](https://arxiv.org/abs/1804.06788)

### Inferences
- **How many simulated takes.** Monte Carlo SE of a 5% rate: n = 100 → 2.2 points; 1,000 → 0.69; 2,000 → 0.49; 5,000 → 0.31; 10,000 → 0.22. Exact intervals for the existing rows: 4/100 → 1.1–9.9%, 5/100 → 1.6–11.3% (two-sided 95% Clopper–Pearson); 0/20 → one-sided 95% upper limit 13.9%. To show "≤ 5%" when the truth is 4% with 80% power needs about 2,700 takes; when the truth is 3%, about 630. A size of exactly 5% can never be shown to be ≤ 5%, so pre-state a tolerance (e.g. upper 95% limit ≤ 6%, needing roughly 5,000 takes if the truth is 5.0–5.3%).
```python
from scipy.stats import beta
def cp_upper(k, n, conf=0.95): return 1.0 if k == n else beta.ppf(conf, k + 1, n - k)
# cp_upper(0, 20) = 0.139; cp_upper(5, 100) = 0.103; cp_upper(110, 2000) = 0.064
```
- **Which boundary scenarios (composite null RMS = 15°).** From Section 1 the least-favourable direction is the leading eigenvector of the angle-error covariance: (i) constant offset from sign onset (present), (ii) slow ramp/drift, (iii) the leading principal component of that scenario's Monte Carlo draws scaled to RMS 15 (new; computable), each with both signs because of the systematic flexion bias; plus non-least-favourable checks (sine, 3-cycle sine, localised spike). Run every angle type, not only the elbow, at least two motions and two camera baselines.
- **Misspecification grid at the least-favourable shape** (toy says this is where it bites: analyst SD 0.7 × truth → 10–11% false passes): motion-only noise 1.5× and 2× the hold level; heavy tails (t₃ or 1–5% gross outliers); AR coefficient 0.5 vs 0.95; focal bias ±10–15% not centred on the prior; residual lag ±0.5–1 frame; hold of 0.4 s vs 1.5 s. Report the "tipping point" at which size exceeds 5%.
- **Calibration diagnostics beyond a single rate.** Compute, per simulated take, the Monte Carlo p-value p = P*(bound statistic passes), i.e. the smallest α at which U < 15°; under boundary truths p must be super-uniform (ECDF below the diagonal). Also plot coverage of the RMS upper bound against nominal for α ∈ {0.01, 0.025, 0.05, 0.10, 0.20}; a rule that is right at 5% by cancellation of two errors (Section 0) may not be right at other α, which matters if α is ever split by a graphical procedure.
- **Monte Carlo error of the bound with 1,000 draws (formula).** For an α-quantile of a roughly normal F with SD s: SE = √(α(1 − α)/B)/φ(z_α) · s = 0.067·s at B = 1,000, α = 0.05. Near the margin s ≈ 2δ·SD(constant-direction error) ≈ 66 deg² in the toy, so SE(U²) ≈ 4.4 deg² and SE(U) ≈ 0.15°; B = 4,000 halves it. **Calibration component:** the 50 recycled camera refits give that variance component only 50 distinct values; for a component carrying a share ρ of Var(F), its quantile error is about 0.30·√ρ·s (B = 50), i.e. about 0.3° on U if calibration carries a quarter of the variance — the same order as the distance to the margin in After (right elbow 14.4°) and Action (left shoulder 14.8°). Check ρ by a one-way variance decomposition of `draw_square` over the refit index, and report a clustered Monte Carlo SE:
```python
def bound_mcse(corrected, centred_draws, pool_index, alpha=0.05, reps=400, rng=np.random.default_rng(0)):
    """Monte Carlo SE of the RMS upper bound; draws resampled in clusters sharing one camera refit."""
    groups = [np.flatnonzero(pool_index == g) for g in np.unique(pool_index)]
    uppers = []
    for _ in range(reps):
        pick = np.concatenate([groups[i] for i in rng.integers(len(groups), size=len(groups))])
        uppers.append(_rms_bounds(corrected, centred_draws[pick], alpha)[2])
    return float(np.std(uppers, ddof=1))
```
  Pre-register: if |U − margin| < 2·MCSE, double the draws and refits (up to a cap) before deciding; otherwise INCONCLUSIVE. This is a Gandy-style resampling-risk rule in simplified form.
- **Simulation draw count.** The simulator default of 200 draws per take adds quantile noise (0.15·s) to each simulated decision; use B with α(B + 1) integer (199/399/999) and confirm that size estimates are stable between 199 and 999 on a subset.
- **Cheaper certification.** A linear-Gaussian surrogate (estimate Σ per scenario from one long Monte Carlo at the truth, then simulate takes and analyses as in the toy) lets shape and misspecification sweeps run in seconds; use it to *find* worst cases, then confirm those few with the full chain. The warp-speed shortcut is doubtful here because the statistic is non-pivotal (the bound's width depends on the realised curve, the very effect that matters); unverified.

### Gaps
- Morris et al.'s specific formulas and Giacomini et al.'s validity conditions were not read in full; the warp-speed caveat is my inference.
- Bradley's "liberal" robustness interval (2.5–7.5%) and similar acceptance criteria for empirical size were not sourced. **[background, not verified this session]**
- The variance share of calibration refits in the real draws is unknown (needs one diagnostic run).

## 7. Multiplicity, composite decisions and the replicate gate

### Takeaway
The present structure (intersection–union inside a group, fixed sequence across groups, each test at full α) is valid; the intersection–union steps and the added replicate gate can only lower the false-equivalence rate and cost power, so the gate is defensible as a guard band but statistically redundant with a noise model that already takes the worst case over TTA spread.

### Cited Findings
- If each component test has level α, the intersection of rejection regions has level α; TOST is itself an intersection–union test; such tests can be conservative. — [Berger & Hsu 1996, Statistical Science 11:283–319](https://projecteuclid.org/euclid.ss/1032280304); conservatism restated for functional data in [Dette & Kokot](https://arxiv.org/pdf/2004.12364)
- Fixed-sequence testing keeps familywise error with no α splitting. — [Maurer, Hothorn & Lehmacher 1995](https://doi.org/10.1002/bimj.4710370202)
- Graphical procedures (Bretz et al. 2009) contain fixed-sequence, fallback and Holm as special cases and control familywise error strongly; details and a proposal are in the earlier notes. — [arXiv 1908.10262 (secondary)](https://arxiv.org/pdf/1908.10262)

### Inferences
- **Replicate gate.** `replicate_scalar_tost` requires mean(RMS_rep) + t₀.₉₅,₄·SD/√5 < 15°, i.e. mean + 0.95·SD over five TTA replicates. Its replicate RMS values are *not* Monte-Carlo-bias-corrected and each carries its own noise inflation, so the gate is roughly "raw offset-corrected RMS plus one TTA SD below the margin". Properties: (a) as an added necessary condition it shrinks the rejection region, so familywise false equivalence cannot increase; (b) the five replicates share the take, the cameras and the detector's common errors, so the t-interval is not an independent confirmation and its nominal 95% has no population meaning; (c) it re-uses information already in the noise model (worst case of still-frame and replicate spread), so it mostly double-counts; (d) it can reverse the Monte Carlo bias correction's benefit, and it produced a verdict flip from a 0.1 s window change (Fisher–Rao report footnote), i.e. it adds decision noise near the margin. Options for future takes: keep it only as a reported diagnostic; or replace it by one coherent rule — add the between-replicate variance of the *curve* to the Monte Carlo error (already approximately the case) and decide on the single bound. Quantify first: P(primary EQUIVALENT and gate fails) in the simulator under true RMS 8–12°.
- **Conservatism of the conjunctions.** With independent tests each at its boundary, P(all k pass) ≈ αᵏ; the size α is reached only when one angle is at the margin and the others are far inside. Pairs (left and right) and any multi-claim intersection (RMS ∧ shape ∧ timing ∧ orientation) therefore have true size far below 5%, and power roughly the product of component powers. The hand SO(3) claim with a noise floor of 13–16° at 2 px makes the full intersection unpassable (0/20 in the pilot) — keep secondary claims out of the confirmatory conjunction unless each has demonstrated power.
- **If α is ever split** (Holm, fallback, graphical weights), each local test runs at α/k: the RMS rule's calibration has only been examined at 5%, and Monte Carlo quantiles at α = 0.0056 need ≥ 10,000 draws and far more camera refits. Size at small α must be simulated before adopting such a procedure.
- Joint Monte Carlo draws give all nine statistics simultaneously, so a max-type single-step test of an intersection hypothesis is computable, but it tests "at least one angle is equivalent"-type statements that are not the scientific claim; no gain for the conjunctive claim.

### Gaps
- No literature was found on combining measurement-replicate (TTA) evidence with a model-based bound in an equivalence decision.
- Bretz et al. (2009) primary text still not retrieved (same gap as earlier notes).

## 8. Elastic (Fisher–Rao) alignment inference

### Takeaway
For one pair of curves there is no off-the-shelf confidence statement for phase and amplitude differences: published elastic bootstraps and tolerance bounds need a sample of curves, and Bayesian pairwise registration gives posterior uncertainty for the warp under a noise model but with no frequentist calibration; the project's parametric Monte Carlo of the aligned statistics is the appropriate tool, and its main unverified risk is optimistic amplitude distance from over-alignment to noise.

### Cited Findings
- A hierarchical Bayesian model registers pairs of noisy functions with Hamiltonian Monte Carlo and "captures multiple optimal alignments in the posterior". — [Tucker, Shand & Chowdhary, arXiv 2005.14372](https://arxiv.org/abs/2005.14372)
- A Bayesian framework handles simultaneous registration and estimation for noisy, sparse and fragmented functional data in the elastic setting and notes the pinching problem of L2 alignment. — [Matuk, Bharath, Chkrebtii & Kurtek, arXiv 1912.05125](https://arxiv.org/pdf/1912.05125)
- Noise is amplified by the SRVF because it involves a derivative, and noisy data with spurious peaks can be over-aligned; a roughness penalty on the warps prevents pinching but introduces a hard-to-choose tuning parameter; a Bayesian warping prior can play the same role. — [soft alignment with shapes and landmarks, arXiv 2203.14810](https://arxiv.org/pdf/2203.14810); [A new framework for Bayesian function registration, arXiv 2410.15421](https://arxiv.org/pdf/2410.15421)
- Elastic tolerance bounds use a bootstrap on the amplitude–phase space or functional PCA, for a *sample* of functions; simulated bounds were slightly conservative. Implemented as `bootTB`/`pcaTB` in fdasrvf (R) and fdasrsf (Python). — [Tucker, Lewis, King & Kurtek, arXiv 1805.11401](https://arxiv.org/pdf/1805.11401); [fdasrsf documentation](https://fdasrsf-python.readthedocs.io/en/latest/tolerance.html)

### Inferences
- The secondary claims are functionals of an optimisation (minimum over warps). The elastic amplitude distance is never larger than the unaligned distance, and under noise the optimiser also fits noise, so the observed "RMS after alignment" is biased downward relative to the noise-free amplitude distance. The Monte Carlo bias term (mean of draws minus observed) corrects this only to first order because the draws re-align doubly noisy curves. A boundary simulation needs a truth defined on noise-free curves: construct takes whose noise-free elastic amplitude RMS is exactly 15° (and, separately, whose weighted RMS warp shift is exactly the timing margin) and count passes; the 20-take pilot cannot do this (Section 6 sizes apply).
- Existing safeguards (one shared warp for nine angles, ±0.25 s, slopes 1/3–3, speed-weighted timing) are regularisation in the sense of the cited papers; they should be frozen and their sensitivity (e.g. ±0.15 s and ±0.35 s) reported, since the penalty/bound choice is acknowledged in the literature to be hard and result-relevant.
- `scalar_bound_tost` keeps the Monte Carlo's systematic inflation in the timing bound, the same construction as the RMS bound; Section 0's caution applies: do not assume it is conservative by that inflation without a boundary simulation, because the timing statistic is also non-pivotal (warp noise is largest where the curves are flat).
- A Bayesian pairwise registration (Tucker et al.) could supply an independent uncertainty for the warp as a cross-check on the Monte Carlo spread; it would be exploratory.

### Gaps
- Kurtek (2017), Cheng, Dryden & Huang (2016), Lu, Herbei & Kurtek (2017) and the peak-persistence work were not retrieved. **[background, not verified this session]**
- No source gives a hypothesis test or interval for phase/amplitude distance from a single pair with known noise.

## 9. Pre-registration and reporting practice for equivalence claims

### Takeaway
The project's handling (dated commit before analysis, exploratory label for rules changed after seeing After/Action) matches current guidance; what is missing is a deviation log, the commit hash in every report, margin justification per angle, and pre-registered rules for Monte Carlo precision and simulation acceptance.

### Cited Findings
- The CONSORT extension for noninferiority and equivalence trials (Piaggio et al., JAMA 2012;308:2594–2604) is the reporting standard for equivalence designs. — [EQUATOR record](https://www.equator-network.org/?p=7626)
- In a review against that extension the margin "was defined in most reports (94%), but was justified only for a quarter of the trials". — [Schiller et al. 2012, Trials](https://read.qxmd.com/read/23157733/quality-of-reporting-of-clinical-non-inferiority-and-equivalence-randomised-trials-update-and-extension)
- Lakens (2024) gives a principled approach to when deviations from a preregistration are justified and how to report them, based on whether the deviation changes the severity of the test. — [Collabra: Psychology 10(1):117094](https://research.tue.nl/en/publications/when-and-how-to-deviate-from-a-preregistration/)
- Equivalence bounds should be set a priori in raw units with a stated rationale. — [Lakens, Scheel & Isager 2018](https://www.scinapse.io/papers/2788930055) (cited in the 15° report)
- Validation studies should use equivalence tests with an explicit equivalence region and report the interval against it. — [Dixon et al. 2018](https://consensus.app/papers/details/fc8357acfa615b1bb34fa750f8a46fec/?utm_source=claude_code)

### Inferences
- **Confirmatory vs exploratory.** A rule is confirmatory for a take only if committed before any suit–video comparison of that take. After and Action are exploratory for the testing order, knuckle centre and 10% onset rule; Good Morning was analysed under the committed protocol and refused (a valid confirmatory outcome: not shown equivalent). Every upgrade in Section 0 inherits the same status: exploratory on existing takes, confirmatory from the next commit.
- **Add to the pre-registration file before the next take:** Monte Carlo draws and refits, the MCSE rule for near-margin results, the whole-curve test definition (pointwise IUT), the gate's status, the simulation acceptance criterion for any new confirmatory claim (scenarios, number of takes, upper confidence limit for size), the two-sided-hold rule if adopted, and a deviations log (what changed, when, why, effect on severity). Write the git commit hash of `equivalence_margins.json` and the code into `single_take_report.json`.
- **Reporting (CONSORT-NI style):** state the margin and its justification for each angle type (the rationale text is elbow-specific), the one-sided α, the bound with its Monte Carlo SE, the three-way decision, all pre-specified sensitivity rows, and for refused takes the reason. Report near misses as bounds, not as "almost equivalent".
- Margin wording stays "agreement with the video reference for this take"; the upper bound is itself margin-free and can be reported for readers with other margins without changing the confirmatory verdict.

### Gaps
- The CONSORT extension's exact item text on margin pre-specification and Lakens (2017) were not opened; the Willroth & Atherton deviation-reporting guide appeared only as an unopened link ([AMPPS record](https://journals.sagepub.com/doi/10.1177/25152459231213802)).
- No reporting guideline for single-case method-comparison (n = 1) studies was found.
