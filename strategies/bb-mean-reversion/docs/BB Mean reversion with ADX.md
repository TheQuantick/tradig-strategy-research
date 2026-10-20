# BB Mean Reversion with ADX Filter

## Strategy Overview
This strategy utilizes Bollinger Bands (BB) for identifying mean reversion opportunities, using the Average Directional Index (ADX) as a volatility/trend filter to prevent "walking the bands" during strong trends.

## Indicator Configuration
- **Bollinger Bands:** 20-period SMA, 2 Standard Deviations.
- **ADX:** 14-period.
- **Optional Confirmation:** RSI (14-period).

## The Market Strength Filter (ADX)
The ADX determines the validity of the mean reversion hypothesis:
- **ADX < 25:** Range Bound $\rightarrow$ **Strategy Active**.
- **ADX $\ge$ 25:** Trending $\rightarrow$ **Strategy Disabled**.

---

## Trade Execution

### Long Entry (Buy)
1. **Filter:** $\text{ADX} < 25$.
2. **Trigger:** Price touches or closes below the **Lower Bollinger Band**.
3. **Confirmation:** Price closes back *inside* the lower band or $\text{RSI} < 30$.

### Short Entry (Sell)
1. **Filter:** $\text{ADX} < 25$.
2. **Trigger:** Price touches or closes above the **Upper Bollinger Band**.
3. **Confirmation:** Price closes back *inside* the upper band or $\text{RSI} > 70$.

---

## Exit Strategy
- **Primary Target (TP):** Close position at the **Middle Band (20 SMA)**.
- **Secondary Target:** Close at the **Opposite Bollinger Band**.
- **Stop Loss (SL):**
    - $1.5 \times \text{ATR}$ (Average True Range) from entry.
    - Exit immediately if $\text{ADX} > 30$ (signals emergence of a trend).

## Summary Table
| Component | Long Condition | Short Condition |
| :--- | :--- | :--- |
| **ADX Filter** | $< 25$ (Ranging) | $< 25$ (Ranging) |
| **BB Trigger** | Touch/Close below Lower Band | Touch/Close above Upper Band |
| **Confirmation** | Close back inside Lower Band | Close back inside Upper Band |
| **Target** | Middle Band $\rightarrow$ Upper Band | Middle Band $\rightarrow$ Lower Band |
| **Invalidation** | Price breaks further south / $\text{ADX} > 30$ | Price breaks further north / $\text{ADX} > 30$ |
