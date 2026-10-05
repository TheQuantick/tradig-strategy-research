#!/usr/bin/env bash
# Runs a holdout grid, one row at a time, in sheet order.
#
#   setsid nohup "$PWD/tester/run-holdout.sh" [first_row] [last_row] > outputs/messages-holdout-crypto/driver.out 2>&1 &
#
# Crypto strategy copy of the FX driver. Launch it by its ABSOLUTE path (as above, from this
# strategy's root): the watchdog finds it by that path, so it can never mistake the FX driver
# for this one.
#
# The sheet and log folder come from HOLDOUT_SHEET and HOLDOUT_OUT, defaulting to this
# strategy's docs/run-sheet-holdout-crypto.md and outputs/messages-holdout-crypto. last_row defaults to the sheet's
# last command row. Paths below name the defaults.
#
# Each row's command is taken verbatim from the sheet's Commands table. Before every row
# the build is checked (design D6): src/ and tester/ clean in git, and the .java sha256
# equal to the sheet's. Progress goes to outputs/messages-holdout/driver.status, one line
# per row; a row's tester output goes to outputs/messages-holdout/row<N>.run.out.
set -uo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
sheet="${HOLDOUT_SHEET:-docs/run-sheet-holdout-crypto.md}"
out="${HOLDOUT_OUT:-outputs/messages-holdout-crypto}"
status="$out/driver.status"
first="${1:-1}"
last="${2:-$(grep -cE '^\| [0-9]+ \| `tester/run.sh ' "$sheet")}"
mkdir -p "$out"

want_sha="$(grep -oE '\| sha256 +\| `[0-9a-f]{64}`' "$sheet" | grep -oE '[0-9a-f]{64}')"
export JAVA_OPTS="${JAVA_OPTS:--Xmx2g}"

for row in $(seq "$first" "$last"); do
    cmd="$(grep -E "^\| $row \| \`tester/run.sh " "$sheet" | sed -E 's/^\| [0-9]+ \| `(.*)` \|$/\1/')"
    if [[ -z "$cmd" ]]; then
        echo "$(date '+%F %T') row=$row ERROR no command in $sheet" >> "$status"; exit 1
    fi
    if [[ -n "$(git status --porcelain src/ tester/ | grep -v 'tester/run-holdout.sh')" ]]; then
        echo "$(date '+%F %T') row=$row STOP src/ or tester/ has uncommitted changes" >> "$status"; exit 1
    fi
    got_sha="$(sha256sum src/BbTurtleBreakoutCrypto.java | cut -d' ' -f1)"
    if [[ "$got_sha" != "$want_sha" ]]; then
        echo "$(date '+%F %T') row=$row STOP .java sha256 $got_sha != sheet $want_sha" >> "$status"; exit 1
    fi
    echo "$(date '+%F %T') row=$row START $cmd" >> "$status"
    eval "$cmd" > "$out/row$row.run.out" 2>&1
    rc=$?
    done_line="$(grep -E 'HEADLESS_DONE' "$out/row$row.run.out" | tail -1)"
    assertions="$(grep -E '^ASSERTIONS' "$out/row$row.run.out" | tail -1 | cut -d' ' -f1-2)"
    echo "$(date '+%F %T') row=$row END exit=$rc ${assertions:-ASSERTIONS missing} ${done_line:-HEADLESS_DONE missing}" >> "$status"
done
echo "$(date '+%F %T') DONE rows $first-$last" >> "$status"
