# Fisher–Rao shape and timing, SO(3) orientation, functional LoA and intersection–union

*2026-11-02. Status: implemented and reported as **exploratory** secondary results with provisional
margins. Not pre-registered; the confirmatory decision is unchanged.*

## What was added

| Method | Module | Claim | Provisional margin |
|---|---|---|---|
| Fisher–Rao elastic alignment (SRVF, one shared warp for all nine angles, ±0.25 s, slopes 1/3–3) | `app/validation/elastic.py` | **timing**: FBX-speed-weighted RMS of the local warp shift; **shape**: per-angle RMS after alignment | 100 ms; 15° |
| SO(3) geodesic orientation error, hand-in-trunk and upper-arm-in-trunk frames from keypoints | `app/validation/orientation.py` | RMS geodesic angle after the pre-sign-hold offset | 15° |
| Functional limits of agreement (single take) | `conditional_equivalence.functional_limits` | descriptive: bias(t) ± 1.96 sd(t), simultaneous version, CIs of the limits | — |
| Intersection–union per item | `conditional_equivalence.iut_decision`, `confirmatory_claims` | an item passes only if every claim passes (Berger 1982), inside the existing fixed sequence | — |

All quantities are computed identically for the FBX and the video from joint positions and
propagated through the same Monte Carlo chain (pixel noise, calibration refits, triangulation,
filtering, offset rule). The hand MCPs needed for the palm frame feed only the SO(3) measures with
their own random stream; a test and two real-data control runs confirm that the confirmatory result
is unchanged by them.

## Design findings made while implementing

1. **Only local timing is testable.** The video is put on the FBX clock by wrist-speed
   cross-correlation, so a constant delay is absorbed there. The timing claim is about timing that
   varies within the sign.
2. **The largest shift is the wrong statistic.** Where the body barely moves, curves are flat, any
   warp fits, and detector noise alone moves the warp by several frames: the largest shift reached
   55–170 ms at 1.5–3 px with no true timing error. Weighting the RMS shift by FBX angular speed
   brings the noise floor to 25–50 ms.
3. **A definition offset lives in the segment's own frame.** A constant rotation in the trunk frame
   is a real, time-varying error; the hold offset is therefore estimated and removed on the right
   (`(FBX R0)^T video`).
4. **The upper-arm frame is undefined with a straight elbow**, including the rest hold, so its offset
   is never estimable and real signs that keep one arm straight cannot be judged on it.
5. **Handedness**: the FBX is left-handed and a near-affine self-calibration can return the
   depth-reversed body, which flips every cross product. Both are made right-handed by one
   anatomical test (hands in front of the chest during the sign); rotation and mirroring invariance is
   unit-tested.

## Pilot simulation (2 px, 20 takes per scenario)

Details and raw rows: `research_notes/Fisher-Rao SO3 and FLoA simulation/pilot_2px.md`.

- Timing: no false failures without a slip; a 200 ms local slip caught in 19/20.
- Shape: unaffected by the timing slip (20/20 pass), rejects a 15° pose error 18–20/20 — the same
  boundary behaviour as the confirmatory RMS claim.
- Hand SO(3): noise floor 13–16° RMS at 2 px, so it essentially never passes at 15° even with no
  error; the full intersection–union passed 0/20 in every scenario because of it.

## Real takes (exploratory for every new method)

| | After | Action |
|---|---|---|
| Confirmatory (unchanged code path) | PARTIALLY EQUIVALENT¹ | PARTIALLY EQUIVALENT |
| Timing, weighted RMS shift | 75 ms (upper 103) INCONCLUSIVE | 103 ms (upper 135) INCONCLUSIVE |
| Shape after alignment | all 9 EQUIVALENT (right elbow 11.6°) | 4 EQUIVALENT; elbows, left shoulder elevation, right wrist NOT EQUIVALENT |
| Hand SO(3) | right 48.7° NOT EQ; left 11.5° INCONCLUSIVE | left 95° NOT EQ; right 65° INCONCLUSIVE |
| Upper-arm SO(3) | not judged (100% / 15% straight) | not judged / INCONCLUSIVE |
| Largest functional LoA | right wrist ±54°, right elbow ±34° | right wrist ±161°, elbows ±42–51° |

¹ The earlier After report was EQUIVALENT. A control run with the new code and the old 5% onset
reproduced it exactly; the change comes from the 10% onset rule (uncommitted on 2026-11-02),
which moves the window end by 0.1 s and turns the right elbow's replicate check from pass to fail.

**Good Morning** (first analysis, protocol committed in `f681254` beforehand) was **refused** by the
pre-registered protocol: "left_elbow_flexion: both videos must cover the whole pre-sign hold". The
committed code refuses it identically. Keypoint confidence is fine and the video covers the hold in
time (FBX lag −0.14 s), but during the hold every joint triangulates with 15–32 px median
reprojection error versus 1.5–15 px during the sign, so the 15 px gate removes the whole hold. A
still body that two views disagree on points to the camera geometry changing in the first second
(a phone still settling after recording started, or a stabilisation/zoom change). Under the
protocol a refused take is not equivalent; re-recording with phones fixed before recording starts
and a 1–2 s hold after that is the remedy. No secondary results exist for it.

On After, the right elbow passes on shape after alignment but not on raw RMS, which points to
timing as part of its disagreement. Hand orientation on real footage is far beyond its simulated
noise floor, especially on Action's 480p front view, where the hand is a few dozen pixels wide.

## Recommendation before pre-registration

- **Timing (weighted RMS shift) and elastic shape** behave as intended and are candidates for
  co-primary claims, but first need a full simulation at 2 and 3 px with ≥ 60 takes per scenario
  to fix the timing margin and confirm type I error ≤ 5% at the boundary.
- **Hand SO(3) should stay exploratory** unless the recording protocol improves hand keypoints
  (1080p or higher on both phones, the hands larger in frame) and a simulation at that noise shows
  power; a margin wide enough to pass at today's noise (> 25°) would carry little meaning.
- **Upper-arm SO(3) and functional LoA** stay descriptive.
- Any change goes into `equivalence_margins.json` (`confirmatory_claims`, `claim_margins`,
  `testing_order`) in a commit made before the next take is analysed.
