#!/usr/bin/env bash
# Compile src/BbTurtleBreakoutCrypto.java with HeadlessRunner and run one backtest.
#
#   tester/run.sh instrument=EURUSD period=ONE_HOUR mode=FULL from='2025-09-21 00:00' to='2026-09-24 23:59'
#
# Credentials: a demo account in ~/.config/jforex-tester/credentials.env
# (chmod 600), with lines JFOREX_USER=... and JFOREX_PASS=...
# Backtesting only: the runner refuses non-demo JNLP URLs.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$here")"
libs="${JFOREX_LIBS:-$HOME/JForex4/libs/demo/4.8.16}"
creds="${JFOREX_CREDENTIALS:-$HOME/.config/jforex-tester/credentials.env}"
build="$here/build"

[[ -f "$creds" ]] || { echo "missing $creds (JFOREX_USER=..., JFOREX_PASS=...)" >&2; exit 2; }
set -a; source "$creds"; set +a

cp="$(ls "$libs"/*.jar | grep -v -- '-sources\.jar$' | tr '\n' ':')"
mkdir -p "$build"
javac -nowarn -d "$build" -cp "$cp" "$root/src/BbTurtleBreakoutCrypto.java" "$here/HeadlessRunner.java"

cd "$root"
exec java ${JAVA_OPTS:--Xmx4g} -cp "$build:$cp" HeadlessRunner "$@"
