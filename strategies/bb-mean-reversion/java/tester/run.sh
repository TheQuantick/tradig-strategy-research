#!/usr/bin/env bash
# Compile java/src/*.java with HeadlessRunner and run one strategy in the tester.
#
#   java/tester/run.sh strategy=BarExporter instrument=USDJPY from='2023-01-01 00:00' to='2023-01-31 23:59' p.outDir=data/export
#
# Copied from strategies/donchian-breakout-turtles/java/tester/run.sh (tag
# donchian-freeze), itself from MW-patterns-forex; compiles
# this folder's classes and writes outputs under this folder.
#
# Credentials: a demo account in ~/.config/jforex-tester/credentials.env
# (chmod 600), with lines JFOREX_USER=... and JFOREX_PASS=...
# Backtesting only: the runner refuses non-demo JNLP URLs.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
java_root="$(dirname "$here")"
root="$(dirname "$java_root")"
libs="${JFOREX_LIBS:-$HOME/JForex4/libs/demo/4.8.16}"
creds="${JFOREX_CREDENTIALS:-$HOME/.config/jforex-tester/credentials.env}"
build="$here/build"

[[ -f "$creds" ]] || { echo "missing $creds (JFOREX_USER=..., JFOREX_PASS=...)" >&2; exit 2; }
set -a; source "$creds"; set +a

cp="$(ls "$libs"/*.jar | grep -v -- '-sources\.jar$' | tr '\n' ':')"
mkdir -p "$build"
shopt -s nullglob
javac -nowarn -d "$build" -cp "$cp" "$java_root"/src/*.java "$here"/*.java

cd "$root"
exec java ${JAVA_OPTS:--Xmx4g} -cp "$build:$cp" HeadlessRunner "$@"
