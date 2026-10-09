#!/usr/bin/env bash
# Run MwS2Reference from the command line (no tester): selfcheck, run. See the class comment.
#   java/tester/ref-s2.sh selfcheck tests/vectors/s2
#   java/tester/ref-s2.sh run /media/mchiuminatto/sdisk/dukascopy USDJPY 4h data/swaps/USDJPY_swaps.csv 2015-01-01T00:00 2021-01-01T00:00 outputs/s2/validation/java_USDJPY_4h.jsonl
# Compiles the frozen MwS1Reference alongside, unchanged (design D6).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$(dirname "$here")")"
libs="${JFOREX_LIBS:-$HOME/JForex4/libs/demo/4.8.16}"
cp="$(ls "$libs"/*.jar | grep -v -- '-sources\.jar$' | tr '\n' ':')"
build="$here/build/ref-s2"
mkdir -p "$build"
javac -nowarn -d "$build" -cp "$cp" "$root/java/src/MwS1Reference.java" "$root/java/src/MwS2Reference.java"
cd "$root"
exec java ${JAVA_OPTS:--Xmx4g} -cp "$build:$cp" MwS2Reference "$@"
