# Fisher–Rao timing and shape: full simulation

*2026-12-03. 600 simulated two-phone takes of `MotionCaptureFbx/action.fbx`: 2 and 3 px of keypoint
noise × 5 scenarios × 60 takes, 200 Monte Carlo draws, 40 calibration refits, no hands
(`research_notes/Fisher-Rao SO3 and FLoA simulation/run_full.sh`, raw rows `full_*px_*.jsonl`,
summary `summarise_full.py`). None was refused.*

## Scenarios

| scenario | what the simulated video differs by |
|---|---|
| null | nothing but detector noise |
| null, motion noise 1.5× | noise 1.5× higher while signing than at rest |
| const+margin | right elbow flexion +15° from sign onset (the margin) |
| sine rms=margin | right elbow ±21° sine, RMS 15° |
| timing slip 200 ms | the body drifts up to 200 ms late mid-sign and back (weighted RMS shift ≈ 95–100 ms) |

## Results

| noise | scenario | P(timing EQ) at 100 ms | timing ms, median / 95th pct | P(shape EQ) R elbow | P(RMS EQ) R elbow |
|---|---|---|---|---|---|
| 2 px | null | 1.00 | 34 / 50 | 1.00 | 1.00 |
| 2 px | null, motion noise 1.5× | 0.97 | 43 / 63 | 0.92 | 1.00 |
| 2 px | const+margin | 1.00 | 34 / 49 | 0.07 | 0.12 |
| 2 px | sine rms=margin | 1.00 | 39 / 59 | 0.05 | 0.08 |
| 2 px | timing slip 200 ms | 0.10 | 96 / 112 | 1.00 | 1.00 |
| 3 px | null | 0.97 | 43 / 64 | 0.92 | 1.00 |
| 3 px | null, motion noise 1.5× | 0.90 | 52 / 80 | 0.68 | 1.00 |
| 3 px | const+margin | 0.97 | 44 / 68 | 0.07 | 0.05 |
| 3 px | sine rms=margin | 0.98 | 47 / 68 | 0.00 | 0.05 |
| 3 px | timing slip 200 ms | 0.03 | 100 / 118 | 1.00 | 1.00 |

**Timing margin**, as P(pass | no timing error) / P(pass | 200 ms slip), with the upper bound
against the margin:

| margin | 2 px | 3 px |
|---|---|---|
| 80 ms | 0.97 / 0.00 | 0.82 / 0.00 |
| **90 ms** | **0.97 / 0.00** | **0.90 / 0.00** |
| 95 ms | 0.98 / 0.02 | 0.93 / 0.02 |
| 100 ms | 0.98 / 0.10 | 0.93 / 0.03 |
| 120 ms | 1.00 / 0.80 | 0.99 / 0.48 |

**Shape vs RMS under no error**, all nine angles (median upper bound, shape / RMS):

| angle | 2 px | 3 px |
|---|---|---|
| elbows | 7–8° / 5° | 10–11° / 7–8° |
| shoulders, trunk | 3–5° / 2–5° | 4–7° / 3–7° |
| wrists | 13–14° / 12–13° | 19–20° / 18–19° |

Passing all nine with no error:
- on shape: 57% (2 px) and 0% (3 px);
- on RMS: 75% (2 px) and 0% (3 px).

The wrists limit both claims at 3 px.

## Conclusions

1. **The timing claim works.**
   - At a **90 ms** margin (on the FBX-speed-weighted RMS local shift), true agreement passes in 97% of
     takes at 2 px and 90% at 3 px (90–97% with motion noise).
   - A ~100 ms weighted slip never passes (0/120).
   - At 100 ms, the boundary slip passes 3–10% of the time (10% at 2 px, above the nominal 5%), so 90 ms
     is the safer pre-registration. 95 ms is a defensible alternative (2% false pass).
2. **The shape claim behaves correctly, but adds no power over RMS here.**
   - Errors at the margin pass on shape in 0–7% of takes, near the nominal 5% (n = 60).
   - A pure timing slip leaves shape passing (1.00), as designed.
   - But in this motion the slip did not break the RMS claim either (1.00), and shape's bounds are
     2–3° wider than RMS's, because re-aligning every draw adds variability. At 3 px with motion noise,
     shape passes true agreement only 68% of the time, against 100% for RMS.
   - On real takes shape rescued After's right elbow (11.6° after alignment against an RMS failure), so
     it is useful as a diagnostic. As a required co-primary claim it would cost power without adding
     protection.
3. **The wrist angles, not the new claims, limit a full pass at 3 px.** Hand precision remains the
   priority.

## Recommendation for pre-registration

- **Add timing as a pre-registered group** with a margin of **90 ms** on the weighted RMS local shift.
  Place it after the trunk and shoulders, before the elbows, or last before the handshape (to decide
  in the pre-registration).
- **Keep shape as a reported diagnostic**, not a required claim. Reconsider if real takes show
  timing-driven RMS failures that shape resolves.
- Commit the change to `equivalence_margins.json` before analysing the next take.
