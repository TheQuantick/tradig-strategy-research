"""The numba event loop: the one-position state machine of spec Section 3.6, its fills and its costs
(specs signal-state-machine and trade-accounting, design D4 and D5).

A trade, in order:

1. Signal. While FLAT, at the close of bar t with M <= t <= n-2: short the spread if z_entry <= z_t < 3.5, long if
   -3.5 < z_t <= -z_entry. alpha_t, beta_t and sigma_t are frozen for the life of the position.
2. Entry fill at the open of bar e = t+1. Leg A: side s on 1 unit of notional. Leg B: |beta| units on side
   d_B = -s sign(beta); not traded if beta = 0. Buys fill at the ask open, sells at the bid open.
3. Exit checks at each close j from e on, with the frozen z-score zf_j = (y_j - alpha - beta x_j) / sigma, first
   that holds: target s zf_j >= 0, stop s zf_j <= -3.5, time j - e >= T_max. A position still open at the close
   of bar n-2 is closed with reason `end`.
4. Exit fill at the open of bar x = j+1 (n-1 for `end`). The model is FLAT again, and the earliest new signal
   is at the close of bar x.

A signal at the close of bar n-2 fills at the open of bar n-1 and closes at that same open, tagged `end`, as in
the discovery code and the spec's pseudocode (Section 12.1).

Costs (all in leg-A units, fractions of leg A's notional):
- gross: s [ln(A_mid_x / A_mid_e) - beta ln(B_mid_x / B_mid_e)], on mid opens;
- fills: the same on fill prices; spread = gross - fills;
- commission: 0.00007 (1 + |beta|) when the commission switch is on;
- swaps: p_A Sigma_A / A_mid_e and |beta| p_B Sigma_B / B_mid_e when the swap switch is on, Sigma the leg's swap
  pips for its own side over the rollovers t_open(e) < R <= t_open(x) (engine.swaps.LegSwaps);
- net = fills - commission + swap A + swap B, so gross - spread - commission + swap = net.

Modes (design D4):
- RULE: runs F and S. They differ only by the beta, alpha and sigma arrays passed in.
- TRACE: RULE plus the state-transition log and the lookahead log.
- RANDOM: run R. At each FLAT close t >= M with z_t finite and 0 < |z_t| < 3.5, it enters when the replay's
  uniform draw u_t is below p, toward the mean. Everything after the entry is the RULE code.
- FIXED (`fixed`): run D. Run F's entry and exit fill bars and frozen betas, with the sides given, through `_book`.
Every mode books fills and costs through the same `_book` function.

In every mode the loop counts the FLAT closes t >= M where z_t is finite with 0 < |z_t| < 3.5: run R's starting p
is run F's entries over that count.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from numba import njit

from engine import bars
from engine.indicators import Indicators
from engine.swaps import LegSwaps

RULE, TRACE, RANDOM = 0, 1, 2
Z_STOP = 3.5
COMMISSION = 0.000035                   # per fill, per unit of notional (spec Section 6)

# States (spec Section 3.6).
WARMUP, FLAT, PENDING_LONG, PENDING_SHORT, LONG, SHORT, PENDING_EXIT = range(7)
STATE_NAMES = ("WARMUP", "FLAT", "PENDING_LONG", "PENDING_SHORT", "LONG", "SHORT", "PENDING_EXIT")
LEGAL = frozenset({(WARMUP, FLAT), (FLAT, PENDING_LONG), (FLAT, PENDING_SHORT), (PENDING_LONG, LONG),
                   (PENDING_SHORT, SHORT), (LONG, PENDING_EXIT), (SHORT, PENDING_EXIT), (PENDING_EXIT, FLAT)})

TARGET, STOP, TIME, END = range(4)
REASONS = ("target", "stop", "time", "end")


class IllegalTransition(RuntimeError):
    pass


@njit(cache=True)
def is_legal(a, b):
    if a == WARMUP:
        return b == FLAT
    if a == FLAT:
        return b == PENDING_LONG or b == PENDING_SHORT
    if a == PENDING_LONG:
        return b == LONG
    if a == PENDING_SHORT:
        return b == SHORT
    if a == LONG or a == SHORT:
        return b == PENDING_EXIT
    if a == PENDING_EXIT:
        return b == FLAT
    return False


@njit(cache=True)
def transition(state, new, t, mode, tr_bar, tr_from, tr_to, n_tr):
    """Move to `new` at bar t, or raise. In TRACE mode the transition is logged. Returns the log length."""
    if not is_legal(state, new):
        raise RuntimeError("illegal state transition")
    if mode == TRACE:
        tr_bar[n_tr] = t
        tr_from[n_tr] = state
        tr_to[n_tr] = new
        return n_tr + 1
    return n_tr


@njit(cache=True)
def _book(s, b, e, x, a_ob, a_oa, b_ob, b_oa, a_cl, a_cs, a_idx, b_cl, b_cs, b_idx, pip_a, pip_b,
          comm_on, swap_on, out, k):
    """Fills and costs of one trade into row k of out: gross, fills, spread, commission, swap A, swap B, net."""
    buy_a = s > 0
    buy_b = s * b < 0
    am_e, am_x = (a_ob[e] + a_oa[e]) / 2, (a_ob[x] + a_oa[x]) / 2
    bm_e, bm_x = (b_ob[e] + b_oa[e]) / 2, (b_ob[x] + b_oa[x]) / 2
    af_e = a_oa[e] if buy_a else a_ob[e]
    af_x = a_ob[x] if buy_a else a_oa[x]
    bf_e = b_oa[e] if buy_b else b_ob[e]
    bf_x = b_ob[x] if buy_b else b_oa[x]
    gross = s * (np.log(am_x / am_e) - b * np.log(bm_x / bm_e))
    fills = s * (np.log(af_x / af_e) - b * np.log(bf_x / bf_e))
    comm = 2.0 * COMMISSION * (1.0 + abs(b)) if comm_on else 0.0
    sw_a = 0.0
    sw_b = 0.0
    if swap_on:
        cum = a_cl if buy_a else a_cs
        sw_a = pip_a * (cum[a_idx[x]] - cum[a_idx[e]]) / am_e
        if b != 0.0:
            cum = b_cl if buy_b else b_cs
            sw_b = abs(b) * pip_b * (cum[b_idx[x]] - cum[b_idx[e]]) / bm_e
    out[k, 0] = gross
    out[k, 1] = fills
    out[k, 2] = gross - fills
    out[k, 3] = comm
    out[k, 4] = sw_a
    out[k, 5] = sw_b
    out[k, 6] = fills - comm + sw_a + sw_b


@njit(cache=True)
def _run(mode, m, t_max, z_entry, z, beta, alpha, sigma, la, lb, a_ob, a_oa, b_ob, b_oa,
         a_cl, a_cs, a_idx, b_cl, b_cs, b_idx, pip_a, pip_b, comm_on, swap_on, u, p_enter):
    n = len(z)
    cap = n // 2 + 2
    ints = np.empty((cap, 6), np.int64)         # side, signal, entry, exit signal, exit, reason
    flt = np.empty((cap, 9), np.float64)        # beta, z at signal, gross, fills, spread, comm, swap A, swap B, net
    n_elig = 0
    costs = np.zeros((1, 7), np.float64)
    tr_cap = 6 * cap + 2 if mode == TRACE else 1
    tr_bar = np.zeros(tr_cap, np.int64)
    tr_from = np.zeros(tr_cap, np.int64)
    tr_to = np.zeros(tr_cap, np.int64)
    la_cap = 2 * cap if mode == TRACE else 1
    look = np.zeros((la_cap, 5), np.int64)      # t, beta_end, stats_end, z_end, fill
    n_tr = 0
    n_look = 0
    k = 0
    state = WARMUP
    s = 0
    sig = 0
    e = 0
    j_exit = 0
    reason = 0
    b_ = 0.0
    a_ = 0.0
    sg = 0.0
    for t in range(n):
        # Fills at the open of bar t.
        if state == PENDING_LONG or state == PENDING_SHORT:
            n_tr = transition(state, LONG if state == PENDING_LONG else SHORT, t, mode, tr_bar, tr_from, tr_to, n_tr)
            state = LONG if s > 0 else SHORT
            e = t
            if mode == TRACE:
                look[n_look, 0] = sig
                look[n_look, 1] = sig - 1
                look[n_look, 2] = sig - 1
                look[n_look, 3] = sig
                look[n_look, 4] = t
                n_look += 1
            if t == n - 1:                       # filled on the last bar: closed at the same open (`end`)
                n_tr = transition(state, PENDING_EXIT, t, mode, tr_bar, tr_from, tr_to, n_tr)
                state = PENDING_EXIT
                j_exit = n - 2
                reason = END
        if state == PENDING_EXIT:
            n_tr = transition(state, FLAT, t, mode, tr_bar, tr_from, tr_to, n_tr)
            state = FLAT
            ints[k, 0] = s
            ints[k, 1] = sig
            ints[k, 2] = e
            ints[k, 3] = j_exit
            ints[k, 4] = t
            ints[k, 5] = reason
            flt[k, 0] = b_
            flt[k, 1] = z[sig]
            _book(s, b_, e, t, a_ob, a_oa, b_ob, b_oa, a_cl, a_cs, a_idx, b_cl, b_cs, b_idx, pip_a, pip_b,
                  comm_on, swap_on, costs, 0)
            for c in range(7):
                flt[k, 2 + c] = costs[0, c]
            if mode == TRACE:
                look[n_look, 0] = j_exit
                look[n_look, 1] = sig - 1
                look[n_look, 2] = sig - 1
                look[n_look, 3] = j_exit
                look[n_look, 4] = t
                n_look += 1
            k += 1
        # Decisions at the close of bar t. No signal is formed at the close of the last bar.
        if t >= n - 1:
            break
        if state == WARMUP:
            if t < m:
                continue
            n_tr = transition(state, FLAT, t, mode, tr_bar, tr_from, tr_to, n_tr)
            state = FLAT
        if state == FLAT:
            zt = z[t]
            if np.isfinite(zt):
                if 0.0 < abs(zt) < Z_STOP:
                    n_elig += 1
                if mode == RANDOM:
                    if 0.0 < abs(zt) < Z_STOP and u[t] < p_enter:
                        s = -1 if zt > 0 else 1
                    else:
                        s = 0
                elif z_entry <= zt < Z_STOP:
                    s = -1
                elif -Z_STOP < zt <= -z_entry:
                    s = 1
                else:
                    s = 0
                if s != 0:
                    new = PENDING_LONG if s > 0 else PENDING_SHORT
                    n_tr = transition(state, new, t, mode, tr_bar, tr_from, tr_to, n_tr)
                    state = new
                    sig = t
                    b_ = beta[t]
                    a_ = alpha[t]
                    sg = sigma[t]
        elif state == LONG or state == SHORT:
            zf = (la[t] - a_ - b_ * lb[t]) / sg
            r = -1
            if s * zf >= 0.0:
                r = TARGET
            elif s * zf <= -Z_STOP:
                r = STOP
            elif t - e >= t_max:
                r = TIME
            elif t == n - 2:
                r = END
            if r >= 0:
                n_tr = transition(state, PENDING_EXIT, t, mode, tr_bar, tr_from, tr_to, n_tr)
                state = PENDING_EXIT
                j_exit = t
                reason = r
    return ints[:k], flt[:k], tr_bar[:n_tr], tr_from[:n_tr], tr_to[:n_tr], look[:n_look], n_elig


@njit(cache=True)
def _fixed(side, beta, e, x, a_ob, a_oa, b_ob, b_oa, a_cl, a_cs, a_idx, b_cl, b_cs, b_idx, pip_a, pip_b,
           comm_on, swap_on):
    """Run D: the given trades (fill bars e and x, frozen beta) on the given sides, through `_book`."""
    out = np.empty((len(side), 7), np.float64)
    for k in range(len(side)):
        _book(side[k], beta[k], e[k], x[k], a_ob, a_oa, b_ob, b_oa, a_cl, a_cs, a_idx, b_cl, b_cs, b_idx,
              pip_a, pip_b, comm_on, swap_on, out, k)
    return out


# --- Python side ----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Inputs:
    """The arrays of one run: fill prices of both legs, the indicators and the swap arrays."""

    t: np.ndarray
    a_ob: np.ndarray
    a_oa: np.ndarray
    b_ob: np.ndarray
    b_oa: np.ndarray
    ind: Indicators
    swap_a: LegSwaps
    swap_b: LegSwaps
    pip_a: float
    pip_b: float

    @classmethod
    def build(cls, pf, ind: Indicators, swap_a: LegSwaps | None = None, swap_b: LegSwaps | None = None) -> "Inputs":
        """From an engine.run.PairFrame. Without swap arrays, the swap switch must stay off."""
        empty = LegSwaps(np.zeros(1), np.zeros(1), np.zeros(len(pf), np.int64))
        return cls(pf.t, pf.a.ob, pf.a.oa, pf.b.ob, pf.b.oa, ind, swap_a or empty, swap_b or empty,
                   bars.pip_size(pf.a.pair), bars.pip_size(pf.b.pair))


@dataclass
class Result:
    trades: pd.DataFrame
    eligible_flat_closes: int = 0       # FLAT closes t >= M with z finite and 0 < |z| < 3.5
    transitions: pd.DataFrame | None = None
    lookahead: pd.DataFrame | None = None


TRADE_COLUMNS = ("side", "signal", "entry", "exit_signal", "exit", "reason", "beta", "z_entry",
                 "gross", "fills", "spread", "commission", "swap_a", "swap_b", "net")


def arrays(inp: Inputs, commission: bool, swaps: bool) -> tuple:
    """The core's array arguments after the mode, the windows and z_entry, in `_run`'s order."""
    x = inp.ind
    if swaps and len(inp.swap_a.cum_long) == 1:
        raise ValueError("swaps switched on without swap arrays")
    return (x.z, x.beta, x.alpha, x.sigma, x.la, x.lb, inp.a_ob, inp.a_oa, inp.b_ob, inp.b_oa,
            inp.swap_a.cum_long, inp.swap_a.cum_short, inp.swap_a.idx,
            inp.swap_b.cum_long, inp.swap_b.cum_short, inp.swap_b.idx, inp.pip_a, inp.pip_b, commission, swaps)


NO_DRAWS = np.zeros(1)


def simulate(inp: Inputs, z_entry: float = 2.0, mode: int = RULE, commission: bool = True,
             swaps: bool = True, u: np.ndarray | None = None, p_enter: float = 0.0) -> Result:
    """Run the state machine once. Costs are in leg-A units; `net` is the test statistic before x 10,000.
    Mode RANDOM needs one uniform draw per bar in u and the entry probability p_enter."""
    x = inp.ind
    if mode == RANDOM and (u is None or len(u) != len(x.z)):
        raise ValueError("mode RANDOM needs one draw per bar")
    try:
        ints, flt, tb, tf, tt, look, n_elig = _run(
            mode, x.w.m, x.w.t_max, z_entry, *arrays(inp, commission, swaps),
            NO_DRAWS if u is None else u, p_enter)
    except RuntimeError as err:
        if "illegal state transition" in str(err):
            raise IllegalTransition(str(err)) from None
        raise
    df = pd.DataFrame(np.column_stack([ints, flt]) if len(ints) else np.zeros((0, 15)), columns=TRADE_COLUMNS)
    for c in TRADE_COLUMNS[:6]:
        df[c] = df[c].astype("int64")
    df["reason"] = np.array(REASONS, dtype=object)[df["reason"].to_numpy()] if len(df) else []
    df["entry_t"] = inp.t[df["entry"].to_numpy()]
    df["exit_t"] = inp.t[df["exit"].to_numpy()]
    res = Result(df, int(n_elig))
    if mode == TRACE:
        res.transitions = pd.DataFrame({"bar": tb, "from": tf, "to": tt})
        res.lookahead = pd.DataFrame(look, columns=["t", "beta_end", "stats_end", "z_end", "fill"])
    return res


def fixed(inp: Inputs, side, beta, e, x, commission: bool = True, swaps: bool = True) -> np.ndarray:
    """Run D's cost rows (gross, fills, spread, commission, swap A, swap B, net) for the given trades and sides."""
    a = arrays(inp, commission, swaps)[6:]
    return _fixed(np.asarray(side, np.int64), np.asarray(beta, float), np.asarray(e, np.int64),
                  np.asarray(x, np.int64), *a)


def check_transitions(tr: pd.DataFrame) -> None:
    """Every logged transition must be in the state table (spec Section 3.6), and must chain from WARMUP."""
    prev = WARMUP
    for bar, a, b in tr[["bar", "from", "to"]].itertuples(index=False):
        if a != prev or (a, b) not in LEGAL:
            raise IllegalTransition(f"bar {bar}: {STATE_NAMES[a]} -> {STATE_NAMES[b]}")
        prev = b
