#!/usr/bin/env bash
# Run java/jforex/MwStudy3Strategy (study 3, design D7) in the headless JForex tester through HeadlessRunner.
#
#   java/tester/ref-study3.sh selfcheck
#       the shared vectors (tests/vectors/study3) through JForex's SMA and ATR, nothing else
#   java/tester/ref-study3.sh bars [S2_0G|S2_0] [p.field=value ...]
#       BARS mode: 1h candles from 2013-07-01 00:00 UTC (the export's first bar) to 2021-03-01 New York, no orders, historical swaps;
#       the tester window starts after them (IHistory serves only candles closed before the simulated clock)
#   java/tester/ref-study3.sh ticks <S2_0|S2_0G> '<from UTC yyyy-MM-dd HH:mm>' '<to UTC>' [p.field=value ...]
#       TICKS mode: real orders, all ticks, warm-up from the export's first bar (2013-07-01 00:00 UTC)
#
# Logs go to outputs/study3/validation/ (selfcheck, bars) or outputs/study3/ticks/ (ticks).
# Compiles the strategy alone (with the JForex jars only) into its own build folder, so a running tester that loads
# classes from java/tester/build/ is not disturbed.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
java_root="$(dirname "$here")"
root="$(dirname "$java_root")"
libs="${JFOREX_LIBS:-$HOME/JForex4/libs/demo/4.8.16}"
creds="${JFOREX_CREDENTIALS:-$HOME/.config/jforex-tester/credentials.env}"
build="$here/build/ref-study3"

[[ -f "$creds" ]] || { echo "missing $creds (JFOREX_USER=..., JFOREX_PASS=...)" >&2; exit 2; }
set -a; source "$creds"; set +a

cp="$(ls "$libs"/*.jar | grep -v -- '-sources\.jar$' | tr '\n' ':')"
mkdir -p "$build"
javac -nowarn -proc:none -d "$build" -cp "$cp" "$java_root/jforex/MwStudy3Strategy.java"
javac -nowarn -proc:none -d "$build" -cp "$build:$cp" "$here/HeadlessRunner.java"

mode="${1:?usage: ref-study3.sh selfcheck | bars [version] | ticks <version> <from> <to> [p.x=y ...]}"
shift
cd "$root"
run() { exec java ${JAVA_OPTS:--Xmx4g} -cp "$build:$cp" HeadlessRunner strategy=MwStudy3Strategy instrument=USDJPY period=ONE_HOUR "$@"; }
case "$mode" in
  selfcheck)
    run from='2021-03-02 00:00' to='2021-03-02 00:59' out=outputs/study3/validation tag=selfcheck \
        p.fillMode=BARS p.vectorDir=tests/vectors/study3 p.selfCheckOnly=true ;;
  bars)
    version="${1:-S2_0G}"; shift || true
    run from='2021-03-02 00:00' to='2021-03-02 00:59' out=outputs/study3/validation tag="bars_${version}" \
        p.fillMode=BARS p.version="$version" p.vectorDir=tests/vectors/study3 p.warmupFromNy=2013-06-30T20:00 \
        p.barsEndNy=2021-03-01T00:00 p.swapsCsv=data/swaps/USDJPY_swaps.csv "$@" ;;
  ticks)
    version="${1:?version}"; from="${2:?from}"; to="${3:?to}"; shift 3
    run from="$from" to="$to" out=outputs/study3/ticks tag="ticks_${version}" loading=ALL_TICKS \
        p.fillMode=TICKS p.version="$version" p.vectorDir=tests/vectors/study3 p.warmupFromNy=2013-06-30T20:00 "$@" ;;
  *) echo "unknown mode $mode" >&2; exit 2 ;;
esac
