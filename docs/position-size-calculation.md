# Position Size Calculation Rules

## Why size by risk

Position size decides how much money a losing trade costs. Sizing by risk works backwards. We first choose the loss we accept if the stop-loss is hit. Then we calculate how many units that loss allows. A stop-loss is a price where the trade closes automatically at a loss.

## Concepts

- **Account equity (equity)**: The account value before the new trade is opened.
- **Maximum risk percentage (PR)**: The largest share of equity we accept to lose on one trade. In formulas, write it as a decimal: 1% = 0.01.
- **Maximum risk amount**: PR × equity. With equity of USD 10,000.00 and PR = 1%, the maximum risk amount is USD 100.00.
- **Pip decimal position**: The decimal place that counts as one pip, the smallest standard price step.
  - EURUSD: the fourth decimal place. One pip = 0.0001.
  - USDJPY: the second decimal place. One pip = 0.01.
- **Stop-loss distance (SL)**: The gap between the entry price and the stop-loss price, measured in pips. It is always positive.
  - SL (pips) = |entry price − stop-loss price| ÷ pip size
- **Pip value per unit (PV)**: The change in account currency when the price moves one pip, for one unit of the instrument. See the next section for how to calculate it.

## How PV is calculated

PV depends on the currency the pair is quoted in. That is the second currency in the pair name. In USDJPY, the quote currency is JPY.

Steps:

1. Find the pip size from the pair's decimal places. EURUSD: 0.0001. USDJPY: 0.01.
2. Find the quote currency. EURUSD: USD. USDJPY: JPY.
3. Check whether the quote currency is the account currency.
   - **Same currency**: PV = pip size.
     - Example: EURUSD on a USD account. PV = 0.0001 × 1 = USD 0.0001 per unit per pip.
   - **Different currency**: convert one pip into account currency with the market rate:
     - PV = pip size × (account currency value of 1 unit of the quote currency)
     - Example: USDJPY on a USD account. One yen is worth 1 ÷ 157.88 dollars. PV = 0.01 × (1 ÷ 157.88) = USD 0.00006334 per unit per pip.

The examples below use the entry price as the conversion rate. This is a simplification. In live trading, use the rate at the time of the order.

## Calculation

$$units = \frac{PR \times equity}{SL \times PV}$$

Steps:

1. Work out the maximum risk amount: PR × equity.
2. Work out the stop-loss distance in pips: SL.
3. Work out the pip value per unit in account currency: PV.
4. Divide the maximum risk amount by (SL × PV). The result is the number of units.
5. Round the units down to the broker's lot step. Rounding down keeps the real risk at or below the limit.

To get standard lots, divide the units by 100,000.

Spreads, slippage and commissions are not in this formula. A real stop-out can cost a little more than the calculated risk.

## Example 1: EURUSD on a USD account

Inputs:

- Equity: USD 10,000.00
- PR: 1% (0.01)
- Entry price: 1.1200
- Stop-loss price: 1.1175

Steps:

1. Maximum risk amount = PR × equity = 0.01 × 10,000.00 = USD 100.00
2. SL = |entry − stop| ÷ pip size = |1.1200 − 1.1175| ÷ 0.0001 = 0.0025 ÷ 0.0001 = 25 pips
3. PV = pip size × (quote currency value in account currency) = 0.0001 × 1 = USD 0.0001 per unit per pip. The quote currency (USD) is the account currency, so no conversion is needed.
4. Risk per unit at the stop = SL × PV = 25 × 0.0001 = USD 0.0025
5. Units = maximum risk amount ÷ (SL × PV) = 100.00 ÷ 0.0025 = 40,000 units
6. Lots = units ÷ 100,000 = 40,000 ÷ 100,000 = 0.40 standard lots (4 mini lots)

Check: 40,000 units × USD 0.0025 = USD 100.00. That matches the maximum risk.

## Example 2: USDJPY on a USD account

USDJPY is quoted in yen, but the account is in dollars. So the pip value must be converted from yen to dollars.

Inputs:

- Equity: USD 10,000.00
- PR: 1% (0.01)
- Entry price: 157.88
- Stop-loss price: 157.38

Steps:

1. Maximum risk amount = PR × equity = 0.01 × 10,000.00 = USD 100.00
2. SL = |entry − stop| ÷ pip size = |157.88 − 157.38| ÷ 0.01 = 0.50 ÷ 0.01 = 50 pips
3. PV = pip size × (quote currency value in account currency) = 0.01 × (1 ÷ 157.88) = USD 0.00006334 per unit per pip. The quote currency is JPY, so one yen is converted to dollars at 157.88 yen per dollar.
4. Risk per unit at the stop = SL × PV = 50 × 0.00006334 = USD 0.003167
5. Units = maximum risk amount ÷ (SL × PV) = 100.00 ÷ 0.003167 = 31,576 units (exact form: 100.00 × 157.88 ÷ 0.50 = 31,576)
6. Lots = units ÷ 100,000 = 31,576 ÷ 100,000 = 0.31576 standard lots. If the broker's lot step is 1,000 units, round down to 31,000 units.

Check: 31,576 units × 50 pips × USD 0.00006334 = USD 100.00. That matches the maximum risk.
