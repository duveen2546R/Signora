# Image-space comparison prototype (exploratory)

2026-12-14. `backend/tools/image_space_comparison.py RESULTS SIGNS`. Run on Hi, Three and Two (`validation/validation-results/<sign>/image-space/`). Nothing here is pre-registered: these are exploratory results, chosen after the signs were seen.

## Method

The 3D pipeline triangulates two phones. Every failure on these signs came from that step:
- a hip hidden from one phone made trunk twist and shoulder elevation NOT MEASURABLE;
- the side-view hand was mislocated in the hold, an error two views cannot detect, which produced the 190° wrist;
- self-calibration cost 11–18 px.

This prototype reconstructs nothing from the video. For each phone separately:
1. A pinhole camera (rotation, position, focal length) is fitted that projects the suit skeleton onto that phone's keypoints. It uses a robust fit over the hold and the sign.
2. The projected suit is compared with the detected keypoints. Each limb segment's image direction is compared after removing its hold offset, as the pre-registered angle rule does. The 2D elbow angle is compared too.
3. Each item is judged in the view that sees it.

The six test-time augmentations give the measurement range.

## Results (focal length fixed at a 28 mm-equivalent phone lens; RMS after hold offset, score with 15°)

| Segment / angle | Hi | Three | Two |
|---|---|---|---|
| Left upper arm, forearm, hand | ≤1.5°, ~100% | ≤3°, 97–100% | ≤1.5°, ~100% |
| Right upper arm | 3.9°, 95% | 6.0°, 89% | 3.2°, 97% |
| Right forearm | 12.1°, 64% | 10.8°, 70% | 7.2°, 85% |
| Right 2D elbow angle | 16.1°, 45% | 8.9°, 78% | 11.1°, 69% |
| Right hand (wrist→knuckles) | 23.7°, 18% | 17.3°, 40% | 12.0°, 64% |

All joints and segments were usable in at least one view (96–100% of sign frames), so nothing was NOT MEASURABLE.

## Findings

- **The method works when the camera is fitted on all joints.** In the overlays (`overlay.jpg`), the projected suit follows the video skeleton in both views. Camera fit error is 28–39 px.
- **The right upper arm agrees (3–6°)**, while the 3D right shoulder abduction failed at 15–20° on all three signs. This is consistent with the 3D failure coming from the shoulder keypoint and trunk reconstruction rather than from the suit. But see the caveat on depth below.
- **The right forearm, elbow and hand remain the real disagreement (7–24°).** This agrees with the 3D result and with the SynthPose experiment.
- **The left (non-signing) arm agrees to 1–3°.** It barely moves, though, so after offset removal this mostly shows a stable offset.

## Caveats

- **Sensitive to the camera fit.**
  - With the focal length free, the side camera drifts to a 4,000–5,700 px focal length (a trade-off between focal length and distance).
  - With the right arm left out of the fit, the side camera fit fails: the right arm is projected to the wrong side, and right-hand errors reach 93°.
  - The right-forearm RMS moved between 5° and 17° across fit variants.
  - A defensible version needs measured intrinsics, and either a calibration board or a camera fitted on a separate calibration movement (e.g. a T-pose or arm circles), not on the sign.
- **2D is blind to errors along each camera's line of sight.** A segment judged in one view can hide a depth error. A confirmatory version should require agreement in both views.
- **Sync** uses the lags from the 3D run.
- **No inference yet.** There is no Monte Carlo and no TOST: only the augmentation range.
