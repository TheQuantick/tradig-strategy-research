#!/usr/bin/env bash
# Run MwS1Reference from the command line (no tester): selfcheck, run, dumpbars. See the class comment.
#   java/tester/ref.sh run /media/mchiuminatto/sdisk/dukascopy USDJPY 4h data/swaps/USDJPY_swaps.csv 2019-01-01T00:00 2020-12-31T17:00 outputs/validation/java.jsonl
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$(dirname "$here")")"
libs="${JFOREX_LIBS:-$HOME/JForex4/libs/demo/4.8.16}"
cp="$(ls "$libs"/*.jar | grep -v -- '-sources\.jar$' | tr '\n' ':')"
build="$here/build/ref"
mkdir -p "$build"
javac -nowarn -d "$build" -cp "$cp" "$root/java/src/MwS1Reference.java"
cd "$root"
exec java ${JAVA_OPTS:--Xmx4g} -cp "$build:$cp" MwS1Reference "$@"
