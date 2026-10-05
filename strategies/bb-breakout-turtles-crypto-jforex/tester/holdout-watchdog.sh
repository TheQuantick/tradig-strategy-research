#!/usr/bin/env bash
# Watches tester/run-holdout.sh and restarts the current row when its run stalls.
#
#   setsid nohup systemd-inhibit --what=sleep:idle --mode=block --who="TSR-9 holdout" \
#       --why="12 backtests running" tester/holdout-watchdog.sh > outputs/messages-holdout/watchdog.out 2>&1 &
#
# A row is stalled when its backtest JVM is alive but the row's strategy log has not been
# written for STALL_MIN minutes. That is what a lost data connection looks like (2026-10-03:
# `Connection reset` at 12:34, then ~100 s per hour of ticks and no log writes for hours).
# On a stall the watchdog stops the driver and the JVM, renames the row's partial files to
# `*.partial-stalled-<time>`, and relaunches the driver from that row. At most MAX_RESTARTS
# per row; after that it stops the grid and says so. It exits when the driver finishes.
# Run under systemd-inhibit as above, it also holds the sleep block for the whole grid.
# The sheet and log folder come from HOLDOUT_SHEET and HOLDOUT_OUT, as in run-holdout.sh;
# relaunched drivers inherit them.
set -uo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
sheet="${HOLDOUT_SHEET:-docs/run-sheet-holdout-crypto.md}"
out="${HOLDOUT_OUT:-outputs/messages-holdout-crypto}"
export HOLDOUT_SHEET="$sheet" HOLDOUT_OUT="$out"
status="$out/driver.status"
STALL_MIN="${STALL_MIN:-20}"
MAX_RESTARTS="${MAX_RESTARTS:-3}"
declare -A restarts

log() { echo "$(date '+%F %T') WATCHDOG $*" >> "$status"; }
# Crypto strategy copy: the driver is matched by its absolute path, and the JVM by this
# strategy's tester/build on its classpath, so FX processes are never matched.
driver_pid() { ps -eo pid,args | awk -v d="$root/tester/run-holdout.sh" '$2=="bash" && $3==d {print $1}' | head -1; }
java_pids() { ps -eo pid,comm,args | awk -v b="$root/tester/build" '$2=="java" && /HeadlessRunner/ && index($0, b) {print $1}'; }

log "started (stall after ${STALL_MIN} min without log writes, max ${MAX_RESTARTS} restarts per row)"
while true; do
    sleep 60
    if grep -q " DONE rows " "$status" && [[ -z "$(driver_pid)" ]]; then
        log "grid finished; exiting"
        exit 0
    fi
    dpid="$(driver_pid)"
    if [[ -z "$dpid" ]]; then
        if grep -qE " STOP | ERROR " <(tail -1 "$status"); then
            log "driver stopped itself ($(tail -1 "$status" | cut -c1-80)); exiting"
            exit 1
        fi
        continue
    fi
    row="$(grep -E ' row=[0-9]+ START ' "$status" | tail -1 | sed -E 's/.* row=([0-9]+) START .*/\1/')"
    [[ -z "$row" ]] && continue
    flag="$(grep -E "^\| $row \| \`tester/run.sh " "$sheet" | grep -oE 'tag=row[0-9]+-(ON|OFF)' | cut -d= -f2)"
    slog="$(ls -t "$out"/*_"$flag"_*.log 2>/dev/null | head -1)"
    [[ -z "$slog" || -z "$(java_pids)" ]] && continue
    idle=$(( ( $(date +%s) - $(stat -c %Y "$slog") ) / 60 ))
    (( idle < STALL_MIN )) && continue

    n=$(( ${restarts[$row]:-0} + 1 ))
    restarts[$row]=$n
    log "row=$row STALLED: $(basename "$slog") not written for ${idle} min; restart $n of ${MAX_RESTARTS}"
    kill "$dpid" 2>/dev/null
    sleep 1
    for p in $(java_pids); do kill "$p" 2>/dev/null; done
    sleep 5
    stamp="$(date '+%H%M')"
    mv "$slog" "$slog.partial-stalled-$stamp"
    [[ -f "$out/row$row.run.out" ]] && mv "$out/row$row.run.out" "$out/row$row.run.out.partial-stalled-$stamp"
    if (( n > MAX_RESTARTS )); then
        log "row=$row gave up after ${MAX_RESTARTS} restarts; grid stopped"
        exit 1
    fi
    setsid nohup "$root/tester/run-holdout.sh" "$row" >> "$out/driver.out" 2>&1 < /dev/null &
    log "row=$row relaunched driver from row $row"
done
