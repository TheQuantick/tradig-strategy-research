#!/usr/bin/env bash
# Compile java/src/*.java with HeadlessRunner and run one strategy in the tester.
#
#   java/tester/run.sh strategy=StatArbKalman instrument=EURJPY period=FOUR_HOURS \
#       from='2026-03-02 00:00' to='2026-08-31 23:59' p.instrumentA=EURJPY p.instrumentB=GBPJPY
#
# Copied from strategies/bb-mean-reversion/java/tester/run.sh (tag bb-mr-freeze),
# itself from the Donchian and MW studies; compiles this folder's classes and
# writes outputs under strategies/statistic-arbitrage/.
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
