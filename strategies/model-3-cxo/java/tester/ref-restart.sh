#!/usr/bin/env bash
# Test-only (TOM-16): run CxoNative in the headless tester as if it restarted with its own position open.
#
#   java/tester/ref-restart.sh <S2_0|S2_0G> '<from UTC yyyy-MM-dd HH:mm>' '<to UTC>' [p.seedDir=1|-1] [p.field=value ...]
#
# CxoRestartSeed opens cxost3n_1 at start, then CxoNative runs unchanged. Logs go to outputs/restart/.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
java_root="$(dirname "$here")"
root="$(dirname "$java_root")"
libs="${JFOREX_LIBS:-$HOME/JForex4/libs/demo/4.8.16}"
creds="${JFOREX_CREDENTIALS:-$HOME/.config/jforex-tester/credentials.env}"
build="$here/build/ref-restart"

[[ -f "$creds" ]] || { echo "missing $creds (JFOREX_USER=..., JFOREX_PASS=...)" >&2; exit 2; }
set -a; source "$creds"; set +a

cp="$(ls "$libs"/*.jar | grep -v -- '-sources\.jar$' | tr '\n' ':')"
mkdir -p "$build"
javac -nowarn -proc:none -d "$build" -cp "$cp" "$java_root/jforex/CxoNative.java" "$here/CxoRestartSeed.java"
javac -nowarn -proc:none -d "$build" -cp "$build:$cp" "$here/HeadlessRunner.java"

version="${1:?version}"; from="${2:?from}"; to="${3:?to}"; shift 3
cd "$root"
exec java ${JAVA_OPTS:--Xmx4g} -cp "$build:$cp" HeadlessRunner strategy=CxoRestartSeed instrument=USDJPY period=ONE_HOUR \
    from="$from" to="$to" out=outputs/restart tag="restart_${version}" loading=ALL_TICKS p.version="$version" "$@"
