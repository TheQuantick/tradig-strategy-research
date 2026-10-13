import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import com.dukascopy.api.Configurable;
import com.dukascopy.api.Filter;
import com.dukascopy.api.IAccount;
import com.dukascopy.api.IBar;
import com.dukascopy.api.IConsole;
import com.dukascopy.api.IContext;
import com.dukascopy.api.IEngine;
import com.dukascopy.api.IHistory;
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IOrder;
import com.dukascopy.api.IStrategy;
import com.dukascopy.api.ITick;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFException;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;
import com.dukascopy.api.RequiresFullAccess;
import com.dukascopy.api.indicators.IIndicator;
import com.dukascopy.api.indicators.IndicatorResult;
import com.dukascopy.api.indicators.InputParameterInfo;

/**
 * Study 3 (directive-s3 v1): S2-0 and S2-0G on USDJPY 1h, as one self-contained JForex strategy (spec
 * study3-validation; design D7). Everything it needs is in this file, so the JForex platform can compile it alone, and
 * the same file runs in the local headless tester (java/tester/ref-study3.sh).
 *
 * The idea: trade the crossovers of a 20-bar and a 50-bar moving average of the bid close.
 *   - S2-0 takes every counted crossover;
 *   - S2-0G skips a crossover whose MA gap, |SMA20 - SMA50| / ATR(14), is below 0.042: the averages are still too
 *     close together. ATR(14) is Wilder's average true range of the bid bars, a measure of how much price normally
 *     moves per bar.
 *
 * Prices come from JForex only: its 1h bid and ask candles (onBar, and IHistory for the warm-up). The strategy builds
 * no bars. It drops candles that open in the weekend (Friday 17:00 to Sunday 17:00 New York) and candles with zero
 * volume on either side. SMA20, SMA50 and ATR(14) are JForex's built-in "SMA" and "ATR" indicators, fed with those
 * candles.
 *
 * The rules, from entry to exit (directive-s3, "The two strategies"):
 *   1. at a 1h bar's close, SMA20 > SMA50 (as doubles) gives the trend; a crossover is a change of that sign, and it
 *      counts only if it points the other way from the last counted one;
 *   2. a counted crossover closes any open position at the next bar's open, and opens a position in its direction
 *      right after, unless S2-0G skips it or its bar opens before the study start;
 *   3. the stop is 3 x ATR(14) of the crossover bar from the entry fill, fixed; a long's stop triggers when the bid
 *      trades strictly below it, a short's when the ask trades strictly above it; a gap past the stop fills at the open;
 *   4. otherwise the trade runs to the next counted crossover, or to the end of the data.
 *
 * Two fill modes, on the same signals:
 *   - BARS: no orders. Fills are logged at the next candle's open (buys at the ask, sells at the bid) and the stop is
 *     checked on the candles. All candles from warmupFromNy to barsEndNy are read from history in onStart. Used for the
 *     Python vs Java check. In the tester, IHistory serves only candles closed before the simulated clock, so the
 *     tester window must start after barsEndNy.
 *   - TICKS: real orders, tick-by-tick fills in the tester, and the mode for manual runs in the platform. The orders
 *     of a bar's close are sent at the first tick at or after the bar's end, outside the weekend: the exit first, then
 *     the entry. The order goes in with a stop from the current price, then the stop moves to 3 x ATR from the actual
 *     fill, rounded to 0.1 pip, the tester's price step.
 *
 * With vectorDir set, onStart first runs the shared test vectors (tests/vectors/study3) through the same rules and the
 * same JForex indicators, and stops if one fails. Manual runs leave it empty.
 *
 * Every counted crossover, gap decision and closed trade is printed to the console as one JSON object per line,
 * prefixed "MW_EVENT ", plus a "GAP bar=... t=... gap=... take=..." line per counted crossover. Bar indices count the
 * kept 1h candles from the start of the warm-up; times are UTC milliseconds.
 */
@RequiresFullAccess
public class MwStudy3Strategy implements IStrategy {

    public enum Version {
        S2_0("S2-0"), S2_0G("S2-0G");

        final String label;

        Version(String label) {
            this.label = label;
        }
    }

    public enum FillMode { BARS, TICKS }

    // ------------------------------------------------------------------ parameters
    @Configurable("Instrument")
    public Instrument instrument = Instrument.USDJPY;
    @Configurable("Version: S2-0 every counted crossover, S2-0G skips MA gaps below 0.042")
    public Version version = Version.S2_0G;
    @Configurable("Fill mode: BARS logs candle fills without orders; TICKS sends real orders")
    public FillMode fillMode = FillMode.TICKS;
    @Configurable("Notional per trade, USD")
    public double notionalUsd = 100_000;
    @Configurable("Study start, New York time: no position opens on a crossover before it")
    public String studyStartNy = "2014-01-01T00:00";
    @Configurable("Warm-up start, New York time (empty: warmupBars 1h candles before the first live bar)")
    public String warmupFromNy = "";
    @Configurable("Warm-up 1h candles when warmupFromNy is empty")
    public int warmupBars = 1500;
    @Configurable("BARS mode: candles opening before this New York time are read")
    public String barsEndNy = "2021-03-01T00:00";
    @Configurable("BARS mode: historical swap table CSV (empty: no swaps)")
    public String swapsCsv = "";
    @Configurable("Shared test vectors folder for the start-up self-check (empty: no self-check)")
    public String vectorDir = "";
    @Configurable("Maximum slippage, pips")
    public double slippagePips = 5;
    @Configurable("Close the open position when the strategy stops")
    public boolean closeOnStop = true;
    @Configurable("Print every event to the console")
    public boolean logEvents = true;
    @Configurable("Print every kept 1h candle (MW_BAR lines), for data checks")
    public boolean logBars = false;
    @Configurable("Run the vector self-check only, then stop")
    public boolean selfCheckOnly = false;

    // the study's rule constants (directive-s3 v1)
    static final int SMA_FAST = 20;
    static final int SMA_SLOW = 50;
    static final int ATR_PERIOD = 14;
    static final double STOP_ATR_MULT = 3.0;
    static final double GAP_CUTOFF = 0.042;
    static final double COMMISSION = 2 * 18 / 1_000_000.0;
    /** ATR is recursive: it is computed over the last ATR_WINDOW candles. Its seed then weighs (13/14)^986, about 1e-32. */
    static final int ATR_WINDOW = 1000;

    static final long H1 = 3_600_000L;
    static final int FETCH_RETRIES = 8;
    static final int FETCH_PAUSE_SECONDS = 15;
    static final long FETCH_CHUNK_MS = 30 * 86_400_000L;
    static final ZoneId NY = ZoneId.of("America/New_York");

    // ------------------------------------------------------------------ state
    private IContext context;
    private IConsole console;
    private IHistory history;
    private IEngine engine;
    private Indicators ind;
    private Core core;
    private long lastFed = Long.MIN_VALUE;
    private boolean live;

    // TICKS mode: the orders of a bar's close, sent at the first tick at or after actAfter
    private boolean pendingExit;
    private Decision pendingEntry;
    private long actAfter;
    private IOrder order;
    private final Map<IOrder, Trade> trades = new LinkedHashMap<>();
    private int orderCount;
    private int closedTrades;
    private int skippedEntries;

    @Override
    public void onStart(IContext context) {
        this.context = context;
        this.console = context.getConsole();
        this.history = context.getHistory();
        this.engine = context.getEngine();
        context.setSubscribedInstruments(Collections.singleton(instrument), true);
        console.getOut().println("RUN_HEADER strategy=MwStudy3Strategy instrument=" + instrument + " version="
                + version.label + " fillMode=" + fillMode + " studyStartNy=" + studyStartNy + " warmupFromNy="
                + warmupFromNy + " warmupBars=" + warmupBars + " barsEndNy=" + barsEndNy + " swapsCsv=" + swapsCsv
                + " vectorDir=" + vectorDir + " notionalUsd=" + notionalUsd);
        try {
            ind = new JForexIndicators(context);
            if (!vectorDir.isEmpty()) {
                int failed = SelfCheck.run(Paths.get(vectorDir), ind, console);
                if (failed > 0) {
                    console.getErr().println("SELFCHECK_FAILED vectors=" + failed);
                    stop("selfcheck_failed");
                    return;
                }
                if (selfCheckOnly) {
                    console.getOut().println("RUN_SUMMARY strategy=MwStudy3Strategy mode=SELFCHECK failed=0");
                    stop("selfcheck_done");
                    return;
                }
            }
            SwapTable swaps = swapsCsv.isEmpty() ? SwapTable.EMPTY : SwapTable.read(Paths.get(swapsCsv), pip());
            core = new Core(version.label, SMA_FAST, SMA_SLOW, ind, nyMs(studyStartNy), this::emit);
            if (fillMode == FillMode.BARS) {
                runBars(swaps);
                stop("bars_done");
            }
        } catch (Exception e) {
            console.getErr().println("STRATEGY_FAILED " + e);
            e.printStackTrace(console.getErr());
            stop("failed");
        }
    }

    private void stop(String why) {
        console.getOut().println("RUN_STOP reason=" + why);
        context.stop();
    }

    private double pip() {
        return instrument.getPipValue();
    }

    static long nyMs(String localNy) {
        return ZonedDateTime.of(LocalDateTime.parse(localNy), NY).toInstant().toEpochMilli();
    }

    /** Weekend: open time from Friday 17:00 to Sunday 17:00 New York. */
    static boolean weekend(long ms) {
        ZonedDateTime z = Instant.ofEpochMilli(ms).atZone(NY);
        int dow = z.getDayOfWeek().getValue(); // 1 = Monday .. 7 = Sunday
        int h = z.getHour();
        return (dow == 5 && h >= 17) || dow == 6 || (dow == 7 && h < 17);
    }

    /** A candle is used unless it opens in the weekend or has zero volume on either side. */
    static boolean kept(IBar bid, IBar ask) {
        return !weekend(bid.getTime()) && bid.getVolume() > 0 && ask.getVolume() > 0;
    }

    // ------------------------------------------------------------------ BARS mode
    private void runBars(SwapTable swaps) throws Exception {
        long from = nyMs(warmupFromNy.isEmpty() ? "2013-07-01T00:00" : warmupFromNy);
        from -= Math.floorMod(from, H1);
        long end = nyMs(barsEndNy);
        long lastOpen = (end - 1) - Math.floorMod(end - 1, H1);   // the last 1h slot opening before end
        Ledger ledger = new Ledger(core, swaps, H1, this::emit);
        for (long a = from; a <= lastOpen; a += FETCH_CHUNK_MS) {
            long b = Math.min(lastOpen, a + FETCH_CHUNK_MS - H1);
            List<IBar> bid = fetch(OfferSide.BID, a, b);
            List<IBar> ask = fetch(OfferSide.ASK, a, b);
            for (int k = 0; k < bid.size(); k++) {
                IBar bb = bid.get(k), aa = ask.get(k);
                if (bb.getTime() != aa.getTime()) {
                    throw new IllegalStateException("bid and ask candle times differ at " + bb.getTime());
                }
                if (bb.getTime() >= end || !kept(bb, aa)) {
                    continue;
                }
                logBar(bb, aa);
                ledger.bar(bb.getTime(), ohlc(bb), ohlc(aa));
            }
        }
        ledger.endOfData();
        console.getOut().println("RUN_SUMMARY strategy=MwStudy3Strategy mode=BARS version=" + version.label
                + " bars=" + core.n() + " crossovers=" + core.crossovers + " counted=" + core.counted
                + " taken=" + core.taken + " trades=" + ledger.closed.size()
                + " first_bar=" + (core.n() > 0 ? core.t.get(0) : -1)
                + " last_bar=" + (core.n() > 0 ? core.t.get(core.n() - 1) : -1));
    }

    /** One candle per 1h slot with no filter; a short answer (the data server throttles) is retried. */
    private List<IBar> fetch(OfferSide side, long from, long to) throws Exception {
        long expected = (to - from) / H1 + 1;
        for (int attempt = 0; ; attempt++) {
            List<IBar> bars = history.getBars(instrument, Period.ONE_HOUR, side, Filter.NO_FILTER, from, to);
            if (bars.size() == expected) {
                return bars;
            }
            if (attempt >= FETCH_RETRIES) {
                throw new IllegalStateException("history " + side + " " + from + ".." + to + ": " + bars.size()
                        + " candles, expected " + expected);
            }
            Thread.sleep(FETCH_PAUSE_SECONDS * 1000L * (attempt + 1));
        }
    }

    private static double[] ohlc(IBar b) {
        return new double[] {b.getOpen(), b.getHigh(), b.getLow(), b.getClose()};
    }

    private void logBar(IBar bid, IBar ask) {
        if (logBars) {
            console.getOut().println("MW_BAR " + bid.getTime() + " " + bid.getOpen() + " " + bid.getHigh() + " "
                    + bid.getLow() + " " + bid.getClose() + " " + ask.getOpen() + " " + ask.getHigh() + " "
                    + ask.getLow() + " " + ask.getClose());
        }
    }

    // ------------------------------------------------------------------ TICKS mode: prices
    @Override
    public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) {
        if (fillMode != FillMode.TICKS || core == null || instrument != this.instrument || period != Period.ONE_HOUR) {
            return;
        }
        long t = bidBar.getTime();
        try {
            if (lastFed == Long.MIN_VALUE) {
                long from = warmupFromNy.isEmpty() ? t - (long) (warmupBars * H1 * 7.0 / 5.0) : nyMs(warmupFromNy);
                from -= Math.floorMod(from, H1);
                replay(from, t - H1);
                console.getOut().println("WARMUP_DONE bars=" + core.n() + " from=" + from);
            } else if (t > lastFed + H1) {
                replay(lastFed + H1, t - H1);
            }
            live = true;
            if (t > lastFed) {
                feed(bidBar, askBar);
            }
        } catch (Exception e) {
            console.getErr().println("STRATEGY_FAILED " + e);
            e.printStackTrace(console.getErr());
            stop("failed");
        }
    }

    /** Feeds the 1h candles of [from, to] (open times) from history, in chunks. */
    private void replay(long from, long to) throws Exception {
        for (long a = from; a <= to; a += FETCH_CHUNK_MS) {
            long b = Math.min(to, a + FETCH_CHUNK_MS - H1);
            List<IBar> bid = fetch(OfferSide.BID, a, b);
            List<IBar> ask = fetch(OfferSide.ASK, a, b);
            for (int k = 0; k < bid.size(); k++) {
                if (bid.get(k).getTime() != ask.get(k).getTime()) {
                    throw new IllegalStateException("bid and ask candle times differ at " + bid.get(k).getTime());
                }
                if (bid.get(k).getTime() > lastFed) {
                    feed(bid.get(k), ask.get(k));
                }
            }
        }
    }

    /** A 1h candle has closed: run the rules, and keep their orders for the next tick. */
    private void feed(IBar bid, IBar ask) {
        lastFed = bid.getTime();
        if (!kept(bid, ask)) {
            return;
        }
        logBar(bid, ask);
        Decision d = core.step(bid.getTime(), ohlc(bid), ohlc(ask), order != null);
        if (!live) {
            return;
        }
        if (d.exit) {
            pendingExit = true;
        }
        if (d.entryDir != 0) {
            pendingEntry = d;
        }
        actAfter = bid.getTime() + H1;
    }

    // ------------------------------------------------------------------ TICKS mode: orders
    @Override
    public void onTick(Instrument instrument, ITick tick) throws JFException {
        if (fillMode != FillMode.TICKS || instrument != this.instrument || (!pendingExit && pendingEntry == null)) {
            return;
        }
        long now = tick.getTime();
        if (now < actAfter || weekend(now)) {
            return;
        }
        if (pendingExit) {
            if (order != null) {
                trades.get(order).exitReason = "crossover";
                IOrder o = order;
                order = null;
                o.close();
            }
            pendingExit = false;
        }
        if (pendingEntry != null) {
            Decision d = pendingEntry;
            pendingEntry = null;
            enter(d, tick);
        }
    }

    private void enter(Decision d, ITick tick) throws JFException {
        int dir = d.entryDir;
        double price = dir == 1 ? tick.getAsk() : tick.getBid();
        if (order != null) {
            skip(d, "position_open");
            return;
        }
        double stop = orderStop(price - dir * STOP_ATR_MULT * d.atr);
        double against = dir == 1 ? tick.getBid() : tick.getAsk(); // the side the stop is checked against
        if (dir == 1 ? stop >= against : stop <= against) {
            skip(d, "stop_beyond_price");
            return;
        }
        IEngine.OrderCommand cmd = dir == 1 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
        String label = "mwst3" + (version == Version.S2_0G ? "g" : "") + "_" + (++orderCount);
        IOrder o = engine.submitOrder(label, instrument, cmd, units(price) / 1_000_000.0, 0, slippagePips, stop, 0);
        Trade tr = new Trade();
        tr.dir = dir;
        tr.crossBar = d.crossBar;
        tr.crossT = d.crossT;
        tr.entryBar = core.n();
        tr.atr = d.atr;
        tr.gap = d.gap;
        tr.orderStop = stop;
        trades.put(o, tr);
        order = o;
    }

    private void skip(Decision d, String cause) {
        skippedEntries++;
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("ev", "skipped_entry");
        e.put("version", version.label);
        e.put("dir", d.entryDir);
        e.put("cross_bar", d.crossBar);
        e.put("cause", cause);
        emit(e);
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
        e.put("cross_bar", tr.crossBar);
        e.put("cross_t", tr.crossT);
        e.put("entry_bar", tr.entryBar);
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

    @Override public void onAccount(IAccount account) { }

    @Override
    public void onStop() {
        if (context == null || fillMode != FillMode.TICKS) {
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
        console.getOut().println("RUN_SUMMARY strategy=MwStudy3Strategy mode=TICKS version=" + version.label
                + " bars=" + (core == null ? 0 : core.n()) + " crossovers=" + (core == null ? 0 : core.crossovers)
                + " counted=" + (core == null ? 0 : core.counted) + " taken=" + (core == null ? 0 : core.taken)
                + " orders=" + orderCount + " trades=" + closedTrades + " skipped=" + skippedEntries);
    }

    private void emit(Map<String, Object> e) {
        if (logEvents && console != null) {
            console.getOut().println("MW_EVENT " + Json.write(e));
            if ("cross".equals(e.get("ev")) && Boolean.TRUE.equals(e.get("counted"))) {
                console.getOut().println("GAP bar=" + e.get("bar") + " t=" + e.get("t") + " gap=" + e.get("gap")
                        + " take=" + e.get("take"));
            }
        }
    }

    /** One order's record, from submission to close (TICKS mode). */
    static final class Trade {
        int dir;
        int crossBar;
        long crossT;
        int entryBar;
        double atr;
        double gap;
        double stop = Double.NaN;
        double orderStop;
        double fill = Double.NaN;
        long fillTime;
        String exitReason;
        boolean logged;
    }

    // ------------------------------------------------------------------ indicators
    /** SMA and ATR at the last element of the given arrays. */
    interface Indicators {
        double sma(double[] x, int period);

        double atr(double[] open, double[] high, double[] low, double[] close, int period);
    }

    /** JForex's built-in "SMA" and "ATR", calculated on the strategy's own candle arrays. */
    static final class JForexIndicators implements Indicators {
        private final IIndicator sma;
        private final IIndicator atr;

        JForexIndicators(IContext context) {
            sma = context.getIndicators().getIndicator("SMA");
            atr = context.getIndicators().getIndicator("ATR");
            if (sma == null || atr == null) {
                throw new IllegalStateException("JForex indicators SMA or ATR not found");
            }
            if (sma.getInputParameterInfo(0).getType() != InputParameterInfo.Type.DOUBLE
                    || atr.getInputParameterInfo(0).getType() != InputParameterInfo.Type.PRICE) {
                throw new IllegalStateException("unexpected input types: SMA " + sma.getInputParameterInfo(0).getType()
                        + ", ATR " + atr.getInputParameterInfo(0).getType());
            }
        }

        @Override
        public double sma(double[] x, int period) {
            sma.setOptInputParameter(0, period);
            sma.setInputParameter(0, x);
            double[] out = new double[1];
            sma.setOutputParameter(0, out);
            return last(sma.calculate(x.length - 1, x.length - 1), out, x.length - 1);
        }

        @Override
        public double atr(double[] open, double[] high, double[] low, double[] close, int period) {
            int n = close.length;
            atr.setOptInputParameter(0, period);
            // JForex price input order: open, close, high, low, volume
            atr.setInputParameter(0, new double[][] {open, close, high, low, new double[n]});
            // Calculated over the whole window: asked for the last value only, ATR would seed its Wilder recursion
            // just 14 bars back (a plain 14-bar mean) instead of running it over the window.
            double[] out = new double[n];
            atr.setOutputParameter(0, out);
            IndicatorResult r = atr.calculate(0, n - 1);
            return last(r, out, n - 1);
        }

        private static double last(IndicatorResult r, double[] out, int index) {
            int k = r.getNumberOfElements();
            if (k < 1 || r.getFirstValueIndex() + k - 1 != index) {
                return Double.NaN;
            }
            return out[k - 1];
        }
    }

    // ------------------------------------------------------------------ the rules
    /** Orders from one bar's close, done at the next open: the exit first, then the entry. */
    static final class Decision {
        boolean exit;
        int entryDir;
        int crossBar = -1;
        long crossT;
        double atr = Double.NaN;
        double gap = Double.NaN;
    }

    interface Sink {
        void event(Map<String, Object> e);
    }

    /**
     * The rules, one closed 1h bar at a time: SMA comparison, counted crossovers, ATR, MA gap and the S2-0G decision.
     * step(bar i) does what happens at the close of bar i; fills at the open of bar i and the stop inside it are the
     * book's business (Ledger in BARS mode, the orders in TICKS mode) and come first.
     */
    static final class Core {
        final String version;
        final int fast, slow;
        final Indicators ind;
        final long studyStart;
        final Sink sink;
        final List<Long> t = new ArrayList<>();
        final List<double[]> bid = new ArrayList<>();
        final List<double[]> ask = new ArrayList<>();
        final List<Double> atr = new ArrayList<>();
        final List<Integer> sign = new ArrayList<>();
        int crossovers, counted, taken;
        private int lastCounted;

        Core(String version, int fast, int slow, Indicators ind, long studyStart, Sink sink) {
            this.version = version;
            this.fast = fast;
            this.slow = slow;
            this.ind = ind;
            this.studyStart = studyStart;
            this.sink = sink;
        }

        int n() {
            return t.size();
        }

        /** The bid closes of bars i-len+1..i. */
        private double[] closes(int i, int len) {
            double[] x = new double[len];
            for (int k = 0; k < len; k++) {
                x[k] = bid.get(i - len + 1 + k)[3];
            }
            return x;
        }

        double smaAt(int i, int period) {
            return ind.sma(closes(i, period), period);
        }

        private double atrAt(int i) {
            if (i < ATR_PERIOD) {
                return Double.NaN;
            }
            int len = Math.min(i + 1, ATR_WINDOW);
            double[] o = new double[len], h = new double[len], l = new double[len], c = new double[len];
            for (int k = 0; k < len; k++) {
                double[] b = bid.get(i - len + 1 + k);
                o[k] = b[0];
                h[k] = b[1];
                l[k] = b[2];
                c[k] = b[3];
            }
            return ind.atr(o, h, l, c, ATR_PERIOD);
        }

        Decision step(long time, double[] b, double[] a, boolean positionOpen) {
            int i = t.size();
            t.add(time);
            bid.add(b);
            ask.add(a);
            atr.add(atrAt(i));
            double sf = Double.NaN, ss = Double.NaN;
            int s = Integer.MIN_VALUE;   // +1 SMA fast above slow, -1 below, 0 equal; MIN_VALUE where undefined
            if (i >= slow - 1) {
                sf = smaAt(i, fast);
                ss = smaAt(i, slow);
                s = sf > ss ? 1 : (sf < ss ? -1 : 0);
            }
            sign.add(s);
            Decision d = new Decision();
            if (i < slow || sign.get(i - 1) == Integer.MIN_VALUE) {
                return d;
            }
            int was = sign.get(i - 1);
            int dir = s > 0 && was <= 0 ? 1 : (s < 0 && was >= 0 ? -1 : 0);
            if (dir == 0) {
                return d;
            }
            crossovers++;
            Map<String, Object> e = new LinkedHashMap<>();
            e.put("ev", "cross");
            e.put("bar", i);
            e.put("t", time);
            e.put("dir", dir);
            boolean isCounted = dir != lastCounted;
            e.put("counted", isCounted);
            if (isCounted) {
                counted++;
                lastCounted = dir;
                double at = atr.get(i);
                double gap = Math.abs(sf - ss) / at;
                boolean take = gap >= GAP_CUTOFF;
                e.put("sma_fast", sf);
                e.put("sma_slow", ss);
                e.put("atr", at);
                e.put("gap", gap);
                e.put("take", take);
                e.put("bid", b[0] + " " + b[1] + " " + b[2] + " " + b[3]);
                d.exit = positionOpen;
                boolean accepted = version.equals("S2-0") || take;
                String block = null;
                if (!accepted) {
                    block = "gap_below_cutoff";
                } else if (time < studyStart) {
                    block = "before_study_start";
                } else if (Double.isNaN(at)) {
                    block = "no_atr";
                }
                if (block == null) {
                    taken++;
                    d.entryDir = dir;
                    d.crossBar = i;
                    d.crossT = time;
                    d.atr = at;
                    d.gap = gap;
                } else {
                    e.put("blocked", block);
                }
            }
            if (sink != null) {
                sink.event(e);
            }
            return d;
        }
    }

    /** BARS mode: fills at the candles' opens and the stop on the candles, with the same bar order as the rules. */
    static final class Ledger {
        final Core core;
        final SwapTable swaps;
        final long barMs;
        final Sink sink;
        final List<Map<String, Object>> closed = new ArrayList<>();
        private Map<String, Object> pos;
        private boolean pendingExit;
        private Decision pendingEntry;

        Ledger(Core core, SwapTable swaps, long barMs, Sink sink) {
            this.core = core;
            this.swaps = swaps;
            this.barMs = barMs;
            this.sink = sink;
        }

        void bar(long time, double[] b, double[] a) {
            int i = core.n();   // the index this bar gets
            if (pendingExit) {
                int dir = (Integer) pos.get("dir");
                close(i, time, dir == 1 ? b[0] : a[0], "crossover");
                pendingExit = false;
            }
            if (pendingEntry != null) {
                int dir = pendingEntry.entryDir;
                double fill = dir == 1 ? a[0] : b[0];
                pos = new LinkedHashMap<>();
                pos.put("dir", dir);
                pos.put("cross_bar", pendingEntry.crossBar);
                pos.put("cross_t", pendingEntry.crossT);
                pos.put("entry_bar", i);
                pos.put("entry_t", time);
                pos.put("entry_fill", fill);
                pos.put("stop", fill - dir * STOP_ATR_MULT * pendingEntry.atr);
                pos.put("gap", pendingEntry.gap);
                pendingEntry = null;
            }
            if (pos != null) {
                int dir = (Integer) pos.get("dir");
                double stop = (Double) pos.get("stop");
                if (dir == 1 && b[2] < stop) {
                    close(i, time, Math.min(stop, b[0]), "stop");
                } else if (dir == -1 && a[1] > stop) {
                    close(i, time, Math.max(stop, a[0]), "stop");
                }
            }
            Decision d = core.step(time, b, a, pos != null);
            if (d.exit) {
                pendingExit = true;
            }
            if (d.entryDir != 0) {
                pendingEntry = d;
            }
        }

        void endOfData() {
            if (pos != null) {
                int last = core.n() - 1;
                int dir = (Integer) pos.get("dir");
                double fill = dir == 1 ? core.bid.get(last)[3] : core.ask.get(last)[3];
                close(last, core.t.get(last) + barMs, fill, "end_of_data");
            }
        }

        private void close(int i, long exitT, double fill, String reason) {
            int dir = (Integer) pos.get("dir");
            double entry = (Double) pos.get("entry_fill");
            long entryT = (Long) pos.get("entry_t");
            double swap = swaps.total(dir, entryT, exitT);
            Map<String, Object> e = new LinkedHashMap<>();
            e.put("ev", "trade");
            e.put("mode", "BARS");
            e.put("version", core.version);
            e.putAll(pos);
            e.put("exit_bar", i);
            e.put("exit_t", exitT);
            e.put("exit_fill", fill);
            e.put("exit_reason", reason);
            e.put("gross", dir * Math.log(fill / entry));
            e.put("swap", swap);
            e.put("ret", dir * Math.log(fill / entry) - COMMISSION + swap);
            closed.add(e);
            if (sink != null) {
                sink.event(e);
            }
            pos = null;
        }
    }

    /** Historical swaps (data/swaps): a rollover R with entry_t < R <= exit_t adds pips x pip / ref_bid. */
    static final class SwapTable {
        static final SwapTable EMPTY = new SwapTable(new long[0], new double[0], new double[0]);
        final long[] t;
        final double[] lng;
        final double[] sht;

        SwapTable(long[] t, double[] lng, double[] sht) {
            this.t = t;
            this.lng = lng;
            this.sht = sht;
        }

        static SwapTable read(Path csv, double pip) throws IOException {
            List<String> lines = Files.readAllLines(csv, StandardCharsets.UTF_8);
            List<String> head = java.util.Arrays.asList(lines.get(0).split(","));
            int it = head.indexOf("time_ms"), il = head.indexOf("long_pips"), is = head.indexOf("short_pips"),
                    ir = head.indexOf("ref_bid");
            List<double[]> rows = new ArrayList<>();
            for (String line : lines.subList(1, lines.size())) {
                if (line.isEmpty()) continue;
                String[] f = line.split(",");
                rows.add(new double[] {Double.parseDouble(f[it]), Double.parseDouble(f[il]),
                        Double.parseDouble(f[is]), Double.parseDouble(f[ir])});
            }
            rows.sort((x, y) -> Double.compare(x[0], y[0]));
            long[] t = new long[rows.size()];
            double[] l = new double[rows.size()], s = new double[rows.size()];
            for (int k = 0; k < rows.size(); k++) {
                double[] r = rows.get(k);
                t[k] = (long) r[0];
                l[k] = r[1] * pip / r[3];
                s[k] = r[2] * pip / r[3];
            }
            return new SwapTable(t, l, s);
        }

        double total(int dir, long entryT, long exitT) {
            double sum = 0;
            for (int k = 0; k < t.length; k++) {
                if (t[k] > entryT && t[k] <= exitT) {
                    sum += dir == 1 ? lng[k] : sht[k];
                }
            }
            return sum;
        }
    }

    // ------------------------------------------------------------------ self-check on the shared vectors
    static final class SelfCheck {
        static final String[] PRICE_KEYS = {"entry_fill", "stop", "exit_fill"};
        static final String[] EXACT_KEYS = {"dir", "cross_bar", "entry_bar", "exit_bar"};

        /** Runs every vector with bars; returns the number that failed. */
        @SuppressWarnings("unchecked")
        static int run(Path dir, Indicators ind, IConsole console) throws IOException {
            List<Path> files = new ArrayList<>();
            try (DirectoryStream<Path> s = Files.newDirectoryStream(dir, "*.json")) {
                s.forEach(files::add);
            }
            Collections.sort(files);
            int failed = 0, ran = 0;
            for (Path f : files) {
                Map<String, Object> v = (Map<String, Object>) Json.parse(new String(Files.readAllBytes(f), StandardCharsets.UTF_8));
                List<Object> bars = (List<Object>) v.get("bars");
                if (bars == null || bars.isEmpty()) {
                    continue;   // period-only vectors are Python's
                }
                ran++;
                List<String> errors = new ArrayList<>();
                for (String version : new String[] {"S2-0", "S2-0G"}) {
                    check(v, version, ind, errors);
                }
                if (errors.isEmpty()) {
                    console.getOut().println("SELFCHECK_OK vector=" + v.get("name"));
                } else {
                    failed++;
                    for (String e : errors) {
                        console.getErr().println("SELFCHECK_FAIL vector=" + v.get("name") + " " + e);
                    }
                }
            }
            console.getOut().println("SELFCHECK_DONE ran=" + ran + " failed=" + failed);
            return failed;
        }

        @SuppressWarnings("unchecked")
        static void check(Map<String, Object> v, String version, Indicators ind, List<String> errors) {
            Map<String, Object> p = (Map<String, Object>) v.get("params");
            Map<String, Object> exp = (Map<String, Object>) v.get("expected");
            List<Map<String, Object>> events = new ArrayList<>();
            Core core = new Core(version, num(p.get("sma_fast")).intValue(), num(p.get("sma_slow")).intValue(), ind,
                    nyMs((String) p.get("study_start_ny")), events::add);
            Ledger ledger = new Ledger(core, SwapTable.EMPTY, num(p.get("bar_minutes")).longValue() * 60_000L, null);
            for (Object o : (List<Object>) v.get("bars")) {
                Map<String, Object> r = (Map<String, Object>) o;
                ledger.bar(Instant.parse((String) r.get("t")).toEpochMilli(), arr(r.get("bid")), arr(r.get("ask")));
            }
            ledger.endOfData();
            String tag = version + " ";
            // crossovers, with counted flags
            List<Map<String, Object>> cross = new ArrayList<>();
            for (Map<String, Object> e : events) {
                if ("cross".equals(e.get("ev"))) cross.add(e);
            }
            List<Map<String, Object>> wantCross = (List<Map<String, Object>>) exp.get("crossovers");
            if (cross.size() != wantCross.size()) {
                errors.add(tag + "crossovers " + cross.size() + " != " + wantCross.size());
                return;
            }
            for (int k = 0; k < cross.size(); k++) {
                Map<String, Object> g = cross.get(k), w = wantCross.get(k);
                if (num(g.get("bar")).intValue() != num(w.get("bar")).intValue()
                        || num(g.get("dir")).intValue() != num(w.get("dir")).intValue()
                        || !g.get("counted").equals(w.get("counted"))) {
                    errors.add(tag + "crossover " + k + " " + g + " != " + w);
                }
            }
            // gaps and decisions
            List<Map<String, Object>> counted = new ArrayList<>();
            for (Map<String, Object> e : cross) {
                if (Boolean.TRUE.equals(e.get("counted"))) counted.add(e);
            }
            List<Map<String, Object>> wantGaps = (List<Map<String, Object>>) exp.get("gaps");
            if (counted.size() != wantGaps.size()) {
                errors.add(tag + "gaps " + counted.size() + " != " + wantGaps.size());
            } else {
                for (int k = 0; k < counted.size(); k++) {
                    Map<String, Object> g = counted.get(k), w = wantGaps.get(k);
                    for (String key : new String[] {"sma_fast", "sma_slow", "atr", "gap"}) {
                        if (Math.abs(num(g.get(key)).doubleValue() - num(w.get(key)).doubleValue()) > 1e-9) {
                            errors.add(tag + "bar " + w.get("bar") + " " + key + " " + g.get(key) + " != " + w.get(key));
                        }
                    }
                    if (!g.get("take").equals(w.get("take"))) {
                        errors.add(tag + "bar " + w.get("bar") + " take " + g.get("take") + " != " + w.get("take"));
                    }
                }
            }
            // trades
            List<Map<String, Object>> want = (List<Map<String, Object>>) ((Map<String, Object>) exp.get("trades")).get(version);
            List<Map<String, Object>> got = ledger.closed;
            if (got.size() != want.size()) {
                errors.add(tag + "trades " + got.size() + " != " + want.size());
                return;
            }
            for (int k = 0; k < got.size(); k++) {
                Map<String, Object> g = got.get(k), w = want.get(k);
                for (String key : EXACT_KEYS) {
                    if (num(g.get(key)).longValue() != num(w.get(key)).longValue()) {
                        errors.add(tag + "trade " + k + " " + key + " " + g.get(key) + " != " + w.get(key));
                    }
                }
                if (!g.get("exit_reason").equals(w.get("exit_reason"))) {
                    errors.add(tag + "trade " + k + " exit_reason " + g.get("exit_reason") + " != " + w.get("exit_reason"));
                }
                for (String key : PRICE_KEYS) {
                    if (Math.abs(num(g.get(key)).doubleValue() - num(w.get(key)).doubleValue()) > 1e-9) {
                        errors.add(tag + "trade " + k + " " + key + " " + g.get(key) + " != " + w.get(key));
                    }
                }
                if (Math.abs(num(g.get("ret")).doubleValue() - num(w.get("ret")).doubleValue()) > 1e-12) {
                    errors.add(tag + "trade " + k + " ret " + g.get("ret") + " != " + w.get("ret"));
                }
            }
        }

        static Number num(Object o) {
            return (Number) o;
        }

        @SuppressWarnings("unchecked")
        static double[] arr(Object o) {
            List<Object> l = (List<Object>) o;
            double[] x = new double[l.size()];
            for (int k = 0; k < x.length; k++) {
                x[k] = ((Number) l.get(k)).doubleValue();
            }
            return x;
        }
    }

    // ------------------------------------------------------------------ JSON
    /** A minimal JSON reader (copied from java/src/MwS1Reference.java) and writer, so the file needs no library. */
    static final class Json {
        private final String s;
        private int i;

        private Json(String s) {
            this.s = s;
        }

        static Object parse(String s) {
            Json j = new Json(s);
            Object v = j.value();
            j.ws();
            if (j.i != s.length()) {
                throw new IllegalArgumentException("trailing data at " + j.i);
            }
            return v;
        }

        private void ws() {
            while (i < s.length() && Character.isWhitespace(s.charAt(i))) {
                i++;
            }
        }

        private Object value() {
            ws();
            char c = s.charAt(i);
            if (c == '{') {
                Map<String, Object> m = new LinkedHashMap<>();
                i++;
                ws();
                if (s.charAt(i) == '}') { i++; return m; }
                while (true) {
                    ws();
                    String k = string();
                    ws();
                    expect(':');
                    m.put(k, value());
                    ws();
                    if (s.charAt(i) == ',') { i++; continue; }
                    expect('}');
                    return m;
                }
            }
            if (c == '[') {
                List<Object> l = new ArrayList<>();
                i++;
                ws();
                if (s.charAt(i) == ']') { i++; return l; }
                while (true) {
                    l.add(value());
                    ws();
                    if (s.charAt(i) == ',') { i++; continue; }
                    expect(']');
                    return l;
                }
            }
            if (c == '"') return string();
            if (s.startsWith("true", i)) { i += 4; return Boolean.TRUE; }
            if (s.startsWith("false", i)) { i += 5; return Boolean.FALSE; }
            if (s.startsWith("null", i)) { i += 4; return null; }
            int st = i;
            while (i < s.length() && "+-0123456789.eE".indexOf(s.charAt(i)) >= 0) {
                i++;
            }
            return Double.parseDouble(s.substring(st, i));
        }

        private String string() {
            expect('"');
            StringBuilder b = new StringBuilder();
            while (s.charAt(i) != '"') {
                char c = s.charAt(i++);
                if (c == '\\') {
                    char e = s.charAt(i++);
                    switch (e) {
                        case 'n': b.append('\n'); break;
                        case 't': b.append('\t'); break;
                        case 'u': b.append((char) Integer.parseInt(s.substring(i, i + 4), 16)); i += 4; break;
                        default: b.append(e);
                    }
                } else {
                    b.append(c);
                }
            }
            i++;
            return b.toString();
        }

        private void expect(char c) {
            if (s.charAt(i) != c) {
                throw new IllegalArgumentException("expected '" + c + "' at " + i);
            }
            i++;
        }

        static String write(Map<String, Object> m) {
            StringBuilder b = new StringBuilder("{");
            boolean first = true;
            for (Map.Entry<String, Object> e : m.entrySet()) {
                if (!first) b.append(", ");
                first = false;
                b.append('"').append(e.getKey()).append("\": ");
                Object v = e.getValue();
                if (v == null || (v instanceof Double && (((Double) v).isNaN() || ((Double) v).isInfinite()))) b.append("null");
                else if (v instanceof String) b.append('"').append(v).append('"');
                else b.append(v);
            }
            return b.append('}').toString();
        }
    }
}
