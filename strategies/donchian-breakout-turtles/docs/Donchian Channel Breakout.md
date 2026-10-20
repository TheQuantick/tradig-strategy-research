# Donchian Channel Breakout Strategy

## Strategy Overview
This strategy is a systematic trend-following system designed to capture large directional moves. Unlike mean reversion, this strategy bets that a break of a recent price extreme signals the start of a new trend. It incorporates regime filtering to avoid "whipsaws" (false breakouts) common in ranging markets.

## Indicator Configuration
- **Entry Channel:** 20-period Donchian Channel (Highest High / Lowest Low).
- **Trend Filter (Bias):** 55-period Donchian Channel (Middle Line).
- **Strength Filter:** ADX (14-period).
- **Volatility Measure:** ATR (14-period) for stops and sizing.

---

## Market Regime Filter (The Anti-Whipsaw Gate)
To avoid the low win rate of raw breakouts, trades are only permitted when the market shows clear trending characteristics:
- **Condition A (Strength):** $\text{ADX} > 20$ (Confirms the market is not in a range).
- **Condition B (Direction):** 
    - **For Longs:** Price must be above the **55-period Donchian Middle Line**.
    - **For Shorts:** Price must be below the **55-period Donchian Middle Line**.

---

## Trade Execution

### Long Entry (Buy)
1. **Filter:** $\text{ADX} > 20$ AND $\text{Price} > \text{55-period Mid-Line}$.
2. **Trigger:** A candle **closes** above the Upper 20-period Donchian Band.
3. **Execution:** Enter at the open of the following candle.

### Short Entry (Sell)
1. **Filter:** $\text{ADX} > 20$ AND $\text{Price} < \text{55-period Mid-Line}$.
2. **Trigger:** A candle **closes** below the Lower 20-period Donchian Band.
3. **Execution:** Enter at the open of the following candle.

---

## Exit & Risk Management
Breakout strategies typically have lower win rates but higher Reward-to-Risk (R:R) ratios.

- **Stop Loss (SL):** Use $2 \times \text{ATR}$ from the entry price.
- **Trailing Exit (Take Profit):**
    - **Longs:** Exit when price closes below the **10-period Lower Donchian Band**.
    - **Shorts:** Exit when price closes above the **10-period Upper Donchian Band**.
- **Position Sizing:** Risk a fixed percentage (e.g., 1%) of total equity per trade.

## Performance Expectations
| Version | Est. Win Rate | Est. R:R | Notes |
| :--- | :--- | :--- | :--- |
| **Raw Breakout** | $30\% - 35\%$ | $1.5:1$ | High risk of net loss due to fees/choppy markets. |
| **Filtered Breakout** | $50\% - 63\%$ | $2:1$ | Higher probability when ADX and Trend Bias are used. |

## Key Rules for Success
- **Close, not Touch:** Never enter on a wick. Only a **full candle close** beyond the band confirms the breakout.
- **Asset Selection:** Best used on highly liquid, trending assets (e.g., BTC, Gold, Nasdaq).
- **Psychological Discipline:** Expect strings of small losses; the edge is realized through rare, large winners.

## Research & References
- [Refining and Robust Backtesting of A Century of Profitable Industry Trends](https://arxiv.org/html/2412.14361v2)
- [Cryptocurrency Trading: A Comprehensive Survey](https://arxiv.org/pdf/2003.11352)
- [FinLLM-B: When Large Language Models Meet Financial Breakout Trading](https://arxiv.org/html/2402.07536v2)

