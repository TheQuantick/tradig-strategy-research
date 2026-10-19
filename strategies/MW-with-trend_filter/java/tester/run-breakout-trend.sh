#!/usr/bin/env bash
# Run java/jforex/MwBreakoutTrend in the headless JForex tester (task 5.2).
#
#   java/tester/run-breakout-trend.sh <INSTRUMENT> <PERIOD> <NONE|TREND|TREND_GAP> '<from UTC yyyy-MM-dd HH:mm>' '<to UTC>' [p.field=value ...]
#
# Example: java/tester/run-breakout-trend.sh USDJPY ONE_HOUR TREND '2016-03-01 00:00' '2016-03-31 23:59'
#          java/tester/run-breakout-trend.sh USDJPY ONE_HOUR TREND_GAP '...' '...' p.minGap=0.031
#
# Real orders, all ticks. Logs go to outputs/headless/. Compiled alone (JForex jars only) into its own build folder.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
java_root="$(dirname "$here")"
root="$(dirname "$java_root")"
libs="${JFOREX_LIBS:-$HOME/JForex4/libs/demo/4.8.16}"
creds="${JFOREX_CREDENTIALS:-$HOME/.config/jforex-tester/credentials.env}"
build="$here/build/run-breakout-trend"
[[ -f "$creds" ]] || { echo "missing $creds (JFOREX_USER=..., JFOREX_PASS=...)" >&2; exit 2; }
set -a; source "$creds"; set +a
cp="$(ls "$libs"/*.jar | grep -v -- '-sources\.jar$' | tr '\n' ':')"
mkdir -p "$build"
javac -nowarn -proc:none -d "$build" -cp "$cp" "$java_root/jforex/MwBreakoutTrend.java"
javac -nowarn -proc:none -d "$build" -cp "$build:$cp" "$here/HeadlessRunner.java"

instrument="${1:?instrument}"; period="${2:?period}"; mode="${3:?mode}"; from="${4:?from}"; to="${5:?to}"; shift 5
cd "$root"
exec java ${JAVA_OPTS:--Xmx4g} -cp "$build:$cp" HeadlessRunner strategy=MwBreakoutTrend instrument="$instrument" \
    period="$period" from="$from" to="$to" out=outputs/headless tag="${mode}" loading=ALL_TICKS p.mode="$mode" "$@"
