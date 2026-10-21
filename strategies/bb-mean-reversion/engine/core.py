"""The simulation core: one numba event loop for runs F, U, R and the forced-entry test (design D3).

It implements the state machine of spec Section 3.7 and the intrabar order of Section 3.6, in the
order of the pseudocode of Section 12.1. For each traded bar t, from the start bar to the last bar
used:

1. At the open of t: fill an E4 exit signalled at the close of t-1 (everything still open closes
   at the open: a long sells at the bid, a short buys back at the ask); fill an entry decided at
   the close of t-1 (both halves at the open: a long buys at the ask, a short sells at the bid).
2. While a half is open, walk the 5-minute bars of t in time order, with the target levels of bar
   t-1 (half A: MID[t-1]; half B: UB[t-1] for a long, LB[t-1] for a short). Per 5-minute bar:
   stop first (gap at the open, then the extreme), then target 1, then target 2. A bar with no
   5-minute bars is resolved on itself. On the 5-minute run each bar is its own single step.
3. At the close of t: mark equity to market. With a position open, decide E4 (ADX[t] > 30, run F
   only) or close it at the last bar (E5). When FLAT, decide an entry by mode:
   - RULE: the band re-entry of spec Section 3.3, with the ADX < 25 filter on (run F) or off (U);
   - RANDOM: with ADX[t] < 25 and draws[t] < p_enter[t], toward the middle band (run R);
   - FORCED: exactly the given direction per bar (the "Same management" test).
   The size is 1% of the starting equity at the stop, capped at 20x that equity, floored to 2,000 units.
   It does not compound (user decision, 2026-10-20); compound = True sizes from the mark-to-market
   equity instead, as spec rev. 3 did.

Everything after the entry decision is the same code in every mode. Prices: bid o, h, l, c and ask
oa, ha, la, ca of the traded bars; 5-minute bid o5, h5, l5 and ask oa5, ha5, la5.

Outputs are fixed-size float64 tables; the column indices are the module constants below. With
full = False only the position and half tables are written (run R replays).
engine.run turns them into logs.
"""

from __future__ import annotations

import math

import numpy as np
from numba import njit

# Modes.
RULE, RANDOM, FORCED = 0, 1, 2

# Parameter vector indices.
(PR_RHO, PR_EQ0, PR_ADX_IN, PR_ADX_OUT, PR_STOP_K, PR_LEV, PR_LOT, PR_COMM, PR_START, PR_FILTER,
 PR_SIZE_FIXED, PR_BAR_MS, PR_FULL, PR_CAP, PR_COMPOUND) = range(15)
N_PARAMS = 15

# Entry kinds.
K_RULE, K_RANDOM, K_FORCED = 1, 2, 3
# Exit reasons (per half).
E1, E2, E3, E4, E5 = 1, 2, 3, 4, 5
EXIT_NAMES = {E1: "E1_STOP", E2: "E2_TARGET1", E3: "E3_TARGET2", E4: "E4_ADX", E5: "END_OF_DATA"}
# Halves.
HALF_A, HALF_B = 0, 1
# States.
ST_FLAT, ST_OPEN_AB, ST_OPEN_B, ST_OPEN_A = 0, 1, 2, 3
# Transition events.
EV_ENTRY, EV_SKIP, EV_T1, EV_T2, EV_E1, EV_E4, EV_E5, EV_IGNORED = range(1, 9)

# Position table columns.
(P_SIG, P_DIR, P_KIND, P_ENTRY_BAR, P_ENTRY_T, P_ENTRY_PX, P_ATR, P_D, P_STOP, P_U, P_VSIG, P_EQ, P_Q_RISK,
 P_Q_LEV, P_CAPPED, P_RISK, P_ADX, P_ENTRY_SPREAD, P_VIN, P_GROSS, P_COMM, P_SWAP, P_NET, P_R, P_EXIT_BAR,
 P_EXIT_T, P_SAMEBAR, P_FALLBACK, P_A_FIRST, P_ESIZE) = range(30)
NP_COLS = 30
# Half table columns (two rows per position, half A first).
(HF_POS, HF_HALF, HF_REASON, HF_EXIT_BAR, HF_EXIT_T, HF_EXIT_PX, HF_VEXIT, HF_EXIT_SPREAD, HF_GROSS_Q, HF_GROSS,
 HF_COMM_IN, HF_COMM_OUT, HF_SWAP, HF_NET, HF_R, HF_EXIT_J, HF_HOLD_BARS, HF_LEVEL) = range(18)
NHF_COLS = 18
# Skip table columns.
SK_BAR, SK_DIR, SK_Q, SK_EQ = range(4)
NSK_COLS = 4
# Transition table columns.
TR_BAR, TR_EVENT, TR_FROM, TR_FROM_DIR, TR_TO, TR_TO_DIR, TR_POS, TR_HALF, TR_STOP = range(9)
NTR_COLS = 9
# Target-level table columns: one row per traded bar walked with a position open.
LV_K, LV_SRC, LV_POS, LV_T1, LV_T2 = range(5)
NLV_COLS = 5
# Signal (lookahead) table columns: one row per entry decision (filled or skipped).
SG_T, SG_BAND_END, SG_ADX_END, SG_ATR_END, SG_TRIG_LO, SG_TRIG_HI, SG_FILL_T, SG_DIR, SG_POS = range(9)
NSG_COLS = 9
# Per-bar table columns.
B_EQ, B_STATE, B_FLAT_CLOSE, B_ADX_OK, B_RAW_SIG, B_SAMEBAR, B_FALLBACK = range(7)
NB_COLS = 7


@njit(cache=True)
def _swap_credit(sw_t, cum, t_in, t_out):
    """USD credit per unit for rollovers R with t_in < R <= t_out."""
    return cum[np.searchsorted(sw_t, t_out, side="right")] - cum[np.searchsorted(sw_t, t_in, side="right")]


@njit(cache=True)
def _raw_signal(t, c, h, l, mid, ub, lb):
    """Band re-entry direction at the close of t, without the ADX filter: +1, -1 or 0."""
    if c[t] > lb[t] and c[t] < mid[t] and (l[t] <= lb[t] or c[t - 1] <= lb[t - 1]):
        return 1
    if c[t] < ub[t] and c[t] > mid[t] and (h[t] >= ub[t] or c[t - 1] >= ub[t - 1]):
        return -1
    return 0


@njit(cache=True)
def _close_half(P, HF, p_row, half, reason, bar, t_out, px, v_x, spread, j, level, comm_rate, sw_t, cum):
    """Close one half at px; fill its row and return the cash change (gross - exit commission - swap)."""
    r = 2 * p_row + half
    d = P[p_row, P_DIR]
    hu = P[p_row, P_U] / 2.0
    gq = d * hu * (px - P[p_row, P_ENTRY_PX])
    gross = gq * v_x
    co = comm_rate * hu * px * v_x
    sw = -hu * _swap_credit(sw_t, cum, P[p_row, P_ENTRY_T], t_out)
    ci = HF[r, HF_COMM_IN]
    net = gross - ci - co - sw
    HF[r, HF_REASON] = reason; HF[r, HF_EXIT_BAR] = bar; HF[r, HF_EXIT_T] = t_out; HF[r, HF_EXIT_PX] = px
    HF[r, HF_VEXIT] = v_x; HF[r, HF_EXIT_SPREAD] = spread; HF[r, HF_GROSS_Q] = gq; HF[r, HF_GROSS] = gross
    HF[r, HF_COMM_OUT] = co; HF[r, HF_SWAP] = sw; HF[r, HF_NET] = net; HF[r, HF_R] = net / P[p_row, P_RISK]
    HF[r, HF_EXIT_J] = j; HF[r, HF_LEVEL] = level
    eb = P[p_row, P_ENTRY_BAR]
    HF[r, HF_HOLD_BARS] = bar - eb if reason == E4 else bar - eb + 1
    return gross - co - sw


@njit(cache=True)
def _finish(P, HF, p_row):
    """Position totals once both halves are closed."""
    a = 2 * p_row
    b = a + 1
    P[p_row, P_GROSS] = HF[a, HF_GROSS] + HF[b, HF_GROSS]
    P[p_row, P_COMM] = HF[a, HF_COMM_IN] + HF[a, HF_COMM_OUT] + HF[b, HF_COMM_IN] + HF[b, HF_COMM_OUT]
    P[p_row, P_SWAP] = HF[a, HF_SWAP] + HF[b, HF_SWAP]
    P[p_row, P_NET] = HF[a, HF_NET] + HF[b, HF_NET]
    P[p_row, P_R] = P[p_row, P_NET] / P[p_row, P_RISK]
    if HF[a, HF_EXIT_T] > HF[b, HF_EXIT_T]:
        P[p_row, P_EXIT_BAR] = HF[a, HF_EXIT_BAR]; P[p_row, P_EXIT_T] = HF[a, HF_EXIT_T]
    else:
        P[p_row, P_EXIT_BAR] = HF[b, HF_EXIT_BAR]; P[p_row, P_EXIT_T] = HF[b, HF_EXIT_T]


@njit(cache=True)
def _state(a_open, b_open):
    if a_open and b_open:
        return ST_OPEN_AB
    if b_open:
        return ST_OPEN_B
    if a_open:
        return ST_OPEN_A
    return ST_FLAT


@njit(cache=True)
def simulate(t0, o, h, l, c, oa, ha, la, ca, mid, ub, lb, adx, atr,
             m5s, m5e, t5, o5, h5, l5, oa5, ha5, la5,
             v_close, v_open, sw_t, cum_long, cum_short,
             params, mode, draws, p_enter, forced_dir):
    n = len(t0)
    rho = params[PR_RHO]
    eq0 = params[PR_EQ0]
    adx_in = params[PR_ADX_IN]
    adx_out = params[PR_ADX_OUT]
    stop_k = params[PR_STOP_K]
    lev = params[PR_LEV]
    lot = params[PR_LOT]
    comm_rate = params[PR_COMM]
    start = int(params[PR_START])
    filter_on = params[PR_FILTER] != 0.0
    size_fixed = params[PR_SIZE_FIXED]
    bar_ms = int(params[PR_BAR_MS])
    full = params[PR_FULL] != 0.0
    cap = int(params[PR_CAP]) if params[PR_CAP] > 0 else n
    compound = params[PR_COMPOUND] != 0.0

    nf = n if full else 1
    P = np.full((cap, NP_COLS), np.nan)
    HF = np.full((2 * cap, NHF_COLS), np.nan)
    SK = np.full((nf, NSK_COLS), np.nan)
    TR = np.full((4 * nf, NTR_COLS), np.nan)
    LV = np.full((nf, NLV_COLS), np.nan)
    SG = np.full((nf, NSG_COLS), np.nan)
    B = np.full((nf, NB_COLS), np.nan)
    npos = 0
    nsk = 0
    ntr = 0
    nlv = 0
    nsg = 0
    overflow = False

    cash = eq0
    pos_open = False
    a_open = False
    b_open = False
    p_dir = 0
    p_row = -1
    p_stop = 0.0
    exit_next = False

    pend = False
    pe_dir = 0
    pe_kind = 0
    pe_sig = -1
    pe_atr = 0.0
    pe_u = 0.0
    pe_vsig = 0.0
    pe_eq = 0.0
    pe_qr = 0.0
    pe_ql = 0.0
    pe_es = 0.0
    pe_sg = -1

    last = n - 1
    for t in range(start, n):
        # ---------------- 1. At the open of t ----------------
        if pos_open and exit_next:
            px = o[t] if p_dir == 1 else oa[t]
            cum = cum_long if p_dir == 1 else cum_short
            frm = _state(a_open, b_open)
            if a_open:
                cash += _close_half(P, HF, p_row, HALF_A, E4, t, t0[t], px, v_open[t], oa[t] - o[t], -1, np.nan,
                                    comm_rate, sw_t, cum)
            if b_open:
                cash += _close_half(P, HF, p_row, HALF_B, E4, t, t0[t], px, v_open[t], oa[t] - o[t], -1, np.nan,
                                    comm_rate, sw_t, cum)
            if full:
                TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_E4; TR[ntr, TR_FROM] = frm; TR[ntr, TR_FROM_DIR] = p_dir
                TR[ntr, TR_TO] = ST_FLAT; TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_POS] = p_row; TR[ntr, TR_HALF] = -1
                TR[ntr, TR_STOP] = p_stop; ntr += 1
            _finish(P, HF, p_row)
            pos_open = False
            a_open = False
            b_open = False
            exit_next = False
            p_dir = 0

        if pend:
            px = oa[t] if pe_dir == 1 else o[t]
            p_row = npos
            npos += 1
            dd = stop_k * pe_atr
            P[p_row, P_SIG] = pe_sig; P[p_row, P_DIR] = pe_dir; P[p_row, P_KIND] = pe_kind
            P[p_row, P_ENTRY_BAR] = t; P[p_row, P_ENTRY_T] = t0[t]; P[p_row, P_ENTRY_PX] = px
            P[p_row, P_ATR] = pe_atr; P[p_row, P_D] = dd; P[p_row, P_STOP] = px - pe_dir * dd
            P[p_row, P_U] = pe_u; P[p_row, P_VSIG] = pe_vsig; P[p_row, P_EQ] = pe_eq
            P[p_row, P_Q_RISK] = pe_qr; P[p_row, P_Q_LEV] = pe_ql; P[p_row, P_CAPPED] = 1.0 if pe_ql < pe_qr else 0.0
            P[p_row, P_RISK] = pe_u * dd * pe_vsig; P[p_row, P_ADX] = adx[pe_sig]
            P[p_row, P_ENTRY_SPREAD] = oa[t] - o[t]; P[p_row, P_VIN] = v_open[t]
            P[p_row, P_SAMEBAR] = 0; P[p_row, P_FALLBACK] = 0; P[p_row, P_A_FIRST] = 0; P[p_row, P_ESIZE] = pe_es
            ci = comm_rate * (pe_u / 2.0) * px * v_open[t]
            for half in range(2):
                r = 2 * p_row + half
                HF[r, HF_POS] = p_row; HF[r, HF_HALF] = half; HF[r, HF_COMM_IN] = ci
            cash -= 2.0 * ci
            if full:
                SG[pe_sg, SG_FILL_T] = t0[t]; SG[pe_sg, SG_POS] = p_row
            pos_open = True
            a_open = True
            b_open = True
            p_dir = pe_dir
            p_stop = px - pe_dir * dd
            exit_next = False
            pend = False

        # ---------------- 2. Intrabar resolution ----------------
        if pos_open:
            lv1 = mid[t - 1]
            lv2 = ub[t - 1] if p_dir == 1 else lb[t - 1]
            cum = cum_long if p_dir == 1 else cum_short
            if full:
                LV[nlv, LV_K] = t; LV[nlv, LV_SRC] = t - 1; LV[nlv, LV_POS] = p_row
                LV[nlv, LV_T1] = lv1 if a_open else np.nan; LV[nlv, LV_T2] = lv2; nlv += 1
            j0 = m5s[t]
            j1 = m5e[t]
            fallback = j1 <= j0
            if fallback:
                P[p_row, P_FALLBACK] += 1
                if full:
                    B[t, B_FALLBACK] = 1
            nsteps = 1 if fallback else j1 - j0
            for step in range(nsteps):
                if fallback:
                    jj = -1
                    sob = o[t]; shb = h[t]; slb = l[t]; soa = oa[t]; sha = ha[t]; sla = la[t]; st = t0[t]
                else:
                    jj = j0 + step
                    sob = o5[jj]; shb = h5[jj]; slb = l5[jj]; soa = oa5[jj]; sha = ha5[jj]; sla = la5[jj]; st = t5[jj]
                spread = soa - sob
                # 1. Stop first.
                stop_px = np.nan
                if p_dir == 1:
                    if sob <= p_stop:
                        stop_px = sob
                    elif slb <= p_stop:
                        stop_px = p_stop
                else:
                    if soa >= p_stop:
                        stop_px = soa
                    elif sha >= p_stop:
                        stop_px = p_stop
                if stop_px == stop_px:
                    # Count a 5-minute bar where a target was reachable too (resolved stop first).
                    if p_dir == 1:
                        reach = (a_open and shb >= lv1) or shb >= lv2
                    else:
                        reach = (a_open and sla <= lv1) or sla <= lv2
                    if reach:
                        P[p_row, P_SAMEBAR] += 1
                        if full:
                            B[t, B_SAMEBAR] = 1
                    frm = _state(a_open, b_open)
                    if a_open:
                        cash += _close_half(P, HF, p_row, HALF_A, E1, t, st, stop_px, v_close[t], spread, jj, p_stop,
                                            comm_rate, sw_t, cum)
                    if b_open:
                        cash += _close_half(P, HF, p_row, HALF_B, E1, t, st, stop_px, v_close[t], spread, jj, p_stop,
                                            comm_rate, sw_t, cum)
                    if full:
                        TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_E1; TR[ntr, TR_FROM] = frm
                        TR[ntr, TR_FROM_DIR] = p_dir; TR[ntr, TR_TO] = ST_FLAT; TR[ntr, TR_TO_DIR] = 0
                        TR[ntr, TR_POS] = p_row; TR[ntr, TR_HALF] = -1; TR[ntr, TR_STOP] = p_stop; ntr += 1
                    a_open = False
                    b_open = False
                    break
                # 2. Then target 1 (half A).
                if a_open:
                    px1 = np.nan
                    if p_dir == 1:
                        if sob >= lv1:
                            px1 = sob
                        elif shb >= lv1:
                            px1 = lv1
                    else:
                        if soa <= lv1:
                            px1 = soa
                        elif sla <= lv1:
                            px1 = lv1
                    if px1 == px1:
                        cash += _close_half(P, HF, p_row, HALF_A, E2, t, st, px1, v_close[t], spread, jj, lv1,
                                            comm_rate, sw_t, cum)
                        P[p_row, P_A_FIRST] = 1
                        a_open = False
                        if full:
                            TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_T1; TR[ntr, TR_FROM] = ST_OPEN_AB
                            TR[ntr, TR_FROM_DIR] = p_dir; TR[ntr, TR_TO] = ST_OPEN_B; TR[ntr, TR_TO_DIR] = p_dir
                            TR[ntr, TR_POS] = p_row; TR[ntr, TR_HALF] = HALF_A; TR[ntr, TR_STOP] = p_stop; ntr += 1
                # 3. Then target 2 (half B, and half A if still open).
                px2 = np.nan
                if p_dir == 1:
                    if sob >= lv2:
                        px2 = sob
                    elif shb >= lv2:
                        px2 = lv2
                else:
                    if soa <= lv2:
                        px2 = soa
                    elif sla <= lv2:
                        px2 = lv2
                if px2 == px2:
                    frm = _state(a_open, b_open)
                    if a_open:
                        cash += _close_half(P, HF, p_row, HALF_A, E3, t, st, px2, v_close[t], spread, jj, lv2,
                                            comm_rate, sw_t, cum)
                    cash += _close_half(P, HF, p_row, HALF_B, E3, t, st, px2, v_close[t], spread, jj, lv2,
                                        comm_rate, sw_t, cum)
                    if full:
                        TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_T2; TR[ntr, TR_FROM] = frm
                        TR[ntr, TR_FROM_DIR] = p_dir; TR[ntr, TR_TO] = ST_FLAT; TR[ntr, TR_TO_DIR] = 0
                        TR[ntr, TR_POS] = p_row; TR[ntr, TR_HALF] = HALF_B; TR[ntr, TR_STOP] = p_stop; ntr += 1
                    a_open = False
                    b_open = False
                    break
            if not a_open and not b_open:
                _finish(P, HF, p_row)
                pos_open = False
                p_dir = 0

        # ---------------- 3. At the close of t ----------------
        mtm = cash
        close_t = t0[t] + bar_ms
        if pos_open:
            mark = c[t] if p_dir == 1 else ca[t]
            hu = P[p_row, P_U] / 2.0
            nopen = (1 if a_open else 0) + (1 if b_open else 0)
            cum = cum_long if p_dir == 1 else cum_short
            mtm += nopen * (p_dir * hu * (mark - P[p_row, P_ENTRY_PX]) * v_close[t]
                            + hu * _swap_credit(sw_t, cum, P[p_row, P_ENTRY_T], close_t))
        adx_ok = adx[t] < adx_in
        if full:
            B[t, B_EQ] = mtm
            B[t, B_STATE] = _state(a_open, b_open) if pos_open else ST_FLAT
            B[t, B_FLAT_CLOSE] = 0
            B[t, B_ADX_OK] = 1 if adx_ok else 0
            B[t, B_RAW_SIG] = 0
            if B[t, B_SAMEBAR] != B[t, B_SAMEBAR]:
                B[t, B_SAMEBAR] = 0
            if B[t, B_FALLBACK] != B[t, B_FALLBACK]:
                B[t, B_FALLBACK] = 0

        if pos_open:
            if t == last:
                # E5: close everything open at this close.
                px = c[t] if p_dir == 1 else ca[t]
                cum = cum_long if p_dir == 1 else cum_short
                frm = _state(a_open, b_open)
                if a_open:
                    cash += _close_half(P, HF, p_row, HALF_A, E5, t, close_t, px, v_close[t], ca[t] - c[t], -1,
                                        np.nan, comm_rate, sw_t, cum)
                if b_open:
                    cash += _close_half(P, HF, p_row, HALF_B, E5, t, close_t, px, v_close[t], ca[t] - c[t], -1,
                                        np.nan, comm_rate, sw_t, cum)
                if full:
                    TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_E5; TR[ntr, TR_FROM] = frm; TR[ntr, TR_FROM_DIR] = p_dir
                    TR[ntr, TR_TO] = ST_FLAT; TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_POS] = p_row; TR[ntr, TR_HALF] = -1
                    TR[ntr, TR_STOP] = p_stop; ntr += 1
                    B[t, B_EQ] = cash
                _finish(P, HF, p_row)
                pos_open = False
                a_open = False
                b_open = False
            else:
                if filter_on and adx[t] > adx_out:
                    exit_next = True
                elif full and mode == RULE:
                    # An entry signal while open is ignored (no pyramiding, no reversal).
                    raw = _raw_signal(t, c, h, l, mid, ub, lb)
                    if raw != 0 and (adx_ok or not filter_on):
                        st_now = _state(a_open, b_open)
                        TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_IGNORED; TR[ntr, TR_FROM] = st_now
                        TR[ntr, TR_FROM_DIR] = p_dir; TR[ntr, TR_TO] = st_now; TR[ntr, TR_TO_DIR] = p_dir
                        TR[ntr, TR_POS] = p_row; TR[ntr, TR_HALF] = raw; TR[ntr, TR_STOP] = p_stop; ntr += 1
            continue

        if t == last:
            continue

        # FLAT at the close of t (also right after an E1, E2 or E3 exit inside t).
        raw = _raw_signal(t, c, h, l, mid, ub, lb)
        if full:
            B[t, B_FLAT_CLOSE] = 1
            B[t, B_RAW_SIG] = raw
        dirn = 0
        kind = 0
        if mode == RULE:
            if raw != 0 and (adx_ok or not filter_on):
                dirn = raw
                kind = K_RULE
        elif mode == RANDOM:
            if adx_ok and draws[t] < p_enter[t]:
                if c[t] < mid[t]:
                    dirn = 1
                elif c[t] > mid[t]:
                    dirn = -1
                kind = K_RANDOM
        else:
            if forced_dir[t] != 0:
                dirn = forced_dir[t]
                kind = K_FORCED
        if dirn == 0:
            continue

        # Size at this close: 1% of the sizing equity at the stop, 20x leverage cap, floor to the lot.
        v_sig = v_close[t]
        dd = stop_k * atr[t]
        cmid = (c[t] + ca[t]) / 2.0
        es = mtm if compound else eq0
        q_risk = rho * es / (dd * v_sig)
        q_lev = lev * es / (cmid * v_sig)
        q = q_risk if q_risk < q_lev else q_lev
        if size_fixed == size_fixed:
            u = size_fixed
        else:
            u = lot * math.floor(q / lot)
        if full:
            SG[nsg, SG_T] = t; SG[nsg, SG_BAND_END] = t; SG[nsg, SG_ADX_END] = t; SG[nsg, SG_ATR_END] = t
            SG[nsg, SG_TRIG_LO] = t - 1 if mode == RULE else t; SG[nsg, SG_TRIG_HI] = t; SG[nsg, SG_FILL_T] = -1
            SG[nsg, SG_DIR] = dirn; SG[nsg, SG_POS] = -1
        if u <= 0.0:
            if full:
                SK[nsk, SK_BAR] = t; SK[nsk, SK_DIR] = dirn; SK[nsk, SK_Q] = q; SK[nsk, SK_EQ] = mtm; nsk += 1
                TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_SKIP; TR[ntr, TR_FROM] = ST_FLAT; TR[ntr, TR_FROM_DIR] = 0
                TR[ntr, TR_TO] = ST_FLAT; TR[ntr, TR_TO_DIR] = 0; TR[ntr, TR_POS] = -1; TR[ntr, TR_HALF] = -1
                TR[ntr, TR_STOP] = np.nan; ntr += 1
                nsg += 1
            continue
        if npos >= cap:
            overflow = True
            break
        if full:
            TR[ntr, TR_BAR] = t; TR[ntr, TR_EVENT] = EV_ENTRY; TR[ntr, TR_FROM] = ST_FLAT; TR[ntr, TR_FROM_DIR] = 0
            TR[ntr, TR_TO] = ST_OPEN_AB; TR[ntr, TR_TO_DIR] = dirn; TR[ntr, TR_POS] = npos; TR[ntr, TR_HALF] = -1
            TR[ntr, TR_STOP] = np.nan; ntr += 1
            pe_sg = nsg
            nsg += 1
        pend = True
        pe_dir = dirn
        pe_kind = kind
        pe_sig = t
        pe_atr = atr[t]
        pe_u = u
        pe_vsig = v_sig
        pe_eq = mtm
        pe_qr = q_risk
        pe_ql = q_lev
        pe_es = es

    return P[:npos], HF[:2 * npos], SK[:nsk], TR[:ntr], LV[:nlv], SG[:nsg], B, overflow


# --- Python side: frozen parameters, input bundle and the call into the loop ----------------------

from dataclasses import asdict, dataclass, field  # noqa: E402


@dataclass(frozen=True)
class Params:
    """The frozen values of spec Section 9. Tests may override them; research runs never do."""

    rho: float = 0.01
    equity0: float = 50_000.0
    adx_entry: float = 25.0
    adx_exit: float = 30.0
    stop_atr: float = 1.5
    leverage_cap: float = 20.0
    lot: float = 2_000.0
    commission: float = 0.000035
    start_bar: int = 300
    adx_filter_on: bool = True
    compound: bool = False              # False: size from equity0 (user decision, 2026-10-20); True: from mark-to-market
    size_fixed: float | None = None     # tests only: a fixed size U instead of the 1% rule

    def vector(self, bar_ms: int, full: bool = True, cap: int = 0) -> np.ndarray:
        v = np.empty(N_PARAMS)
        v[PR_RHO] = self.rho; v[PR_EQ0] = self.equity0; v[PR_ADX_IN] = self.adx_entry
        v[PR_ADX_OUT] = self.adx_exit; v[PR_STOP_K] = self.stop_atr; v[PR_LEV] = self.leverage_cap
        v[PR_LOT] = self.lot; v[PR_COMM] = self.commission; v[PR_START] = self.start_bar
        v[PR_FILTER] = 1.0 if self.adx_filter_on else 0.0
        v[PR_SIZE_FIXED] = np.nan if self.size_fixed is None else self.size_fixed
        v[PR_BAR_MS] = bar_ms; v[PR_FULL] = 1.0 if full else 0.0; v[PR_CAP] = cap
        v[PR_COMPOUND] = 1.0 if self.compound else 0.0
        return v

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class Inputs:
    """Every array the loop reads, for one pair on one traded timeframe."""

    t0: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    oa: np.ndarray
    ha: np.ndarray
    la: np.ndarray
    ca: np.ndarray
    mid: np.ndarray
    ub: np.ndarray
    lb: np.ndarray
    adx: np.ndarray
    atr: np.ndarray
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
    bar_ms: int = 3_600_000
    meta: dict = field(default_factory=dict)

    ORDER = ("t0", "o", "h", "l", "c", "oa", "ha", "la", "ca", "mid", "ub", "lb", "adx", "atr",
             "m5s", "m5e", "t5", "o5", "h5", "l5", "oa5", "ha5", "la5",
             "v_close", "v_open", "sw_t", "cum_long", "cum_short")

    def arrays(self) -> tuple:
        return tuple(getattr(self, k) for k in self.ORDER)


@dataclass
class Result:
    positions: np.ndarray
    halves: np.ndarray
    skips: np.ndarray
    transitions: np.ndarray
    levels: np.ndarray
    signals: np.ndarray
    bars: np.ndarray
    overflow: bool = False


def run(inputs: Inputs, params: Params = Params(), mode: int = RULE, draws: np.ndarray | None = None,
        p_enter: np.ndarray | None = None, forced_dir: np.ndarray | None = None,
        full: bool = True, cap: int = 0) -> Result:
    n = len(inputs.t0)
    draws = np.zeros(1) if draws is None else draws
    p_enter = np.zeros(1) if p_enter is None else p_enter
    forced_dir = np.zeros(1, dtype=np.int64) if forced_dir is None else forced_dir.astype(np.int64)
    if mode == RANDOM and (draws.shape[0] != n or p_enter.shape[0] != n):
        raise ValueError("RANDOM needs draws (n,) and p_enter (n,)")
    if mode == FORCED and forced_dir.shape[0] != n:
        raise ValueError("FORCED needs forced_dir (n,)")
    out = simulate(*inputs.arrays(), params.vector(inputs.bar_ms, full, cap), mode, draws, p_enter, forced_dir)
    return Result(*out)
