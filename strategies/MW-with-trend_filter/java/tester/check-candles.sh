#!/usr/bin/env bash
# Export JForex's own 1h and 4h candles for each pair (task 2.7), then compare with the aggregated bar files:
#
#   java/tester/check-candles.sh ['2016-02-01 00:00' '2016-04-01 00:00'] [PAIR ...]
#
# The default window spans the US and EU daylight-saving changes of 2016. Exports go to outputs/aggregation-check/.
# Uncached old ticks for the tester window can stall the tester (tick server 202, fallback 429): set TESTER_FROM.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
java_root="$(dirname "$here")"
root="$(dirname "$java_root")"
libs="${JFOREX_LIBS:-$HOME/JForex4/libs/demo/4.8.16}"
creds="${JFOREX_CREDENTIALS:-$HOME/.config/jforex-tester/credentials.env}"
build="$here/build/check-candles"
[[ -f "$creds" ]] || { echo "missing $creds (JFOREX_USER=..., JFOREX_PASS=...)" >&2; exit 2; }
set -a; source "$creds"; set +a
cp="$(ls "$libs"/*.jar | grep -v -- '-sources\.jar$' | tr '\n' ':')"
mkdir -p "$build"
javac -nowarn -proc:none -d "$build" -cp "$cp" "$java_root/jforex/CandleExporter.java"
javac -nowarn -proc:none -d "$build" -cp "$build:$cp" "$here/HeadlessRunner.java"

from="${1:-2016-02-01 00:00}"; to="${2:-2016-04-01 00:00}"; shift $(( $# >= 2 ? 2 : $# ))
pairs=("$@"); [[ ${#pairs[@]} -gt 0 ]] || pairs=(EURUSD USDJPY GBPUSD AUDUSD NZDUSD USDCAD USDCHF EURGBP EURJPY AUDJPY NZDJPY)
# the tester window starts after the export window (history only serves closed candles before the simulated clock);
# TESTER_FROM='yyyy-MM-dd HH:mm' puts it on a day whose ticks are already cached (no tick downloads)
start="${TESTER_FROM:-$(date -u -d "${to} UTC + 3 days" '+%Y-%m-%d 00:00')}"; end="$(date -u -d "${start} UTC + 2 hours" '+%Y-%m-%d %H:%M')"
cd "$root"
for pair in "${pairs[@]}"; do
    java ${JAVA_OPTS:--Xmx2g} -cp "$build:$cp" HeadlessRunner strategy=CandleExporter instrument="$pair" \
        from="$start" to="$end" out=outputs/headless tag="candles" loading=ALL_TICKS \
        p.exportFrom="$from" p.exportTo="$to" p.outDir=outputs/aggregation-check > "outputs/aggregation-check/run_${pair}.out" 2>&1 || true
    grep -h "RUN_SUMMARY strategy=CandleExporter" outputs/headless/CandleExporter_"$pair"_*candles*.log | tail -1
done
uv run python -m engine.check_aggregation --from "$from" --to "$to" "${pairs[@]}"
