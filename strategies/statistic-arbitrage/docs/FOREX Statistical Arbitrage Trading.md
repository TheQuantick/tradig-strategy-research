
### Statistical Arbitrage Between Correlated FOREX Pairs

Statistical arbitrage (StatArb) in FOREX exploits the **temporary divergence between two currency pairs that historically move together**. When their relationship stretches beyond a normal range, you bet it will snap back — profiting from the convergence.

---

#### The Core Concept: Correlation & Cointegration

These are two distinct but related concepts:

|Concept|What It Means|Why It Matters|
|---|---|---|
|**Correlation**|Two pairs tend to move in the same direction|Identifies candidates for pairing|
|**Cointegration**|Two pairs share a long-run equilibrium relationship|The actual basis for trading — means the spread will revert|

> ⚠️ **Correlation alone is not enough.** Two pairs can be correlated but still drift apart permanently. **Cointegration** means they are mathematically "anchored" to each other over time — this is what makes the trade work.

---

#### Classic FOREX Pair Examples

**Positively Correlated (move in same direction):**

- EUR/USD & GBP/USD (~0.85–0.95 correlation) — both driven by USD strength/weakness
- AUD/USD & NZD/USD (~0.90+) — both commodity-linked antipodean currencies
- EUR/USD & AUD/USD (~0.70–0.80) — both inversely tied to USD

**Negatively Correlated (move in opposite directions):**

- EUR/USD & USD/CHF (~-0.90) — nearly mirror images
- GBP/USD & USD/JPY (moderate negative)

---

#### How the Strategy Works — Step by Step

##### Step 1: Find a Cointegrated Pair

Run a **cointegration test** (Engle-Granger or Johansen test) on historical data to confirm the pair shares a statistically stable long-run relationship.

python

```python
from statsmodels.tsa.stattools import coint
import yfinance as yf

# Download price data
eur_usd = yf.download("EURUSD=X", period="2y")["Close"]
gbp_usd = yf.download("GBPUSD=X", period="2y")["Close"]

# Test for cointegration
score, p_value, _ = coint(eur_usd, gbp_usd)
print(f"P-value: {p_value}")
# P-value < 0.05 suggests cointegration (mean-reverting spread)
```

---

##### Step 2: Calculate the Spread

The **spread** is the difference (or ratio) between the two pairs, adjusted by a **hedge ratio** (β) derived from linear regression.

```
Spread = Price(Pair A) - β × Price(Pair B)
```

The hedge ratio β tells you how many units of Pair B to trade against one unit of Pair A to be **market-neutral**.

---

##### Step 3: Standardize the Spread (Z-Score)

Convert the spread into a Z-score to measure how far it has deviated from its historical mean:

```
Z-Score = (Spread - Mean of Spread) / Std Dev of Spread
```

|Z-Score|Interpretation|
|---|---|
|> +2.0|Spread is unusually wide → **Sell Pair A, Buy Pair B**|
|< -2.0|Spread is unusually narrow → **Buy Pair A, Sell Pair B**|
|Returns to 0|**Close the trade** (convergence achieved)|

---

##### Step 4: Execute the Trade

When Z-Score hits your threshold, you enter **simultaneously** on both pairs in opposite directions:

**Example — EUR/USD vs GBP/USD:**

```
Scenario: EUR/USD has risen too far above GBP/USD (Z-Score = +2.3)

Trade:
  → SELL EUR/USD  (overpriced relative to GBP/USD)
  → BUY  GBP/USD  (underpriced relative to EUR/USD)

Exit when Z-Score returns to 0 (spread normalizes)
```

This creates a **market-neutral position** — you're not betting on whether USD goes up or down, only that the _relationship_ between the two pairs normalizes.

---

#### Visual Representation

```
Spread Z-Score over time:

+2.5  ────────── SELL A / BUY B ──────────
+2.0  - - - - - - - - Entry threshold - - -
+1.0  
 0.0  ══════════════ Mean ════════════════  ← EXIT here
-1.0  
-2.0  - - - - - - - - Entry threshold - - -
-2.5  ────────── BUY A / SELL B ──────────
```

---

#### Key Parameters to Optimize

|Parameter|Typical Range|Notes|
|---|---|---|
|**Lookback window** (for mean/std)|20–60 periods|Shorter = more reactive, more noise|
|**Entry Z-score**|±1.5 to ±2.5|Higher = fewer but higher-quality trades|
|**Exit Z-score**|0 to ±0.5|Exit near mean for full reversion capture|
|**Stop-loss Z-score**|±3.0 to ±4.0|Exit if spread keeps diverging (relationship breaking down)|
|**Hedge ratio (β)**|Recalculated rolling|Static β degrades over time|

---

#### Risks & Limitations

|Risk|Description|Mitigation|
|---|---|---|
|**Regime change**|Correlation breaks down during macro shocks (COVID, financial crises)|Monitor correlation rolling; use stop losses|
|**Spread costs**|Two trades = double the spread/commission|Use ECN broker with raw spreads|
|**Beta instability**|Hedge ratio drifts over time|Use rolling regression or Kalman filter|
|**Synchronization risk**|One leg fills, the other doesn't|Use atomic execution or bracket orders|
|**False cointegration**|Statistical artifact on limited data|Test on multiple timeframes and out-of-sample data|

---

#### Advanced Techniques

- **Kalman Filter:** Dynamically updates the hedge ratio in real time, far superior to static regression
- **Johansen Test:** Allows testing cointegration across more than 2 pairs simultaneously (basket arbitrage)
- **PCA (Principal Component Analysis):** Identifies hidden factors driving multiple pairs — trade residuals unexplained by common factors
- **Triangular Arbitrage:** Three-way relationship exploiting mispricings across three currency crosses

---

#### Is It Still Profitable?

**Yes, but with caveats:**

- The edge has **compressed** as more quant funds deploy similar strategies
- It works best on **less-watched pairs** (minors and exotics) where mispricings last longer
- Robust **risk management and dynamic parameter updating** are essential
- Best deployed as **one component** of a diversified multi-strategy system

---

#### Bottom Line

Statistical arbitrage between correlated FOREX pairs is one of the most **intellectually rigorous and genuinely market-neutral** strategies available to algorithmic traders. It rewards those with strong quantitative skills and proper infrastructure. For retail algo traders, it represents a legitimate edge — especially when implemented with dynamic hedge ratios (Kalman filter) and strict risk controls.

> ⚠️ _This is educational information only, not personalized investment advice. Always backtest thoroughly and consult a licensed financial advisor before trading._