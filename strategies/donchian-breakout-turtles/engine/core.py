"""The simulation core: one numba event loop for runs F, U, R and the forced-entry test (design D3).

It implements the state machine of spec Section 3.7 and the intrabar order of Section 3.6, in
the order of the pseudocode of Section 12.1. For each 4h bar t, from the start bar to the last
bar used:

1. At the open of t: book a shadow exit signalled at the close of t-1; fill an E2 exit
   signalled at the close of t-1; fill an entry or a shadow decided at the close of t-1.
2. While a real position is open, resolve the bar on its 5-minute bars in time order (stop
   first, then adds), or on the 4h bar itself when it has no 5-minute bars.
3. Update an open shadow on the 4h bar: its fixed stop, then its channel exit at the close.
4. At the close of t: with a position open, decide E2 (or close it at the last bar, E3);
   when FLAT, decide entries by mode:
   - RULE: filtered (run F) or unfiltered (run U) breakouts and failsafes, with the Turtle
     skip-after-winner rule and shadows;
   - RANDOM: enter with probability p[t], direction from a fair coin (run R);
   - FORCED: enter exactly at the given (bar, direction) list (test 14(c)).

Everything after the entry decision is the same code in every mode. Prices: bid o, h, l, c
and ask oa, ha, la, ca. A long buys at the ask and sells at the bid; a short the reverse.

Outputs are fixed-size float64 tables; the column indices are the module constants below.
engine.run turns them into logs.
"""

from __future__ import annotations

import math

import numpy as np
from numba import njit

# Modes.
RULE, RANDOM, FORCED = 0, 1, 2

# Parameter vector indices.
PR_RHO, PR_EQ0, PR_ADX_THR, PR_STOP_N, PR_ADD_N, PR_MAX_UNITS, PR_LEV, PR_LOT, PR_COMM, PR_DD_STEP, \
    PR_DD_CUT, PR_START, PR_MIN_DIDX, PR_FILTERS, PR_N_FIXED = range(15)
N_PARAMS = 15

# Entry kinds.
K_BREAKOUT, K_FAILSAFE_SAME_BAR, K_FAILSAFE_SHADOW, K_RANDOM, K_FORCED = 1, 2, 3, 4, 5
# Exit reasons.
E1, E2, E3 = 1, 2, 3
# Skip kinds.
SK_SIZE0, SK_LEV_ENTRY, SK_WARMUP_N, SK_LEV_ADD = 1, 2, 3, 4
# Shadow end kinds.
SH_STOP, SH_E2, SH_DROP_FAILSAFE, SH_DROP_EOD = 1, 2, 3, 4
# States (logged in the transition table and per bar).
ST_FLAT, ST_SHADOW, ST_SHADOW_PENDING, ST_OPEN = 0, 1, 2, 3
# Transition events.
EV_ENTRY, EV_ENTRY_FAILSAFE_SHADOW, EV_SHADOW_OPEN, EV_SKIP_ENTRY, EV_SHADOW_STOP, EV_SHADOW_EXIT_SIGNAL, \
    EV_SHADOW_FILL, EV_SHADOW_DROP_EOD, EV_BO_IGNORED_SHADOW, EV_ADD, EV_ADD_SKIP, EV_E1, EV_E2, EV_E3 = range(1, 15)
# lastWinner sources.
LW_REAL, LW_SHADOW_STOP, LW_SHADOW_E2 = 1, 2, 3

# Position table columns.
(P_SIG, P_DIR, P_KIND, P_ENTRY_BAR, P_ENTRY_T, P_ENTRY_PX, P_N, P_U, P_VSIG, P_UNITS, P_REASON, P_EXIT_BAR,
 P_EXIT_T, P_EXIT_PX, P_VEXIT, P_EXIT_SPREAD, P_GROSS_Q, P_GROSS, P_COMM, P_SWAP, P_NET, P_R, P_RISK, P_EQ, P_ES,
 P_KDD, P_QSTAR, P_ADD_SKIPS, P_ADX_PASS, P_MID_PASS, P_LASTWIN, P_UNIT0, P_FALLBACK, P_HOLD_BARS, P_EXIT_J) = range(35)
NP_COLS = 35
# Unit table columns.
(UN_POS, UN_IDX, UN_BAR, UN_T, UN_PX, UN_SPREAD, UN_V, UN_NOTIONAL, UN_COMM_IN, UN_COMM_OUT, UN_SWAP, UN_GROSS_Q,
 UN_LEVEL, UN_STOP, UN_J) = range(15)
NU_COLS = 15
# Shadow table columns.
(SH_SIG, SH_DIR, SH_FILL_BAR, SH_FILL_T, SH_FILL, SH_N, SH_STOP_PX, SH_END_BAR, SH_END, SH_EXIT_PX, SH_WIN, SH_R,
 SH_ADX_PASS, SH_MID_PASS) = range(14)
NSH_COLS = 14
# Skip table columns.
SK_BAR, SK_KIND, SK_DIR, SK_U, SK_QSTAR, SK_VALUE = range(6)
NSK_COLS = 6
# Transition table columns.
TR_BAR, TR_EVENT, TR_FROM, TR_FROM_DIR, TR_FROM_UNITS, TR_TO, TR_TO_DIR, TR_TO_UNITS = range(8)
NTR_COLS = 8
# lastWinner change table columns.
LW_BAR, LW_VALUE, LW_SOURCE = range(3)
# Signal (lookahead) table columns: one row per entry or shadow decision.
SG_T, SG_CHAN_END, SG_ADX_END, SG_CLOSE_IDX, SG_DAILY_LAST, SG_FILL_T, SG_KIND = range(7)
NSG_COLS = 7
# Per-bar table columns.
B_EQ, B_STATE, B_UNITS, B_KDD, B_FALLBACK, B_FLAT_CLOSE, B_ANCHOR = range(7)
NB_COLS = 7


@njit(cache=True)
def _swap_credit(sw_t, cum, t_in, t_out):
    """USD credit per unit for rollovers R with t_in < R <= t_out."""
    return cum[np.searchsorted(sw_t, t_out, side="right")] - cum[np.searchsorted(sw_t, t_in, side="right")]


@njit(cache=True)
def _close_units(P, UN, p_row, p_units, p_dir, p_u, px, v_x, t_out, comm_rate, sw_t, cum):
    """Close every Unit of a position at px; fill each Unit's gross, exit commission and swap.
    Returns (gross in quote currency, entry commission, exit commission, swap cost in USD)."""
    gross_q = 0.0
    comm_in = 0.0
    comm_out = 0.0
    swap = 0.0
    u0 = int(P[p_row, P_UNIT0])
    for k in range(u0, u0 + p_units):
        gq = p_dir * p_u * (px - UN[k, UN_PX])
        UN[k, UN_GROSS_Q] = gq
        gross_q += gq
        co = comm_rate * p_u * px * v_x
        UN[k, UN_COMM_OUT] = co
        comm_out += co
        comm_in += UN[k, UN_COMM_IN]
        sw = -p_u * _swap_credit(sw_t, cum, UN[k, UN_T], t_out)
        UN[k, UN_SWAP] = sw
        swap += sw
    return gross_q, comm_in, comm_out, swap


@njit(cache=True)
def _book_exit(P, p_row, p_units, reason, bar, t_out, px, v_x, spread, gross_q, comm, swap, hold, j):
    gross = gross_q * v_x
    net = gross - comm - swap
    P[p_row, P_UNITS] = p_units; P[p_row, P_REASON] = reason; P[p_row, P_EXIT_BAR] = bar
    P[p_row, P_EXIT_T] = t_out; P[p_row, P_EXIT_PX] = px; P[p_row, P_VEXIT] = v_x
    P[p_row, P_EXIT_SPREAD] = spread; P[p_row, P_GROSS_Q] = gross_q; P[p_row, P_GROSS] = gross
    P[p_row, P_COMM] = comm; P[p_row, P_SWAP] = swap; P[p_row, P_NET] = net
    P[p_row, P_R] = net / P[p_row, P_RISK]; P[p_row, P_HOLD_BARS] = hold; P[p_row, P_EXIT_J] = j
    return gross


@njit(cache=True)
def _dd_steps(eq, anchor, step):
    if anchor <= 0.0:
        return 0
    dd = (anchor - eq) / anchor
    if dd < 0.0:
        dd = 0.0
    return int(math.floor(dd / step))


@njit(cache=True)
def simulate(t4, o, h, l, c, oa, ha, la, ca,
             hh10, ll10, hh20, ll20, hh55, ll55, mid55, adx1, didx, n_daily, chan_end, adx_end,
             m5s, m5e, t5, o5, h5, l5, oa5, ha5, la5,
             v_close, v_open, sw_t, cum_long, cum_short, year_first,
             params, mode, draws, p_enter, forced_dir):
    n = len(t4)
    H4 = 4 * 3_600_000
    rho = params[PR_RHO]
    eq0 = params[PR_EQ0]
    adx_thr = params[PR_ADX_THR]
    stop_k = params[PR_STOP_N]
    add_k = params[PR_ADD_N]
    max_units = int(params[PR_MAX_UNITS])
    lev = params[PR_LEV]
    lot = params[PR_LOT]
    comm_rate = params[PR_COMM]
    dd_step = params[PR_DD_STEP]
    dd_keep = 1.0 - params[PR_DD_CUT]
    start = int(params[PR_START])
    min_didx = int(params[PR_MIN_DIDX])
    filters_on = params[PR_FILTERS] != 0.0
    n_fixed = params[PR_N_FIXED]

    P = np.full((n, NP_COLS), np.nan)
    UN = np.full((4 * n, NU_COLS), np.nan)
    SH = np.full((n, NSH_COLS), np.nan)
    SK = np.full((2 * n, NSK_COLS), np.nan)
    TR = np.full((8 * n, NTR_COLS), np.nan)
    LW = np.full((2 * n, 3), np.nan)
    SG = np.full((2 * n, NSG_COLS), np.nan)
    B = np.full((n, NB_COLS), np.nan)
    npos = 0
    nun = 0
    nsh = 0
    nsk = 0
    ntr = 0
    nlw = 0
    nsg = 0

    cash = eq0
    anchor = eq0
    eq_last = eq0            # mark-to-market equity at the last 4h close
    last_winner = False

    # Real position.
    pos_open = False
    p_dir = 0
    p_units = 0
    p_n = 0.0
    p_u = 0.0
    p_last = 0.0
    p_stop = 0.0
    p_level = 0.0
    p_armed = True
    p_row = -1
    exit_next = False

    # Entry decided at a close, filled at the next open.
    pend_entry = False
    pe_dir = 0
    pe_kind = 0
    pe_sig = -1
    pe_n = 0.0
    pe_u = 0.0
    pe_vsig = 0.0
    pe_eq = 0.0
    pe_es = 0.0
    pe_kdd = 0
    pe_qstar = 0.0
    pe_adx_pass = 0.0
    pe_mid_pass = 0.0
    pe_sg = -1

    # Shadow.
    sh_open = False
    sh_pending_fill = False
    sh_exit_pending = False
    sh_dir = 0
    sh_fill = 0.0
    sh_stop = 0.0
    sh_row = -1
    sh_sg = -1

    last = n - 1
    for t in range(start, n):
        # ---------------- 1. At the open of t ----------------
        if sh_open and sh_exit_pending:
            px = o[t] if sh_dir == 1 else oa[t]
            win = sh_dir * (px - sh_fill) > 0.0
            SH[sh_row, SH_END_BAR] = t
            SH[sh_row, SH_END] = SH_E2
            SH[sh_row, SH_EXIT_PX] = px
            SH[sh_row, SH_WIN] = 1.0 if win else 0.0
            SH[sh_row, SH_R] = sh_dir * (px - sh_fill) / (stop_k * SH[sh_row, SH_N])
            TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_SHADOW_FILL; TR[ntr, TR_FROM] = ST_SHADOW_PENDING
            TR[ntr, TR_FROM_DIR] = 0; TR[ntr, TR_FROM_UNITS] = 0; TR[ntr, TR_TO] = ST_FLAT
            TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1
            last_winner = win
            LW[nlw, LW_BAR] = t; LW[nlw, LW_VALUE] = 1.0 if win else 0.0; LW[nlw, LW_SOURCE] = LW_SHADOW_E2; nlw += 1
            sh_open = False
            sh_exit_pending = False

        if pos_open and exit_next:
            # E2: close all Units at the open of t.
            px = o[t] if p_dir == 1 else oa[t]
            v_x = v_open[t]
            gross_q, comm_in, comm_out, swap = _close_units(P, UN, p_row, p_units, p_dir, p_u, px, v_x, t4[t],
                                                            comm_rate, sw_t, cum_long if p_dir == 1 else cum_short)
            gross = _book_exit(P, p_row, p_units, E2, t, t4[t], px, v_x, oa[t] - o[t], gross_q, comm_in + comm_out,
                               swap, t - P[p_row, P_ENTRY_BAR], -1)
            cash += gross - comm_out - swap
            TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_E2; TR[ntr, TR_FROM] = ST_OPEN
            TR[ntr, TR_FROM_DIR] = p_dir; TR[ntr, TR_FROM_UNITS] = p_units; TR[ntr, TR_TO] = ST_FLAT
            TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1
            last_winner = gross > 0.0
            LW[nlw, LW_BAR] = t; LW[nlw, LW_VALUE] = 1.0 if last_winner else 0.0; LW[nlw, LW_SOURCE] = LW_REAL; nlw += 1
            pos_open = False
            exit_next = False
            p_units = 0
            p_dir = 0

        if pend_entry:
            px = oa[t] if pe_dir == 1 else o[t]
            p_row = npos
            npos += 1
            P[p_row, P_SIG] = pe_sig; P[p_row, P_DIR] = pe_dir; P[p_row, P_KIND] = pe_kind
            P[p_row, P_ENTRY_BAR] = t; P[p_row, P_ENTRY_T] = t4[t]; P[p_row, P_ENTRY_PX] = px
            P[p_row, P_N] = pe_n; P[p_row, P_U] = pe_u; P[p_row, P_VSIG] = pe_vsig
            P[p_row, P_RISK] = stop_k * pe_n * pe_u * pe_vsig
            P[p_row, P_EQ] = pe_eq; P[p_row, P_ES] = pe_es; P[p_row, P_KDD] = pe_kdd; P[p_row, P_QSTAR] = pe_qstar
            P[p_row, P_ADD_SKIPS] = 0; P[p_row, P_ADX_PASS] = pe_adx_pass; P[p_row, P_MID_PASS] = pe_mid_pass
            P[p_row, P_LASTWIN] = 1.0 if last_winner else 0.0; P[p_row, P_UNIT0] = nun; P[p_row, P_FALLBACK] = 0
            v_in = v_open[t]
            UN[nun, UN_POS] = p_row; UN[nun, UN_IDX] = 1; UN[nun, UN_BAR] = t; UN[nun, UN_T] = t4[t]
            UN[nun, UN_PX] = px; UN[nun, UN_SPREAD] = oa[t] - o[t]; UN[nun, UN_V] = v_in
            UN[nun, UN_NOTIONAL] = pe_u * px * v_in; UN[nun, UN_COMM_IN] = comm_rate * pe_u * px * v_in
            UN[nun, UN_STOP] = px - pe_dir * stop_k * pe_n; UN[nun, UN_J] = -1
            cash -= UN[nun, UN_COMM_IN]
            nun += 1
            SG[pe_sg, SG_FILL_T] = t4[t]
            pos_open = True
            p_dir = pe_dir
            p_units = 1
            p_n = pe_n
            p_u = pe_u
            p_last = px
            p_stop = px - p_dir * stop_k * p_n
            p_level = px + p_dir * add_k * p_n
            p_armed = True
            exit_next = False
            pend_entry = False

        if sh_pending_fill:
            sh_fill = oa[t] if sh_dir == 1 else o[t]
            sh_stop = sh_fill - sh_dir * stop_k * SH[sh_row, SH_N]
            SH[sh_row, SH_FILL_BAR] = t; SH[sh_row, SH_FILL_T] = t4[t]; SH[sh_row, SH_FILL] = sh_fill
            SH[sh_row, SH_STOP_PX] = sh_stop
            SG[sh_sg, SG_FILL_T] = t4[t]
            sh_open = True
            sh_pending_fill = False

        # ---------------- 2. Intrabar resolution of a real position ----------------
        if pos_open:
            j0 = m5s[t]
            j1 = m5e[t]
            fallback = j1 <= j0
            if fallback:
                P[p_row, P_FALLBACK] += 1
                B[t, B_FALLBACK] = 1
            jj = j0
            nsteps = 1 if fallback else j1 - j0
            for step in range(nsteps):
                if fallback:
                    sob = o[t]; slb = l[t]; shb = h[t]; soa = oa[t]; sha = ha[t]; sla = la[t]; st = t4[t]
                    s_spread = oa[t] - o[t]
                    jj = -1
                else:
                    jj = j0 + step
                    sob = o5[jj]; slb = l5[jj]; shb = h5[jj]; soa = oa5[jj]; sha = ha5[jj]; sla = la5[jj]
                    st = t5[jj]
                    s_spread = oa5[jj] - o5[jj]
                stopped = False
                stop_px = 0.0
                # 1. Stop first.
                if p_dir == 1:
                    if sob <= p_stop:
                        stopped = True; stop_px = sob
                    elif slb <= p_stop:
                        stopped = True; stop_px = p_stop
                else:
                    if soa >= p_stop:
                        stopped = True; stop_px = soa
                    elif sha >= p_stop:
                        stopped = True; stop_px = p_stop
                if not stopped:
                    # Re-arm a rejected level once price has moved back through it on an earlier step.
                    if not p_armed:
                        if (p_dir == 1 and sla < p_level) or (p_dir == -1 and shb > p_level):
                            p_armed = True
                    else:
                        # 2. Then adds.
                        while p_units < max_units:
                            if p_dir == 1:
                                if soa >= p_level:
                                    apx = soa
                                elif sha >= p_level:
                                    apx = p_level
                                else:
                                    break
                            else:
                                if sob <= p_level:
                                    apx = sob
                                elif slb <= p_level:
                                    apx = p_level
                                else:
                                    break
                            v_add = v_close[t - 1]
                            if (p_units + 1) * p_u * apx * v_add > lev * eq_last:
                                SK[nsk, SK_BAR] = t; SK[nsk, SK_KIND] = SK_LEV_ADD; SK[nsk, SK_DIR] = p_dir
                                SK[nsk, SK_U] = p_u; SK[nsk, SK_QSTAR] = np.nan; SK[nsk, SK_VALUE] = p_level; nsk += 1
                                TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_ADD_SKIP; TR[ntr, TR_FROM] = ST_OPEN
                                TR[ntr, TR_FROM_DIR] = p_dir; TR[ntr, TR_FROM_UNITS] = p_units; TR[ntr, TR_TO] = ST_OPEN
                                TR[ntr, TR_TO_DIR] = p_dir; TR[ntr, TR_TO_UNITS] = p_units; ntr += 1
                                P[p_row, P_ADD_SKIPS] += 1
                                p_armed = False
                                break
                            UN[nun, UN_POS] = p_row; UN[nun, UN_IDX] = p_units + 1; UN[nun, UN_BAR] = t
                            UN[nun, UN_T] = st; UN[nun, UN_PX] = apx; UN[nun, UN_SPREAD] = s_spread
                            UN[nun, UN_V] = v_add; UN[nun, UN_NOTIONAL] = p_u * apx * v_add
                            UN[nun, UN_COMM_IN] = comm_rate * p_u * apx * v_add; UN[nun, UN_LEVEL] = p_level
                            UN[nun, UN_J] = jj
                            cash -= UN[nun, UN_COMM_IN]
                            TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_ADD; TR[ntr, TR_FROM] = ST_OPEN
                            TR[ntr, TR_FROM_DIR] = p_dir; TR[ntr, TR_FROM_UNITS] = p_units; TR[ntr, TR_TO] = ST_OPEN
                            TR[ntr, TR_TO_DIR] = p_dir; TR[ntr, TR_TO_UNITS] = p_units + 1; ntr += 1
                            p_units += 1
                            p_last = apx
                            p_stop = apx - p_dir * stop_k * p_n
                            p_level = apx + p_dir * add_k * p_n
                            UN[nun, UN_STOP] = p_stop
                            nun += 1
                            if (p_dir == 1 and slb <= p_stop) or (p_dir == -1 and sha >= p_stop):
                                stopped = True
                                stop_px = p_stop
                                break
                if stopped:
                    # E1: close all Units at the stop fill; V at the close of the fill bar.
                    v_x = v_close[t]
                    gross_q, comm_in, comm_out, swap = _close_units(P, UN, p_row, p_units, p_dir, p_u, stop_px, v_x,
                                                                    st, comm_rate, sw_t,
                                                                    cum_long if p_dir == 1 else cum_short)
                    gross = _book_exit(P, p_row, p_units, E1, t, st, stop_px, v_x, s_spread, gross_q,
                                       comm_in + comm_out, swap, t - P[p_row, P_ENTRY_BAR], jj)
                    cash += gross - comm_out - swap
                    TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_E1; TR[ntr, TR_FROM] = ST_OPEN
                    TR[ntr, TR_FROM_DIR] = p_dir; TR[ntr, TR_FROM_UNITS] = p_units; TR[ntr, TR_TO] = ST_FLAT
                    TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1
                    last_winner = gross > 0.0
                    LW[nlw, LW_BAR] = t; LW[nlw, LW_VALUE] = 1.0 if last_winner else 0.0
                    LW[nlw, LW_SOURCE] = LW_REAL; nlw += 1
                    pos_open = False
                    p_units = 0
                    p_dir = 0
                    break

        # ---------------- 3. Shadow on the 4h bar ----------------
        if sh_open and not sh_exit_pending:
            hit = (sh_dir == 1 and l[t] <= sh_stop) or (sh_dir == -1 and ha[t] >= sh_stop)
            if hit:
                SH[sh_row, SH_END_BAR] = t; SH[sh_row, SH_END] = SH_STOP; SH[sh_row, SH_EXIT_PX] = sh_stop
                SH[sh_row, SH_WIN] = 0.0; SH[sh_row, SH_R] = -1.0
                TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_SHADOW_STOP; TR[ntr, TR_FROM] = ST_SHADOW
                TR[ntr, TR_FROM_DIR] = 0; TR[ntr, TR_FROM_UNITS] = 0; TR[ntr, TR_TO] = ST_FLAT
                TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1
                last_winner = False
                LW[nlw, LW_BAR] = t; LW[nlw, LW_VALUE] = 0.0; LW[nlw, LW_SOURCE] = LW_SHADOW_STOP; nlw += 1
                sh_open = False
            elif (sh_dir == 1 and c[t] < ll10[t]) or (sh_dir == -1 and c[t] > hh10[t]):
                if t == last:
                    SH[sh_row, SH_END_BAR] = t; SH[sh_row, SH_END] = SH_DROP_EOD
                    TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_SHADOW_DROP_EOD; TR[ntr, TR_FROM] = ST_SHADOW
                    TR[ntr, TR_FROM_DIR] = 0; TR[ntr, TR_FROM_UNITS] = 0; TR[ntr, TR_TO] = ST_FLAT
                    TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1
                    sh_open = False
                else:
                    sh_exit_pending = True
                    TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_SHADOW_EXIT_SIGNAL; TR[ntr, TR_FROM] = ST_SHADOW
                    TR[ntr, TR_FROM_DIR] = 0; TR[ntr, TR_FROM_UNITS] = 0; TR[ntr, TR_TO] = ST_SHADOW_PENDING
                    TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1

        # ---------------- 4. At the close of t ----------------
        # Mark-to-market equity at the close.
        mtm = cash
        if pos_open:
            mark = c[t] if p_dir == 1 else ca[t]
            u0 = int(P[p_row, P_UNIT0])
            cum = cum_long if p_dir == 1 else cum_short
            for k in range(u0, u0 + p_units):
                mtm += p_dir * p_u * (mark - UN[k, UN_PX]) * v_close[t]
                mtm += p_u * _swap_credit(sw_t, cum, UN[k, UN_T], t4[t] + H4)
        if year_first[t]:
            anchor = mtm
        kdd = _dd_steps(mtm, anchor, dd_step)
        B[t, B_EQ] = mtm
        B[t, B_UNITS] = p_units if pos_open else 0
        B[t, B_KDD] = kdd
        B[t, B_ANCHOR] = anchor
        B[t, B_FLAT_CLOSE] = 0
        if pos_open:
            B[t, B_STATE] = ST_OPEN
        elif sh_open:
            B[t, B_STATE] = ST_SHADOW_PENDING if sh_exit_pending else ST_SHADOW
        else:
            B[t, B_STATE] = ST_FLAT
        eq_last = mtm

        if pos_open:
            if t == last:
                # E3: close all Units at this close.
                px = c[t] if p_dir == 1 else ca[t]
                v_x = v_close[t]
                gross_q, comm_in, comm_out, swap = _close_units(P, UN, p_row, p_units, p_dir, p_u, px, v_x,
                                                                t4[t] + H4, comm_rate, sw_t,
                                                                cum_long if p_dir == 1 else cum_short)
                gross = _book_exit(P, p_row, p_units, E3, t, t4[t] + H4, px, v_x, ca[t] - c[t], gross_q,
                                   comm_in + comm_out, swap, t - P[p_row, P_ENTRY_BAR] + 1, -1)
                cash += gross - comm_out - swap
                TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_E3; TR[ntr, TR_FROM] = ST_OPEN
                TR[ntr, TR_FROM_DIR] = p_dir; TR[ntr, TR_FROM_UNITS] = p_units; TR[ntr, TR_TO] = ST_FLAT
                TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1
                last_winner = gross > 0.0
                LW[nlw, LW_BAR] = t; LW[nlw, LW_VALUE] = 1.0 if last_winner else 0.0; LW[nlw, LW_SOURCE] = LW_REAL
                nlw += 1
                pos_open = False
                p_units = 0
                p_dir = 0
                B[t, B_EQ] = cash
            else:
                # E2 decision; breakouts and failsafes are ignored while a position is open.
                exit_next = (p_dir == 1 and c[t] < ll10[t]) or (p_dir == -1 and c[t] > hh10[t])
            continue

        if t == last:
            if sh_open:
                SH[sh_row, SH_END_BAR] = t; SH[sh_row, SH_END] = SH_DROP_EOD
                TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_SHADOW_DROP_EOD
                TR[ntr, TR_FROM] = ST_SHADOW_PENDING if sh_exit_pending else ST_SHADOW
                TR[ntr, TR_FROM_DIR] = 0; TR[ntr, TR_FROM_UNITS] = 0; TR[ntr, TR_TO] = ST_FLAT
                TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1
                sh_open = False
            continue

        B[t, B_FLAT_CLOSE] = 1
        state_now = ST_FLAT
        if sh_open:
            state_now = ST_SHADOW_PENDING if sh_exit_pending else ST_SHADOW

        # Entry decision when FLAT.
        dirn = 0
        kind = 0
        adx_pass = 1.0 if adx1[t] > adx_thr else 0.0
        go_shadow = False
        drop_shadow = False
        if mode == RULE:
            gate = adx1[t] > adx_thr or not filters_on
            bo = 0
            if gate and c[t] > hh20[t] and (c[t] > mid55[t] or not filters_on):
                bo = 1
            elif gate and c[t] < ll20[t] and (c[t] < mid55[t] or not filters_on):
                bo = -1
            fs = 0
            if gate and c[t] > hh55[t]:
                fs = 1
            elif gate and c[t] < ll55[t]:
                fs = -1
            if sh_open:
                if fs != 0:
                    dirn = fs
                    kind = K_FAILSAFE_SHADOW
                    drop_shadow = True
                elif bo != 0:
                    TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_BO_IGNORED_SHADOW; TR[ntr, TR_FROM] = state_now
                    TR[ntr, TR_FROM_DIR] = 0; TR[ntr, TR_FROM_UNITS] = 0; TR[ntr, TR_TO] = state_now
                    TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1
            elif bo != 0:
                if not last_winner:
                    dirn = bo
                    kind = K_BREAKOUT
                elif fs == bo:
                    dirn = bo
                    kind = K_FAILSAFE_SAME_BAR
                else:
                    dirn = bo
                    go_shadow = True
        elif mode == RANDOM:
            if draws[t, 0] < p_enter[t]:
                dirn = 1 if draws[t, 1] < 0.5 else -1
                kind = K_RANDOM
        else:
            if forced_dir[t] != 0:
                dirn = forced_dir[t]
                kind = K_FORCED

        if dirn == 0:
            continue

        mid_pass = 1.0 if (dirn == 1 and c[t] > mid55[t]) or (dirn == -1 and c[t] < mid55[t]) else 0.0
        d = didx[t]
        if d < min_didx:
            SK[nsk, SK_BAR] = t; SK[nsk, SK_KIND] = SK_WARMUP_N; SK[nsk, SK_DIR] = dirn; SK[nsk, SK_U] = 0
            SK[nsk, SK_QSTAR] = np.nan; SK[nsk, SK_VALUE] = d; nsk += 1
            TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_SKIP_ENTRY; TR[ntr, TR_FROM] = state_now
            TR[ntr, TR_FROM_DIR] = 0; TR[ntr, TR_FROM_UNITS] = 0; TR[ntr, TR_TO] = state_now
            TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1
            continue
        nn = n_fixed if n_fixed == n_fixed else n_daily[d]

        SG[nsg, SG_T] = t; SG[nsg, SG_CHAN_END] = chan_end[t]; SG[nsg, SG_ADX_END] = adx_end[t]
        SG[nsg, SG_CLOSE_IDX] = t; SG[nsg, SG_DAILY_LAST] = d; SG[nsg, SG_FILL_T] = -1
        SG[nsg, SG_KIND] = 2 if go_shadow else 1

        if go_shadow:
            sh_row = nsh
            nsh += 1
            SH[sh_row, SH_SIG] = t; SH[sh_row, SH_DIR] = dirn; SH[sh_row, SH_N] = nn
            SH[sh_row, SH_ADX_PASS] = adx_pass; SH[sh_row, SH_MID_PASS] = mid_pass
            sh_sg = nsg
            nsg += 1
            sh_dir = dirn
            sh_pending_fill = True
            sh_exit_pending = False
            TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_SHADOW_OPEN; TR[ntr, TR_FROM] = ST_FLAT
            TR[ntr, TR_FROM_DIR] = 0; TR[ntr, TR_FROM_UNITS] = 0; TR[ntr, TR_TO] = ST_SHADOW
            TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1
            continue

        # Size the first Unit at this close.
        v_sig = v_close[t]
        es = mtm
        cap = anchor * dd_keep ** kdd
        if cap < es:
            es = cap
        dv = nn * v_sig
        qstar = rho * es / dv
        u = lot * math.floor(rho * es / (lot * dv))
        skip_kind = 0
        if u <= 0.0:
            skip_kind = SK_SIZE0
        elif u * c[t] * v_sig > lev * mtm:
            skip_kind = SK_LEV_ENTRY
        if skip_kind != 0:
            # A sizing skip changes nothing: no shadow, no lastWinner change, an open shadow is kept.
            SK[nsk, SK_BAR] = t; SK[nsk, SK_KIND] = skip_kind; SK[nsk, SK_DIR] = dirn; SK[nsk, SK_U] = u
            SK[nsk, SK_QSTAR] = qstar; SK[nsk, SK_VALUE] = u * c[t] * v_sig; nsk += 1
            TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_SKIP_ENTRY; TR[ntr, TR_FROM] = state_now
            TR[ntr, TR_FROM_DIR] = 0; TR[ntr, TR_FROM_UNITS] = 0; TR[ntr, TR_TO] = state_now
            TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_TO_UNITS] = 0; ntr += 1
            continue

        if drop_shadow:
            SH[sh_row, SH_END_BAR] = t; SH[sh_row, SH_END] = SH_DROP_FAILSAFE
            sh_open = False
            sh_exit_pending = False
        TR[ntr, TR_BAR] = t
        TR[ntr, TR_EVENT] = EV_ENTRY_FAILSAFE_SHADOW if drop_shadow else EV_ENTRY
        TR[ntr, TR_FROM] = state_now; TR[ntr, TR_FROM_DIR] = 0; TR[ntr, TR_FROM_UNITS] = 0
        TR[ntr, TR_TO] = ST_OPEN; TR[ntr, TR_TO_DIR] = dirn; TR[ntr, TR_TO_UNITS] = 1; ntr += 1
        pend_entry = True
        pe_dir = dirn
        pe_kind = kind
        pe_sig = t
        pe_n = nn
        pe_u = u
        pe_vsig = v_sig
        pe_eq = mtm
        pe_es = es
        pe_kdd = kdd
        pe_qstar = qstar
        pe_adx_pass = adx_pass
        pe_mid_pass = mid_pass
        pe_sg = nsg
        nsg += 1

    return (P[:npos], UN[:nun], SH[:nsh], SK[:nsk], TR[:ntr], LW[:nlw], SG[:nsg], B)



# --- Python side: frozen parameters, input bundle and the call into the loop ----------------------

from dataclasses import asdict, dataclass, field  # noqa: E402


@dataclass(frozen=True)
class Params:
    """The frozen values of spec Section 9. Tests may override them; research runs never do."""

    rho: float = 0.01
    equity0: float = 50_000.0
    adx_threshold: float = 20.0
    stop_n: float = 2.0
    add_n: float = 0.5
    max_units: int = 4
    leverage_cap: float = 20.0
    lot: float = 1_000.0
    commission: float = 0.000035
    dd_step: float = 0.10
    dd_cut: float = 0.20
    start_bar: int = 300
    min_daily_index: int = 149          # 150 completed daily bars: indices 0 .. 149
    filters_on: bool = True
    n_fixed: float | None = None        # tests only: a fixed N instead of the daily N

    def vector(self) -> np.ndarray:
        v = np.empty(N_PARAMS)
        v[PR_RHO] = self.rho; v[PR_EQ0] = self.equity0; v[PR_ADX_THR] = self.adx_threshold
        v[PR_STOP_N] = self.stop_n; v[PR_ADD_N] = self.add_n; v[PR_MAX_UNITS] = self.max_units
        v[PR_LEV] = self.leverage_cap; v[PR_LOT] = self.lot; v[PR_COMM] = self.commission
        v[PR_DD_STEP] = self.dd_step; v[PR_DD_CUT] = self.dd_cut; v[PR_START] = self.start_bar
        v[PR_MIN_DIDX] = self.min_daily_index; v[PR_FILTERS] = 1.0 if self.filters_on else 0.0
        v[PR_N_FIXED] = np.nan if self.n_fixed is None else self.n_fixed
        return v

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class Inputs:
    """Every array the loop reads, for one pair on one 4h grid."""

    t4: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    oa: np.ndarray
    ha: np.ndarray
    la: np.ndarray
    ca: np.ndarray
    hh10: np.ndarray
    ll10: np.ndarray
    hh20: np.ndarray
    ll20: np.ndarray
    hh55: np.ndarray
    ll55: np.ndarray
    mid55: np.ndarray
    adx1: np.ndarray
    didx: np.ndarray
    n_daily: np.ndarray
    chan_end: np.ndarray
    adx_end: np.ndarray
    m5s: np.ndarray
    m5e: np.ndarray
    t5: np.ndarray
    o5: np.ndarray
    h5: np.ndarray
    l5: np.ndarray
    oa5: np.ndarray
    ha5: np.ndarray
    la5: np.ndarray
    v_close: np.ndarray
    v_open: np.ndarray
    sw_t: np.ndarray
    cum_long: np.ndarray
    cum_short: np.ndarray
    year_first: np.ndarray
    meta: dict = field(default_factory=dict)

    ORDER = ("t4", "o", "h", "l", "c", "oa", "ha", "la", "ca", "hh10", "ll10", "hh20", "ll20", "hh55", "ll55",
             "mid55", "adx1", "didx", "n_daily", "chan_end", "adx_end", "m5s", "m5e", "t5", "o5", "h5", "l5",
             "oa5", "ha5", "la5", "v_close", "v_open", "sw_t", "cum_long", "cum_short", "year_first")

    def arrays(self) -> tuple:
        return tuple(getattr(self, k) for k in self.ORDER)


def year_first_flags(t4: np.ndarray) -> np.ndarray:
    """True on the first 4h bar of each UTC calendar year present in t4."""
    years = t4.astype("datetime64[ms]").astype("datetime64[Y]")
    flags = np.zeros(len(t4), dtype=np.bool_)
    flags[1:] = years[1:] != years[:-1]
    return flags


@dataclass
class Result:
    positions: np.ndarray
    units: np.ndarray
    shadows: np.ndarray
    skips: np.ndarray
    transitions: np.ndarray
    last_winner: np.ndarray
    signals: np.ndarray
    bars: np.ndarray


def run(inputs: Inputs, params: Params = Params(), mode: int = RULE, draws: np.ndarray | None = None,
        p_enter: np.ndarray | None = None, forced_dir: np.ndarray | None = None) -> Result:
    n = len(inputs.t4)
    draws = np.zeros((1, 2)) if draws is None else draws
    p_enter = np.zeros(1) if p_enter is None else p_enter
    forced_dir = np.zeros(1, dtype=np.int64) if forced_dir is None else forced_dir.astype(np.int64)
    if mode == RANDOM and (draws.shape[0] != n or p_enter.shape[0] != n):
        raise ValueError("RANDOM needs draws (n, 2) and p_enter (n,)")
    if mode == FORCED and forced_dir.shape[0] != n:
        raise ValueError("FORCED needs forced_dir (n,)")
    out = simulate(*inputs.arrays(), params.vector(), mode, draws, p_enter, forced_dir)
    return Result(*out)
