#!/usr/bin/env bash
# The 12 JForex validation runs of spec jforex-validation (task 7.3), one at a time, headless, every tick,
# run F, sized from 50,000 USD (sizingEquity) with a 1,000,000 USD deposit so the fixed-size positions
# never run out of margin (positions do not compound; see the validation report). Logs go to
# outputs/validation/logs/. A pair and timeframe whose log already ends with RUN_SUMMARY is skipped, so the
# script can be re-run after a failure; a run cut short (it still prints RUN_SUMMARY from onStop) must have its
# log moved away first, and engine/validate.py reports its bar coverage.
#
#   java/tester/validation_runs.sh [PAIR ...]
set -uo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$(dirname "$here")")"
out="outputs/validation/logs"
cd "$root"
mkdir -p "$out"

pairs=("${@:-EURUSD USDJPY EURGBP}")
# timeframe  period         from                to
runs=(
  "1h  ONE_HOUR     2019-01-01_00:00 2021-12-31_23:59"
  "4h  FOUR_HOURS   2019-01-01_00:00 2021-12-31_23:59"
  "15m FIFTEEN_MINS 2020-01-01_00:00 2021-12-31_23:59"
  "5m  FIVE_MINS    2021-01-01_00:00 2021-12-31_23:59"
)

for pair in ${pairs[*]}; do
  for r in "${runs[@]}"; do
    read -r tf period from to <<<"$r"
    tag="val_${tf}"
    done_log=$(grep -l '^RUN_SUMMARY' "$out"/BbMeanReversionAdx_"${pair}"_"${period}"_"${tag}"_*.log 2>/dev/null | head -n 1)
    if [[ -n "$done_log" ]]; then
      echo "SKIP $pair $tf: $done_log"
      continue
    fi
    echo "RUN $pair $tf $(date -u +%H:%M:%S)"
    "$here/run.sh" strategy=BbMeanReversionAdx instrument="$pair" period="$period" from="${from/_/ }" to="${to/_/ }" \
      deposit=1000000 out="$out" tag="$tag" > "$out/${pair}_${tf}.out" 2>&1
    grep -h HEADLESS_DONE "$out/${pair}_${tf}.out" || echo "NO_HEADLESS_DONE $pair $tf"
  done
done
echo "ALL_DONE"
