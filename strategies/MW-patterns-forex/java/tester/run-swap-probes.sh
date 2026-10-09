#!/usr/bin/env bash
# Swap probe on the eleven pairs (task 3.3): one long and one short run per pair over a window
# whose ticks are in the headless cache. The tester applies current swap rates to every date
# (run sheet 2.3), so any window gives the pair's markup and triple-swap weekday.
#
#   java/tester/run-swap-probes.sh            (from the strategy folder)
#
# Output: data/swaps/probe/{PAIR}/{PAIR}_{LONG|SHORT}_swaps.csv; tester logs in outputs/headless/.
set -uo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
cd "$(dirname "$(dirname "$here")")"

# pair  from (GMT)          to (GMT)
plan=(
  "EURUSD 2026-08-03 01:00 2026-08-31 23:59"
  "USDJPY 2026-08-03 01:00 2026-08-31 23:59"
  "GBPUSD 2026-08-03 01:00 2026-08-31 23:59"
  "EURGBP 2026-08-03 01:00 2026-08-31 23:59"
  "AUDJPY 2026-08-03 01:00 2026-08-31 23:59"
  "AUDUSD 2026-08-03 01:00 2026-08-31 23:59"
  "USDCAD 2026-08-03 01:00 2026-08-31 23:59"
  "USDCHF 2026-09-01 01:00 2026-09-28 23:59"
  "EURJPY 2026-09-01 01:00 2026-09-03 23:59"
  "NZDJPY 2026-09-01 01:00 2026-09-03 23:59"
  "NZDUSD 2020-11-02 01:00 2020-11-30 23:59"
)

status=0
for row in "${plan[@]}"; do
  read -r pair d0 t0 d1 t1 <<<"$row"
  for side in LONG SHORT; do
    if [[ -s "data/swaps/probe/$pair/${pair}_${side}_swaps.csv" ]]; then
      echo "SKIP $pair $side (already probed)"; continue
    fi
    timeout 1800 "$here/run.sh" strategy=SwapProbe instrument="$pair" from="$d0 $t0" to="$d1 $t1" \
      loading=TICKS_WITH_TIME_INTERVAL tickInterval=60000 p.side="$side" p.outDir="data/swaps/probe/$pair" \
      tag=probe >/dev/null 2>&1
    rc=$?
    echo "PROBE $pair $side exit=$rc rows=$(($(wc -l <"data/swaps/probe/$pair/${pair}_${side}_swaps.csv" 2>/dev/null || echo 1) - 1))"
    [[ $rc -eq 0 ]] || status=1
  done
done
exit $status
