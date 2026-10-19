#!/usr/bin/env bash
# Task 6.3: USDJPY validation sample, gap off and on, on each timeframe (windows chosen in task 6.2).
set -u
cd "$(dirname "$0")/../.."
run() { # period mode from to [min_gap]
    local extra=(); [[ -n "${5:-}" ]] && extra=(p.minGap="$5")
    java/tester/run-breakout-trend.sh USDJPY "$1" "$2" "$3" "$4" "${extra[@]}" > "outputs/validation/run_${1}_${2}.out" 2>&1
    grep -h "HEADLESS_DONE" "outputs/validation/run_${1}_${2}.out"
}
run ONE_HOUR     TREND     '2015-01-02 00:00' '2015-08-01 00:00'
run ONE_HOUR     TREND_GAP '2015-01-02 00:00' '2015-08-01 00:00' 0.57
run FIFTEEN_MINS TREND     '2015-01-02 00:00' '2015-07-01 00:00'
run FIFTEEN_MINS TREND_GAP '2015-01-02 00:00' '2015-07-01 00:00' 0.53
run FOUR_HOURS   TREND     '2015-01-02 00:00' '2016-08-15 00:00'
run FOUR_HOURS   TREND_GAP '2015-01-02 00:00' '2016-08-15 00:00' 0.63
