#!/bin/sh
# Full Fisher-Rao run: 2 and 3 px, 60 takes per scenario, no hands, 5 processes (OMP_NUM_THREADS=1).
cd "$(dirname "$0")/../../backend" || exit 1
OUT="../research_notes/Fisher-Rao SO3 and FLoA simulation"
for noise in 2 3; do
  for scenario in "null" "null, motion noise 1.5x" "const+margin" "sine rms=margin" "timing slip 200 ms"; do
    tag=$(echo "$scenario" | tr -c 'a-z0-9' '_')
    printf '%s\t%s\t%s\n' "$noise" "$scenario" "$tag"
  done
done | xargs -P 5 -L 1 sh -c 'OMP_NUM_THREADS=1 ../.venv/bin/python -W ignore tools/simulate_conditional_equivalence.py --noise-px "$0" --seeds 60 --draws 200 --refits 40 --no-hands --only "$1" --output "'"$OUT"'/full_${0}px_$2.jsonl" > "'"$OUT"'/full_${0}px_$2.log" 2>&1' 
