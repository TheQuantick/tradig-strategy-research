import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

import com.dukascopy.api.Configurable;
import com.dukascopy.api.Filter;
import com.dukascopy.api.IAccount;
import com.dukascopy.api.IBar;
import com.dukascopy.api.IConsole;
import com.dukascopy.api.IContext;
import com.dukascopy.api.IEngine;
import com.dukascopy.api.IHistory;
import com.dukascopy.api.IIndicators;
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IOrder;
import com.dukascopy.api.IStrategy;
import com.dukascopy.api.ITick;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFException;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;

/**
 * S2-0, the plain moving-average crossover, written as a pure JForex strategy: native JForex candles and JForex's own
 * indicators, nothing built by hand. It is an independent cross-check of MwS2Strategy (version S2-0), which builds its
 * bars and indicators itself; in particular a check that MwS2Strategy does not use prices from the future.
 *
 * The rules, at the close of each candle of the chosen period (bid side):
 *   - SMA(20) and SMA(50) of bid closes, from IIndicators, read at the just-closed candle and the one before it;
 *   - a crossover is SMA(20) moving from at-or-below SMA(50) to above it (up), or from at-or-above to below (down);
 *   - a crossover counts only if its direction differs from the last counted one;
 *   - a counted crossover closes any open position and opens one in its direction, both at the next candle's open;
 *   - the stop is 3 x ATR(14) from the entry fill, where ATR(14) is JForex's average true range of bid candles at the
 *     crossover candle, a measure of how much price normally moves per candle; it is a server-side stop-loss order.
 *
 * Timing, so that no future price can leak in:
 *   - onBar for a candle is called only after that candle has closed, on the first tick after it;
 *   - the indicators are asked for by the candle's open time (numberOfCandlesBefore = 2 or 1, numberOfCandlesAfter = 0),
 *     so they cover the closed candle and earlier ones only, never the candle now forming;
 *   - orders are sent from onBar and fill at the next tick, the open of the next candle.
 * Each crossover's log line carries the candle's open and close times and the time of the decision (the last tick),
 * so the timing can be checked from the log.
 *
 * Candles: JForex's candles of the chosen period, as on a JForex chart. With the default filter (WEEKENDS) the flat
 * weekend candles are skipped, both by the indicators and by the crossover logic. The daily candle follows the
 * platform's daily-candle setting.
 *
 * Every crossover and closed trade is printed to the console as one JSON object per line, prefixed "MW_EVENT ".
 */
public class MwS0Native implements IStrategy {

    // ------------------------------------------------------------------ parameters
    @Configurable("Instrument")
    public Instrument instrument = Instrument.USDJPY;
    @Configurable("Period (native JForex candles)")
    public Period period = Period.FOUR_HOURS;
    @Configurable("Candle filter for indicators and crossovers")
    public Filter filter = Filter.WEEKENDS;
    @Configurable("Fast SMA period")
    public int smaFast = 20;
    @Configurable("Slow SMA period")
    public int smaSlow = 50;
    @Configurable("ATR period")
    public int atrPeriod = 14;
    @Configurable("Stop distance, ATR multiples")
    public double stopAtrMult = 3.0;
    @Configurable("Notional per trade, USD")
    public double notionalUsd = 100_000;
    @Configurable("Maximum slippage, pips")
    public double slippagePips = 5;
    @Configurable("Close the open position when the strategy stops")
    public boolean closeOnStop = true;
    @Configurable("Print every event to the console")
    public boolean logEvents = true;

    // ------------------------------------------------------------------ state
    private IContext context;
    private IConsole console;
    private IHistory history;
    private IEngine engine;
    private IIndicators indicators;

    private int lastCounted;
    private int candles;
    private int crossovers;
    private int counted;

    private IOrder order;
    private final Map<IOrder, Trade> trades = new LinkedHashMap<>();
    private int orderCount;
    private int closedTrades;

    @Override
    public void onStart(IContext context) {
        this.context = context;
        this.console = context.getConsole();
        this.history = context.getHistory();
        this.engine = context.getEngine();
        this.indicators = context.getIndicators();
        context.setSubscribedInstruments(Collections.singleton(instrument), true);
        console.getOut().println("RUN_HEADER strategy=MwS0Native instrument=" + instrument + " period=" + period
                + " filter=" + filter + " smaFast=" + smaFast + " smaSlow=" + smaSlow + " atrPeriod=" + atrPeriod
                + " stopAtrMult=" + stopAtrMult + " notionalUsd=" + notionalUsd + " slippagePips=" + slippagePips);
    }

    // ------------------------------------------------------------------ signals
    @Override
    public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) throws JFException {
        if (instrument != this.instrument || period != this.period) {
            return;
        }
        if (filter != Filter.NO_FILTER && bidBar.getVolume() == 0) {
            return; // a flat candle the filter skips
        }
        candles++;
        long t = bidBar.getTime();
        // [the candle before, the just-closed candle]
        double[] fast = indicators.sma(instrument, period, OfferSide.BID, IIndicators.AppliedPrice.CLOSE, smaFast, filter, 2, t, 0);
        double[] slow = indicators.sma(instrument, period, OfferSide.BID, IIndicators.AppliedPrice.CLOSE, smaSlow, filter, 2, t, 0);
        if (fast.length < 2 || slow.length < 2 || Double.isNaN(fast[0]) || Double.isNaN(slow[0])
                || Double.isNaN(fast[1]) || Double.isNaN(slow[1])) {
            return;
        }
        int was = Double.compare(fast[0], slow[0]) > 0 ? 1 : (Double.compare(fast[0], slow[0]) < 0 ? -1 : 0);
        int now = Double.compare(fast[1], slow[1]) > 0 ? 1 : (Double.compare(fast[1], slow[1]) < 0 ? -1 : 0);
        int dir = now > 0 && was <= 0 ? 1 : (now < 0 && was >= 0 ? -1 : 0);
        if (dir == 0) {
            return;
        }
        crossovers++;
        boolean isCounted = dir != lastCounted;
        ITick tick = history.getLastTick(instrument);
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("ev", "cross");
        e.put("t", t);
        e.put("bar_close_t", t + period.getInterval());
        e.put("decided_t", tick == null ? null : tick.getTime());
        e.put("dir", dir);
        e.put("sma_fast", fast[1]);
        e.put("sma_slow", slow[1]);
        e.put("counted", isCounted);
        if (!isCounted) {
            emit(e);
            return;
        }
        counted++;
        lastCounted = dir;
        double[] atr = indicators.atr(instrument, period, OfferSide.BID, atrPeriod, filter, 1, t, 0);
        double a = atr.length == 1 ? atr[0] : Double.NaN;
        e.put("atr", a);
        emit(e);
        // the exit first, then the entry; both fill at the next tick, the open of the next candle
        if (order != null) {
            trades.get(order).exitReason = "crossover";
            IOrder o = order;
            order = null;
            o.close();
        }
        if (Double.isNaN(a) || tick == null) {
            console.getErr().println("NO_ENTRY t=" + t + " atr=" + a + " tick=" + tick);
            return;
        }
        enter(dir, t, a, tick);
    }

    private void enter(int dir, long crossT, double atr, ITick tick) throws JFException {
        double price = dir == 1 ? tick.getAsk() : tick.getBid();
        // a first stop from the current price; moved to the exact level once the fill is known
        double stop = orderStop(price - dir * stopAtrMult * atr);
        IEngine.OrderCommand cmd = dir == 1 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
        String label = "mws0n_" + period.name().toLowerCase() + "_" + (++orderCount);
        IOrder o = engine.submitOrder(label, instrument, cmd, units(price) / 1_000_000.0, 0, slippagePips, stop, 0);
        Trade tr = new Trade();
        tr.dir = dir;
        tr.crossT = crossT;
        tr.atr = atr;
        tr.orderStop = stop;
        trades.put(o, tr);
        order = o;
    }

    /** The tester accepts stop-loss prices in 0.1-pip steps only. */
    private double orderStop(double stop) {
        int decimals = instrument.getPipScale() + 1;
        return new java.math.BigDecimal(stop).setScale(decimals, java.math.RoundingMode.HALF_UP).doubleValue();
    }

    private double units(double price) {
        String base = instrument.getPrimaryJFCurrency().getCurrencyCode();
        double u = base.equals("USD") ? notionalUsd : notionalUsd / price;
        return Math.max(1000, Math.round(u / 1000.0) * 1000.0);
    }

    // ------------------------------------------------------------------ orders
    @Override
    public void onMessage(IMessage message) {
        IOrder o = message.getOrder();
        Trade tr = o == null ? null : trades.get(o);
        if (tr == null) {
            return;
        }
        switch (message.getType()) {
            case ORDER_FILL_OK:
                // captured now: the tester later shifts the open price to apply swaps
                tr.fill = o.getOpenPrice();
                tr.fillTime = o.getFillTime();
                tr.stop = tr.fill - tr.dir * stopAtrMult * tr.atr;
                double exact = orderStop(tr.stop);
                if (exact != o.getStopLossPrice()) {
                    try {
                        o.setStopLossPrice(exact);
                        tr.orderStop = exact;
                    } catch (JFException ex) {
                        console.getErr().println("STOP_MOVE_FAILED label=" + o.getLabel() + " stop=" + exact + " " + ex);
                    }
                }
                break;
            case ORDER_CLOSE_OK:
                logTrade(o, tr, message.getReasons().contains(IMessage.Reason.ORDER_CLOSED_BY_SL) ? "stop" : tr.exitReason);
                break;
            case ORDER_SUBMIT_REJECTED:
            case ORDER_FILL_REJECTED:
                console.getErr().println("ORDER_REJECTED label=" + o.getLabel() + " " + message.getContent());
                trades.remove(o);
                if (order == o) {
                    order = null;
                }
                break;
            default:
                break;
        }
    }

    private void logTrade(IOrder o, Trade tr, String reason) {
        if (tr.logged) {
            return;
        }
        tr.logged = true;
        closedTrades++;
        if (order == o) {
            order = null;
        }
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("ev", "trade");
        e.put("label", o.getLabel());
        e.put("dir", tr.dir);
        e.put("cross_t", tr.crossT);
        e.put("entry_t", tr.fillTime);
        e.put("entry_fill", tr.fill);
        e.put("atr", tr.atr);
        e.put("stop", tr.stop);
        e.put("order_stop", tr.orderStop);
        e.put("exit_t", o.getCloseTime());
        e.put("exit_fill", o.getClosePrice());
        e.put("exit_reason", reason == null ? "closed" : reason);
        e.put("units", o.getAmount() * 1_000_000.0);
        if (tr.fill > 0 && o.getClosePrice() > 0) {
            e.put("gross", tr.dir * Math.log(o.getClosePrice() / tr.fill));
        }
        e.put("commission_usd", o.getCommissionInUSD());
        e.put("pnl_usd", o.getProfitLossInUSD());
        emit(e);
    }

    @Override public void onTick(Instrument instrument, ITick tick) { }

    @Override public void onAccount(IAccount account) { }

    @Override
    public void onStop() {
        if (context == null) {
            return;
        }
        try {
            if (closeOnStop && order != null) {
                IOrder o = order;
                Trade tr = trades.get(o);
                tr.exitReason = "strategy_stop";
                if (o.getState() == IOrder.State.FILLED || o.getState() == IOrder.State.OPENED) {
                    o.close();
                }
                if (o.getState() == IOrder.State.CLOSED || o.getState() == IOrder.State.CANCELED) {
                    logTrade(o, tr, "strategy_stop");
                }
            }
        } catch (Exception ex) {
            console.getErr().println("STOP_CLOSE_FAILED " + ex);
        }
        console.getOut().println("RUN_SUMMARY strategy=MwS0Native instrument=" + instrument + " period=" + period
                + " candles=" + candles + " crossovers=" + crossovers + " counted=" + counted + " orders=" + orderCount
                + " trades=" + closedTrades);
    }

    private void emit(Map<String, Object> e) {
        if (!logEvents) {
            return;
        }
        StringBuilder b = new StringBuilder("{");
        boolean first = true;
        for (Map.Entry<String, Object> x : e.entrySet()) {
            if (!first) b.append(", ");
            first = false;
            b.append('"').append(x.getKey()).append("\": ");
            Object v = x.getValue();
            if (v == null || (v instanceof Double && (((Double) v).isNaN() || ((Double) v).isInfinite()))) b.append("null");
            else if (v instanceof String) b.append('"').append(v).append('"');
            else b.append(v);
        }
        console.getOut().println("MW_EVENT " + b.append('}'));
    }

    /** One order's record, from submission to close. */
    static final class Trade {
        int dir;
        long crossT;
        double atr;
        double stop = Double.NaN;
        double orderStop;
        double fill = Double.NaN;
        long fillTime;
        String exitReason;
        boolean logged;
    }
}
