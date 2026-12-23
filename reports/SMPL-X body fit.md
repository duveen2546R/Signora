# SMPL-X body fit on sign 2 (exploratory)

*2026-12-03. `backend/app/validation/smplx_fit.py`, tool `backend/tools/smplx_take.py`, results in
`validation/validationDataset/Two/results-smplx/` (`smplx_report_s{0,1,2}.json`, `restart_s*.log`). Exploratory:
the method and its settings were chosen after sign 2 had been analysed.*

## What was tried

One SMPL-X body (shared shape and scale, per-frame upper-body pose) was fitted to the RTMW keypoints of
both phones at once, using the pipeline's own self-calibration and synchronisation. The side view's
left hip was dropped. The RTMW shoulder keypoint was matched to a top-of-shoulder skin vertex, and the
angles were computed from the model's anatomical joint centres. The point of this was to fix the
shoulder-landmark offset found earlier (about 0.35 shoulder widths) and to complete the hidden left hip.

The optimiser settings were chosen on the loss alone, never on the angles:
- Adam with a cosine learning-rate decay.
- A robust kernel annealed from 200 px to 20 px.
- 3000 iterations. The loss plateaus after about 1750; at 400 and 1000 iterations the fit had not
  converged, and its angles moved by up to 12°.

## Known-truth check (simulated take, 2 px, 80° side view)

| angle | SMPL-X, shoulder → skin vertex | SMPL-X, shoulder → joint | free triangulation |
|---|---|---|---|
| elbows (L / R) | 20.1 / 20.2 | 5.1 / 5.3 | 4.8 / 2.5 |
| shoulder elevation (L / R) | 8.7 / 3.1 | 5.2 / 1.6 | 4.4 / 1.3 |
| shoulder abduction (L / R) | 7.6 / 7.5 | 2.0 / 1.7 | 2.0 / 1.5 |
| wrists (L / R) | 10.2 / 13.0 | 10.9 / 10.6 | 14.9 / 8.4 |
| trunk twist | 6.3 | 2.7 | 2.7 |

RMS in degrees after the hold offset. In the simulation the keypoints sit on the joints, so the
"joint" mapping is the correct one there.

- **The fitting itself works.** With the correct landmark mapping it recovers the angles about as well
  as triangulation does (elbows ~5° vs 2.5–5°).
- **The landmark mapping decides the answer.** Matching a keypoint to the wrong body point adds about
  15° to the elbows, more than the offset rule removes. On real video the right mapping is not
  known: RTMW's "shoulder" is not a defined anatomical point, and it differs between views.

## Sign 2 (three restarts, two of them from initial poses turned 15°)

| angle | point RMS after hold offset (restarts) | raw |
|---|---|---|
| left elbow | 1.6–2.6 | 25–26 |
| right elbow | 13.0–17.8 | 34–41 |
| left / right shoulder elevation | 4.2–4.7 / 18.2–21.1 | 11–13 / 10–12 |
| left / right shoulder abduction | 8.9–11.7 / 4.0–4.5 | 13–16 / 10–15 |
| left / right wrist | 1.9 / 28.5–29.6 | 15 / 27–28 |
| trunk twist | 6.9–8.1 | 10–11 |

- **Fit quality:** every keypoint reprojects within 1–8 px, except the side-view right shoulder
  (40 px) and the side-view right knuckles (24 px). Detector confidence there is 1.0, so the side
  camera's "shoulder" marks a different place on the body than the front camera's. One skin vertex
  cannot match both, and the robust loss largely ignores that point.
- **Restarts:** they agree to within ~5°, but the final losses differ (0.109–0.124), so the fit is not
  at one unique minimum.

## Conclusion

On sign 2 SMPL-X does not make the right arm pass. Right shoulder elevation (18–21°) and the right
wrist (~29°) are above the 15° margin on the point estimate alone. The right elbow (13–18°) would not
clear the margin once uncertainty is added, since its upper bound sits above the point. It fixes right
shoulder abduction (4°, was 17.6° raw / 8.7° with the position rule), as the position rule did, but
moves the error into shoulder elevation.

The 24-draw uncertainty run (about 1.5 h) was not done, because no result it could produce would
change this. Even when done, it would keep the cameras fixed and so understate the uncertainty.

SMPL-X is kept as an exploratory tool. Its validity rests on a keypoint-to-body landmark mapping that
cannot be checked from these videos. The fix that would settle it is in the recording: a side view
where the far shoulder is visible from the front-oblique (70–80°, not 90°).
