#!/usr/bin/env bash
# Run java/jforex/MwStudy3Native (the native follow-up of the study 3 strategy) in the headless JForex tester.
#
#   java/tester/ref-study3-native.sh <S2_0|S2_0G> '<from UTC yyyy-MM-dd HH:mm>' '<to UTC>' [p.field=value ...]
#
# Real orders, all ticks. Logs go to outputs/study3/native/. Compiled alone (JForex jars only) into its own build
# folder, so a tester that is running from another build folder is not disturbed.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
java_root="$(dirname "$here")"
root="$(dirname "$java_root")"
libs="${JFOREX_LIBS:-$HOME/JForex4/libs/demo/4.8.16}"
creds="${JFOREX_CREDENTIALS:-$HOME/.config/jforex-tester/credentials.env}"
build="$here/build/ref-study3-native"

[[ -f "$creds" ]] || { echo "missing $creds (JFOREX_USER=..., JFOREX_PASS=...)" >&2; exit 2; }
set -a; source "$creds"; set +a

cp="$(ls "$libs"/*.jar | grep -v -- '-sources\.jar$' | tr '\n' ':')"
mkdir -p "$build"
javac -nowarn -proc:none -d "$build" -cp "$cp" "$java_root/jforex/MwStudy3Native.java"
javac -nowarn -proc:none -d "$build" -cp "$build:$cp" "$here/HeadlessRunner.java"

version="${1:?version}"; from="${2:?from}"; to="${3:?to}"; shift 3
cd "$root"
exec java ${JAVA_OPTS:--Xmx4g} -cp "$build:$cp" HeadlessRunner strategy=MwStudy3Native instrument=USDJPY period=ONE_HOUR \
    from="$from" to="$to" out=outputs/study3/native tag="native_${version}" loading=ALL_TICKS p.version="$version" "$@"
