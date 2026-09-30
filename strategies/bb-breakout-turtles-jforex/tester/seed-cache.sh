#!/usr/bin/env bash
# Copy cached history for one instrument from the GUI's cache into the
# headless runner's own cache, so the two never share cache.lck.
#
#   tester/seed-cache.sh EURUSD 2024 2025 2026
set -euo pipefail

src="${JFOREX_GUI_CACHE:-$HOME/JForex4/.cache}"
dst="${JFOREX_HEADLESS_CACHE:-$HOME/JForex4/.cache-headless}"
inst="$1"; shift

mkdir -p "$dst/$inst"
for d in intraperiod pragcache "$@"; do
    [[ -d "$src/$inst/$d" ]] && rsync -a "$src/$inst/$d" "$dst/$inst/"
done
du -sh "$dst/$inst"
