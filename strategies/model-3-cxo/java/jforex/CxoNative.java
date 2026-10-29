import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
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
 * Study 3 (directive-s3 v1), S2-0 and S2-0G on USDJPY 1h, written as a native JForex strategy: the live candle feed
 * (onBar) drives it, and SMA and ATR are JForex's feed-based indicators (IIndicators.sma / atr). It keeps no candles
 * of its own. A follow-up to the earlier study 3 strategy, which feeds JForex's indicators with its own candle arrays; it is not
 * part of the study 3 freeze and is not used by the study's tests.
 *
 * The idea: trade the crossovers of a 20-bar and a 50-bar moving average of the bid close.
 *   - S2-0 takes every counted crossover;
 *   - S2-0G skips a crossover whose MA gap, |SMA20 - SMA50| / ATR(14), is below 0.042: the averages are still too
 *     close together. ATR(14) is Wilder's average true range of the bid candles, a measure of how much price normally
 *     moves per candle.
 *
 * The rules, at the close of each 1h candle (bid side), from entry to exit:
 *   1. SMA20 and SMA50 of bid closes, from IIndicators, at the just-closed candle and the one before it;
 *   2. a crossover is SMA20 moving from at-or-below SMA50 to above it (up), or from at-or-above to below (down); it
 *      counts only if its direction differs from the last counted one;
 *   3. a counted crossover closes any open position; it opens one in its direction unless S2-0G skips it or its candle
 *      opens before the study start. Orders go out from onBar and fill at the next tick, the next candle's open;
 *   4. the stop is 3 x ATR(14) of the crossover candle from the entry fill, a server-side stop-loss order, moved to the
 *      exact level once the fill is known (rounded to 0.1 pip, the tester's price step).
 *
 * Two details that keep it in line with the study:
 *   - ATR is Wilder's recursion. Asked for one value, JForex seeds the recursion only 14 candles back (a plain 14-candle
 *     mean). So ATR is asked for its last ATR_WINDOW values in one call and the last one is used; the seed then weighs
 *     (13/14)^986, about 1e-32.
 *   - Which crossovers count depends on the whole history. At the first candle, the strategy reads the last
 *     WARMUP_CANDLES values of both SMAs from the feed and replays their crossovers, so the alternation starts where the
 *     study's would be.
 *
 * Candles: JForex's 1h candles. The filter (default WEEKENDS, which also skips the flat candles of market breaks and
 * holidays) matches the study, which drops bars with zero volume. Candles with zero volume on either side are not
 * traded on. One that reaches onBar outside the weekend may mean ticks are missing (for example a failed tick download
 * in the tester): it is printed as NO_TICKS_CANDLE and counted, never silently dropped.
 *
 * Every counted crossover and closed trade is printed to the console as one JSON object per line, prefixed
 * "CXO_EVENT ", in the format of the earlier study 3 strategy, plus a "GAP t=... gap=... take=..." line per counted crossover.
 */
public class CxoNative implements IStrategy {

    public enum Version {
        S2_0("S2-0"), S2_0G("S2-0G");

        final String label;

        Version(String label) {
            this.label = label;
        }
    }

    // ------------------------------------------------------------------ parameters
    @Configurable("Instrument")
    public Instrument instrument = Instrument.USDJPY;
    @Configurable("Version: S2-0 every counted crossover, S2-0G skips MA gaps below 0.042")
    public Version version = Version.S2_0G;
    @Configurable("Candle filter for the indicators")
    public Filter filter = Filter.WEEKENDS;
    @Configurable("Study start, New York time: no position opens on a crossover before it")
    public String studyStartNy = "2014-01-01T00:00";
    @Configurable("Notional per trade, USD")
    public double notionalUsd = 100_000;
    @Configurable("Maximum slippage, pips")
    public double slippagePips = 5;
    @Configurable("Close the open position when the strategy stops")
    public boolean closeOnStop = true;
    @Configurable("Print every event to the console")
    public boolean logEvents = true;

    // the study's rule constants (directive-s3 v1)
    static final Period PERIOD = Period.ONE_HOUR;
    static final int SMA_FAST = 20;
    static final int SMA_SLOW = 50;
    static final int ATR_PERIOD = 14;
    static final double STOP_ATR_MULT = 3.0;
    static final double GAP_CUTOFF = 0.042;
    static final int ATR_WINDOW = 1000;
    static final int WARMUP_CANDLES = 2000;
    static final ZoneId NY = ZoneId.of("America/New_York");

    // ------------------------------------------------------------------ state
    private IContext context;
    private IConsole console;
    private IHistory history;
    private IEngine engine;
    private IIndicators indicators;
    private long studyStart;

    private boolean warmedUp;
    private int lastCounted;
    private int candles;
    private int noTickCandles;
    private int crossovers;
    private int counted;
    private int taken;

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
        this.studyStart = ZonedDateTime.of(LocalDateTime.parse(studyStartNy), NY).toInstant().toEpochMilli();
        context.setSubscribedInstruments(Collections.singleton(instrument), true);
        console.getOut().println("RUN_HEADER strategy=CxoNative instrument=" + instrument + " version="
                + version.label + " filter=" + filter + " studyStartNy=" + studyStartNy + " notionalUsd=" + notionalUsd
                + " slippagePips=" + slippagePips);
    }

    /** Weekend: open time from Friday 17:00 to Sunday 17:00 New York. */
    static boolean weekend(long ms) {
        ZonedDateTime z = java.time.Instant.ofEpochMilli(ms).atZone(NY);
        int dow = z.getDayOfWeek().getValue();
        int h = z.getHour();
        return (dow == 5 && h >= 17) || dow == 6 || (dow == 7 && h < 17);
    }

    private static int sign(double fast, double slow) {
        return Double.compare(fast, slow) > 0 ? 1 : (Double.compare(fast, slow) < 0 ? -1 : 0);
    }

    // ------------------------------------------------------------------ signals
    @Override
    public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) throws JFException {
        if (instrument != this.instrument || period != PERIOD) {
            return;
        }
        long t = bidBar.getTime();
        if (bidBar.getVolume() == 0 || askBar.getVolume() == 0) {
            if (!weekend(t)) {
                noTickCandles++;
                console.getErr().println("NO_TICKS_CANDLE t=" + t);
            }
            return;
        }
        candles++;
        if (!warmedUp) {
            warmUp(t);
            adopt(t);
        }
        // [the candle before, the just-closed candle]
        double[] fast = indicators.sma(instrument, PERIOD, OfferSide.BID, IIndicators.AppliedPrice.CLOSE, SMA_FAST, filter, 2, t, 0);
        double[] slow = indicators.sma(instrument, PERIOD, OfferSide.BID, IIndicators.AppliedPrice.CLOSE, SMA_SLOW, filter, 2, t, 0);
        if (fast.length < 2 || slow.length < 2 || Double.isNaN(fast[0]) || Double.isNaN(slow[0])
                || Double.isNaN(fast[1]) || Double.isNaN(slow[1])) {
            return;
        }
        int was = sign(fast[0], slow[0]), now = sign(fast[1], slow[1]);
        int dir = now > 0 && was <= 0 ? 1 : (now < 0 && was >= 0 ? -1 : 0);
        if (dir == 0 || dir == lastCounted) {
            if (dir != 0) {
                crossovers++;
            }
            return;
        }
        crossovers++;
        counted++;
        lastCounted = dir;
        double[] atrs = indicators.atr(instrument, PERIOD, OfferSide.BID, ATR_PERIOD, filter, ATR_WINDOW, t, 0);
        double atr = atrs.length > 0 ? atrs[atrs.length - 1] : Double.NaN;
        double gap = Math.abs(fast[1] - slow[1]) / atr;
        boolean take = gap >= GAP_CUTOFF;
        ITick tick = history.getLastTick(instrument);
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("ev", "cross");
        e.put("t", t);
        e.put("bar_close_t", t + PERIOD.getInterval());
        e.put("decided_t", tick == null ? null : tick.getTime());
        e.put("dir", dir);
        e.put("counted", true);
        e.put("sma_fast", fast[1]);
        e.put("sma_slow", slow[1]);
        e.put("atr", atr);
        e.put("gap", gap);
        e.put("take", take);
        String block = null;
        if (version == Version.S2_0G && !take) {
            block = "gap_below_cutoff";
        } else if (t < studyStart) {
            block = "before_study_start";
        } else if (Double.isNaN(atr) || tick == null) {
            block = "no_atr_or_tick";
        }
        if (block != null) {
            e.put("blocked", block);
        }
        emit(e);
        if (logEvents) {
            console.getOut().println("GAP t=" + t + " gap=" + gap + " take=" + take);
        }
        // the exit first, then the entry; both fill at the next tick, the open of the next candle
        if (order != null) {
            trades.get(order).exitReason = "crossover";
            IOrder o = order;
            order = null;
            o.close();
        }
        if (block == null) {
            taken++;
            enter(dir, t, atr, gap, tick);
        }
    }

    /** Sets the last counted direction from the crossovers of the last WARMUP_CANDLES candles before t. */
    private void warmUp(long t) throws JFException {
        warmedUp = true;
        double[] fast = indicators.sma(instrument, PERIOD, OfferSide.BID, IIndicators.AppliedPrice.CLOSE, SMA_FAST, filter, WARMUP_CANDLES, t, 0);
        double[] slow = indicators.sma(instrument, PERIOD, OfferSide.BID, IIndicators.AppliedPrice.CLOSE, SMA_SLOW, filter, WARMUP_CANDLES, t, 0);
        int n = Math.min(fast.length, slow.length);
        // the last element is the candle t itself, judged by onBar; replay the ones before it
        for (int k = 1; k < n - 1; k++) {
            if (Double.isNaN(fast[k - 1]) || Double.isNaN(slow[k - 1]) || Double.isNaN(fast[k]) || Double.isNaN(slow[k])) {
                continue;
            }
            int was = sign(fast[k - 1], slow[k - 1]), now = sign(fast[k], slow[k]);
            int dir = now > 0 && was <= 0 ? 1 : (now < 0 && was >= 0 ? -1 : 0);
            if (dir != 0) {
                lastCounted = dir;
            }
        }
        console.getOut().println("WARMUP_DONE candles=" + n + " lastCounted=" + lastCounted);
    }

    /**
     * After a restart: tracks a filled position of this strategy still open on the instrument, with its own stop.
     * It is closed at once if it goes against SMA20 vs SMA50 on the candle before t (the last crossover's direction);
     * a crossover on candle t itself is left to onBar.
     */
    private void adopt(long t) throws JFException {
        for (IOrder o : engine.getOrders(instrument)) {
            if (!o.getLabel().startsWith("cxost3n") || o.getState() != IOrder.State.FILLED) {
                continue;
            }
            Trade tr = new Trade();
            tr.dir = o.isLong() ? 1 : -1;
            tr.atr = Double.NaN;
            tr.gap = Double.NaN;
            tr.fill = o.getOpenPrice();
            tr.fillTime = o.getFillTime();
            tr.orderStop = o.getStopLossPrice();
            trades.put(o, tr);
            order = o;
            // the next order takes the number after the adopted one: JForex refuses a label that already exists
            String label = o.getLabel();
            orderCount = Math.max(orderCount, Integer.parseInt(label.substring(label.lastIndexOf('_') + 1)));
            Map<String, Object> e = new LinkedHashMap<>();
            e.put("ev", "adopt");
            e.put("label", o.getLabel());
            e.put("dir", tr.dir);
            e.put("entry_t", tr.fillTime);
            e.put("entry_fill", tr.fill);
            e.put("order_stop", tr.orderStop);
            emit(e);
            double[] fast = indicators.sma(instrument, PERIOD, OfferSide.BID, IIndicators.AppliedPrice.CLOSE, SMA_FAST, filter, 2, t, 0);
            double[] slow = indicators.sma(instrument, PERIOD, OfferSide.BID, IIndicators.AppliedPrice.CLOSE, SMA_SLOW, filter, 2, t, 0);
            int side = fast.length < 2 || slow.length < 2 || Double.isNaN(fast[0]) || Double.isNaN(slow[0])
                    ? 0 : sign(fast[0], slow[0]);
            if (side != 0 && side != tr.dir) {
                tr.exitReason = "missed_exit_on_restart";
                order = null;
                o.close();
            }
            return;
        }
    }

    private void enter(int dir, long crossT, double atr, double gap, ITick tick) throws JFException {
        double price = dir == 1 ? tick.getAsk() : tick.getBid();
        double stop = orderStop(price - dir * STOP_ATR_MULT * atr);
        IEngine.OrderCommand cmd = dir == 1 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
        String label = "cxost3n" + (version == Version.S2_0G ? "g" : "") + "_" + (++orderCount);
        IOrder o = engine.submitOrder(label, instrument, cmd, units(price) / 1_000_000.0, 0, slippagePips, stop, 0);
        Trade tr = new Trade();
        tr.dir = dir;
        tr.crossT = crossT;
        tr.atr = atr;
        tr.gap = gap;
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
                tr.stop = tr.fill - tr.dir * STOP_ATR_MULT * tr.atr;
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
        e.put("mode", "TICKS");
        e.put("version", version.label);
        e.put("label", o.getLabel());
        e.put("dir", tr.dir);
        e.put("cross_t", tr.crossT);
        e.put("entry_t", tr.fillTime);
        e.put("entry_fill", tr.fill);
        e.put("atr", tr.atr);
        e.put("gap", tr.gap);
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
        console.getOut().println("RUN_SUMMARY strategy=CxoNative mode=TICKS version=" + version.label
                + " candles=" + candles + " no_tick_candles=" + noTickCandles + " crossovers=" + crossovers
                + " counted=" + counted + " taken=" + taken + " orders=" + orderCount + " trades=" + closedTrades);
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
        console.getOut().println("CXO_EVENT " + b.append('}'));
    }

    /** One order's record, from submission to close. */
    static final class Trade {
        int dir;
        Long crossT;
        double atr;
        double gap;
        double stop = Double.NaN;
        double orderStop;
        double fill = Double.NaN;
        long fillTime;
        String exitReason;
        boolean logged;
    }
}
