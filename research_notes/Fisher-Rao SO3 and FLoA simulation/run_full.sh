#!/bin/bash
# Full Fisher-Rao simulation: 2 and 3 px keypoint noise, 60 simulated takes per scenario, no hands,
# 5 processes at a time with OMP_NUM_THREADS=1 (8 cores; more processes made runs 3-4x slower).
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/../../backend" || exit 1
SCENARIOS=("null" "null, motion noise 1.5x" "const+margin" "sine rms=margin" "timing slip 200 ms")
for noise in 2 3; do
  for scenario in "${SCENARIOS[@]}"; do
    tag=$(echo "$scenario" | tr -c 'a-z0-9' '_')
    OMP_NUM_THREADS=1 ../.venv/bin/python -W ignore tools/simulate_conditional_equivalence.py \
      --noise-px "$noise" --seeds 60 --draws 200 --refits 40 --no-hands --only "$scenario" \
      --output "$HERE/full_${noise}px_${tag}.jsonl" > "$HERE/full_${noise}px_${tag}.log" 2>&1 &
  done
  wait  # one noise level (5 processes) at a time
done
echo "done"
