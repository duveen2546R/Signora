"""Operating characteristics of the Fisher-Rao timing and shape claims from the full simulation.

usage: python summarise_full.py [FOLDER]   (default: this folder's full_*px_*.jsonl)

Per noise level and scenario: how often each claim passes (P(EQUIVALENT)), and the distribution
of the timing statistic and its upper bound. A refused take counts as not equivalent.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent
rows = []
for path in sorted(folder.glob("full_*px_*.jsonl")):
    rows += [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
secondary = [r for r in rows if r.get("kind") == "secondary"]
refused = [r for r in rows if r.get("refused")]
groups = defaultdict(list)
for r in secondary:
    groups[(r["noise_px"], r["scenario"])].append(r)
refusals = defaultdict(int)
for r in refused:
    refusals[(r["noise_px"], r["scenario"])] += 1


def rate(items, pick, extra=0):
    return np.mean([pick(r) == "EQUIVALENT" for r in items] + [False] * extra)


def rms_claim(r, name):
    lo, hi = r["rms_claim"][name][1:]
    return "EQUIVALENT" if hi is not None and hi < 15 else "NOT"


print(f"{len(secondary)} takes, {len(refused)} refused (counted as not equivalent)\n")
print(f"{'noise':>5} {'scenario':26} {'n':>3} | {'P(timing EQ)':>12} {'timing ms med/p95':>18} {'upper med/p95':>14} | "
      f"{'P(shape EQ) R elbow':>19} {'P(RMS EQ) R elbow':>17} | {'P(shape EQ) all 9':>17}")
for (noise, label), items in sorted(groups.items()):
    extra = refusals[(noise, label)]
    timing = np.array([r["timing_ms"] for r in items if r["timing_ms"] is not None])
    upper = np.array([r["timing_ci_ms"][1] for r in items if r.get("timing_ci_ms")])
    all_shape = rate(items, lambda r: "EQUIVALENT" if all(v == "EQUIVALENT" for v in r["shape"].values()) else "NO", extra)
    print(f"{noise:5.1f} {label:26} {len(items) + extra:3d} | {rate(items, lambda r: r['timing'], extra):12.3f} "
          f"{np.median(timing):8.0f} / {np.percentile(timing, 95):6.0f} {np.median(upper):6.0f} / {np.percentile(upper, 95):5.0f} | "
          f"{rate(items, lambda r: r['shape'].get('right_elbow_flexion'), extra):19.3f} "
          f"{rate(items, lambda r: rms_claim(r, 'right_elbow_flexion'), extra):17.3f} | {all_shape:17.3f}")

# Timing margin: P(timing EQ) under the null and P(not EQ) under the 200 ms slip, for candidate margins
# (the upper bound against the margin; recomputed here from the stored bounds).
print("\ncandidate timing margin (ms): P(pass | no timing error) / P(pass | 200 ms slip)")
for noise in sorted({k[0] for k in groups}):
    null = [r for (n, s), items in groups.items() if n == noise and s.startswith("null") for r in items]
    slip = [r for (n, s), items in groups.items() if n == noise and s.startswith("timing slip") for r in items]
    line = f"  {noise:.0f} px:"
    for margin in (60, 80, 100, 120, 150):
        p_null = np.mean([r["timing_ci_ms"][1] < margin for r in null if r.get("timing_ci_ms")]) if null else float("nan")
        p_slip = np.mean([r["timing_ci_ms"][1] < margin for r in slip if r.get("timing_ci_ms")]) if slip else float("nan")
        line += f"  {margin}: {p_null:.2f}/{p_slip:.2f}"
    print(line)
