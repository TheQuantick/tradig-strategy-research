# Manual run in the JForex Historical Tester (task 6.3)

- **Run:** done by the user on 2026-10-20 with `java/src/DonchianTurtle.java` unchanged, EURUSD 4h, every tick, from 2019-01-01. The run went to 2020-07-30, longer than the smoke window. The log is at `outputs/manual-run/messages/DonchianTurtle_20102026_092708.csv`.
- **Method:** each GUI line's date prefix was stripped. The events were then compared one by one with the headless smoke run (`outputs/validation/headless/DonchianTurtle_EURUSD_FOUR_HOURS_smoke_20261020_055850.log`) over their shared window, up to the close of the smoke run's last bar (2019-03-29 20:00 UTC). End-of-data lines were left out, because the two runs end on different dates.

## Result

- **Events:** 926 events in each log, in the same order.
- **Identical fields:** every bar, indicator value, daily window and N, every signal and decision, and every fill, stop move, exit, shadow event and lastWinner change.
- **Differing fields:** only account money, by cents to about 1 USD:
  - bar equity, on 385 bars;
  - Unit `pnl_usd`, on 14 closes;
  - entry equity, Es and q*, on 8 entries.

The GUI tester's own swap and commission settings explain these money differences. Swaps and commission are excluded from parity. The slightly different equity never changed a Unit size U, because U is rounded down to 1,000 units.

**Verdict:** the file runs unchanged in the platform, and its event log matches the headless run.

## Re-run with the final strategy file

The first manual run used a version that sent an order decided at a bar's close straight away. On a Friday close that filled at Friday's last price, not at Sunday's open as the model requires. The fixed file sends those orders on the first tick at or after the close. The user re-ran the same test with the fixed file, so 6.3 covers the final version.

- **Run:** done by the user on 2026-10-20 with the fixed `java/src/DonchianTurtle.java`, EURUSD 4h, every tick, 2019-01-01 to 2020-07-30. Log: `outputs/manual-run/messages/DonchianTurtle_20102026_110338.csv`.
- **Compared with:** the headless validation run of the same file, `outputs/validation/headless/DonchianTurtle_EURUSD_FOUR_HOURS_validation2_20261020_080956.log`. The comparison covers events before the close of the GUI run's last bar (2020-07-30 20:00 UTC) and leaves out the end-of-data exit, because the two runs end on different dates.
- **Fix visible:** fills of orders decided at a bar's close now carry the time of the first tick after it, for example `t=1546416000098` instead of `t=1546416000000`.

### Result

- **Events:** 5,923 in each log, of the same kinds and in the same order.
- **Identical:** every bar price, indicator value, daily window and N; every signal and decision; every fill price, stop, add trigger, exit time and price, shadow event and lastWinner change.
- **Account money differs**, as in the first run: bar equity and anchor, entry equity, Es and q*, and Unit `pnl_usd`. The GUI tester uses its own swap and commission settings, and over 19 months the gap in equity grows to about 74 USD (29,445.09 USD in the GUI vs 29,371.05 USD headless on the same entry).
- **That gap moves two sizing steps near their boundaries.** This is new compared with the Q1 2019 check, which was too short for it:
  - the drawdown step k differs on 7 bars, where equity sits right at 40,000 USD (for example 40,016.94 USD and k = 1 in the GUI, 39,984.65 USD and k = 2 headless);
  - 6 entries get a Unit U of 75,000 in the GUI and 74,000 headless, so 15 fills, 5 exits and 11 Unit closes differ in amount only.
- The first manual run showed the same pattern against the old headless run (10 bars with a different k, 6 entries with a different U). It comes from the tester's account settings, not from the fix.

### Check against Python (JForex-grid mode)

`python -m engine.validate` on the re-run log, window 2019-01-01 00:00 to 2020-07-30 16:00:

- **Bars:** 2,541 of 2,546 match (99.80%). The 5 others are listed in the validation report.
- **Indicators:** no mismatches on 2,546 bars.
- **Signals:** 71 of 71 identical.
- **Trades:** 57 of 57 positions matched. The check fails on fills, for two known reasons:
  - adds fill up to 3.1 pips past their level (next-tick fills, see the validation report);
  - position 57's end-of-data exit is 26.7 pips from Python's, because the run stopped inside a bar at 23:58: JForex closed at the last tick, Python at the close of the last completed bar (20:00).

**Verdict:** the final file runs unchanged in the platform. Its event log matches the headless run in every price, signal and decision. The only differences are account money and, through it, the size of 6 Units.
