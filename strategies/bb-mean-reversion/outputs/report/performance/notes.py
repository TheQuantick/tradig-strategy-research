import json, sys
import pandas as pd
ZERO = {'5m': -0.008, '15m': -0.015, '1h': -0.016, '4h': -0.010}  # findings.md, zero-cost mean R, run F OOS
CMP = {'4h': '1h', '1h': '4h', '15m': '1h', '5m': '15m'}
def m(v, d=0): return f"{'−' if v < 0 else ''}${abs(v):,.{d}f}"
def f(v, d=2): return f"{v:.{d}f}".replace('-', '−')
for tf in CMP:
    s = json.load(open(f'summary_{tf}.json')); c = json.load(open(f'summary_{CMP[tf]}.json'))
    t, g, R, k = s['trades'], s['trades_gross'], s['R'], s['costs']
    o = pd.read_csv(f'oos_{tf}.csv'); r = o.net / o.stop
    hr = pd.to_datetime(o.entry_t).dt.hour; late = hr.isin([20, 21, 22, 23, 0, 1])
    big = r < -2
    ex = s['exit']; both = ex['stop (both halves)']; tt = ex['A:T1 B:T2']; ts = ex['A:T1 B:SL']
    w = s['tod']['worst'][0]
    yrs = s['year']
    li = []
    li.append(f"<b>No edge after costs: the strategy loses steadily.</b> PF (Profit Factor, gross wins ÷ gross losses) is {f(t['pf'])} net and {f(g['pf'])} with the spread paid but before commission and swaps. "
              f"Expectancy is {m(t['exp'])} per position, or {f(R['mean'],3)}R (R = the position's initial risk, about {m(R['risk'])}). "
              f"The win rate of {t['win']:.1%} is below the {t['breakeven_win']:.1%} needed to break even at a payoff of {f(t['payoff'])}. "
              f"With spread, commission and swaps all set to zero, the study's mean R is {f(ZERO[tf],3)}: the entry signal itself is worth about nothing, and the costs are the loss.")
    li.append(f"<b>Risk: under water for the whole {s['uw_years']:.1f} years, with no recovery.</b> The {t['n']:,} positions from {len(o.pair.unique())} pairs lost {m(t['total'])} in total, "
              f"which is {abs(t['total'])/600000:.2f}× the real sizing base of $600,000 (12 pairs × $50,000). "
              f"The % figures in this report are against a notional $50,000,000 so the equity stays positive; read the ratios, R and dollar totals, not the percentages. "
              f"The equity R² (how closely the curve follows a straight line) is {f(s['R2'],3)}: the curve is a near-straight line down.")
    li.append(f"<b>Skill or luck: the loss is not luck either.</b> The t-statistic of the mean position is {f(t['tstat'],1)} and the bootstrap 95% interval of the mean is {m(s['boot'][0])} to {m(s['boot'][1])} (P(mean ≤ 0) = {f(s['boot_p0'])}). "
              f"PSR (Probabilistic Sharpe Ratio, chance that the true Sharpe is above 0) is {s['psr0']:.1e}. DSR (Deflated Sharpe Ratio) at 50 variants, which covers the 48 pre-registered trials, is {s['dsr']['50']:.1e}. "
              f"The Sharpe ratio of {f(s['sharpe'],1)} is very negative because a fixed-size book loses a similar amount every day; it is not a sign of an error.")
    yl = ', '.join(f"{y} {f(v['pf'])}" for y, v in yrs.items())
    li.append(f"<b>Consistent across sides and years.</b> Longs: {s['side']['long']['n']:,} positions, PF {f(s['side']['long']['pf'])}, {m(s['side']['long']['exp'])} each. "
              f"Shorts: {s['side']['short']['n']:,}, PF {f(s['side']['short']['pf'])}, {m(s['side']['short']['exp'])} each. "
              f"Every calendar year loses, with PF by year {yl}. No single year or regime explains the result.")
    li.append(f"<b>Exits: half the damage is positions where both halves are stopped.</b> {both['n']:,} positions ({both['n']/t['n']:.0%}) stop out on both halves, at {m(both['exp'])} each. "
              f"The {tt['n']:,} positions ({tt['n']/t['n']:.0%}) where half A reaches the middle band and half B the far band win {tt['win']:.1%} of the time, at {m(tt['exp'])} each. "
              f"When half A takes its target and half B is stopped ({ts['n']:,} positions), the net is {m(ts['exp'])}. "
              f"Stop exits have a median of {f(R['stop_median'])}R. {big.sum():,} position{'s' if big.sum() != 1 else ''} ({big.mean():.2%}) lose{'' if big.sum() != 1 else 's'} more than 2R (the worst is {f(R['min'],1)}R). Of those, {late[big].mean():.0%} were entered between 20:00 and 02:00 UTC, when rollover spreads are wide and stops are small.")
    if s['tod']['perm_p'] < 0.05:
        tod = (f"<b>Time of day: the late-evening window is real, but it does not rescue the strategy.</b> Entries between {w['utc']} UTC ({w['local']} Montevideo) lost {m(w['net'])} on {w['n']:,} positions (PF {f(w['pf'])}). "
               f"The permutation p-value is {f(s['tod']['perm_p'],3)}, and choosing the window from earlier years reduced the next year's loss in {int(s['tod']['wf_improved'])} of 3 years "
               f"({m(s['tod']['wf_base'])} → {m(s['tod']['wf_filt'])}). Rollover spread widening around 21:00–22:00 UTC is a plausible mechanism. "
               f"But positions entered outside 20:00–02:00 UTC still lose {m(o.net[~late].sum())}, at a mean R of {f(r[~late].mean(),3)}. Blocking the window would only halve the loss, so it is not worth a new rule.")
    else:
        tod = (f"<b>Time of day: no window stands out beyond chance.</b> The worst window is {w['utc']} UTC ({w['local']} Montevideo), which lost {m(w['net'])} on {w['n']:,} positions. "
               f"Its permutation p-value is {f(s['tod']['perm_p'],3)}, so this is within luck. Walk-forward cut the next year's loss in {int(s['tod']['wf_improved'])} of 3 years "
               f"({m(s['tod']['wf_base'])} → {m(s['tod']['wf_filt'])}), but every year stays negative. Do not adopt it as a rule.")
    li.append(tod)
    ct, cr = c['trades'], c['R']
    li.append(f"<b>Compared with {CMP[tf]}: fewer trades mean lower costs, but there is no edge to keep.</b> {tf} trades {s['per_year']:,.0f} positions a year, against {c['per_year']:,.0f} on {CMP[tf]}. "
              f"Commission and swaps cost {m(k['per_trade'])} per position here and {m(c['costs']['per_trade'])} there, and the mean R is {f(R['mean'],3)} against {f(cr['mean'],3)}. "
              f"Slower timeframes lose less per position because the spread is a smaller share of a wider stop. None of them gets above zero, even before commission and swaps.")
    open(f'notes_{tf}.html', 'w').write('<h2>Summary</h2><ul>' + ''.join(f'<li>{x}</li>' for x in li) + '</ul>')
