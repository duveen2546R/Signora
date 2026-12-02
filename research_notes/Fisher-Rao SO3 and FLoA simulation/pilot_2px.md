# Pilot: Fisher–Rao timing/shape, SO(3) orientation, functional LoA (2 px, 20 takes per scenario)

Run 2026-11-02 with `tools/simulate_conditional_equivalence.py --noise-px 2 --seeds 10 --draws 200
--refits 40` in two processes (seeds 0–9 and 10–19, `OMP_NUM_THREADS=1`), every simulated take with
hand MCPs (`hand_keypoints=True`). Raw rows: `pilot_2px.jsonl` (one `kind: secondary` row per take,
plus the usual per-angle rows). Provisional margins: shape 15°, timing 100 ms (weighted RMS shift),
orientation 15°. Motion: `MotionCaptureFbx/action.fbx`.

## Scenarios

| scenario | what the video truth differs by |
|---|---|
| null | nothing (2 px AR(1) detector noise only) |
| null, motion noise 1.5× | detector noise 1.5× higher while signing than at rest |
| const+margin | right elbow flexion +15° from sign onset |
| sine rms=margin | right elbow flexion ±21° sine, RMS 15° |
| timing slip 200 ms | the whole body drifts up to 200 ms late mid-sign and back (sin²) |
| right hand turned +margin | right hand rotated 15° about the trunk's vertical axis from sign onset |

## P(EQUIVALENT)

| scenario | timing | R elbow shape | R hand SO(3) | L hand SO(3) | secondary IUT | confirmatory RMS (R elbow) |
|---|---|---|---|---|---|---|
| null | 1.00 | 1.00 | 0.00 | 0.05 | 0.00 | 0.93 (all angles) |
| null, motion noise 1.5× | 1.00 | 0.90 | 0.00 | 0.00 | 0.00 | 0.84 (all angles) |
| const+margin | 1.00 | 0.10 | 0.00 | 0.10 | 0.00 | 0.10 |
| const+margin, 1.5× | 0.95 | 0.05 | 0.00 | 0.00 | 0.00 | 0.05 |
| sine rms=margin | 1.00 | 0.00 | 0.00 | 0.05 | 0.00 | 0.05 |
| timing slip 200 ms | 0.05 | 1.00 | 0.00 | 0.00 | 0.00 | 0.93 (all angles) |
| right hand turned +margin | 1.00 | 1.00 | 0.00 | 0.10 | 0.00 | 0.96 (all angles) |

Medians: weighted RMS shift 34 ms (upper bound 47) with no timing error, 98 ms (upper 112) with the
200 ms slip; hand-in-trunk RMS geodesic 15.9° right / 12.6° left with no orientation error.

## Reading

- **Timing works as intended.** No false timing failures without a slip; the 200 ms local slip is
  caught in 19/20 takes. A constant delay cannot be tested at all: the global wrist-speed
  synchronisation absorbs it (a 60 ms constant delay moved `fbx_lag_s` by ~60 ms in development).
- **Shape separates timing from pose.** The timing slip leaves the elbow shape claim passing 20/20,
  while a real pose error at the margin is rejected 18/20–20/20 — the same operating
  characteristic as the confirmatory RMS claim at its boundary (10% at the constant margin with
  n = 20, 95% CI roughly 1–32%; needs more takes to pin down).
- **Hand SO(3) has no power at 15°.** Detector noise alone puts the hand frame at 13–16° RMS at
  2 px (20–23° with 1.5× motion noise); the index–pinky MCP baseline is only ~5–8 cm. The claim
  almost never passes even without any error, so as a co-primary it would make every take fail
  the intersection–union (secondary IUT: 0/20 in every scenario). A +15° hand turn raises the
  right-hand RMS from 15.9° to 21.2°, so the measure does respond; it is the noise floor that is
  too high.
- **Upper-arm SO(3) depends on the sign.** In the simulated take the elbows stay bent and the
  right upper arm passes 20/20; in real After/Action takes one elbow is straight for most of the
  sign and the measure cannot be judged. Its hold offset is never estimable (straight arm at rest).

## Not yet covered

3 px noise, more seeds (≥ 60 per scenario for type I error at the boundary), the FLoA coverage on
full simulated takes (unit-tested only), and a hand-orientation margin or hand-keypoint protocol
(higher resolution / closer camera) under which the SO(3) hand measure could reach power.
