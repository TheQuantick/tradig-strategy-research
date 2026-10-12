import java.time.Instant;
import java.time.LocalDate;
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

/**
 * S2, trend with pattern filter (directive-s2 v1), as a self-contained JForex strategy. Everything it needs is in this
 * file, so the JForex GUI can compile it alone.
 *
 * The idea: trade the crossovers of a 20-bar and a 50-bar moving average, and use the S1 patterns as a filter.
 *   - S2-0: every counted crossover trades (the plain trend benchmark);
 *   - S2-A: a crossover trades only if an S1 breakout in the same direction happened in the last 20 bars;
 *   - S2-B: a crossover trades unless the latest S1 breakout in the last 20 bars points the other way.
 * One version trades per run (parameter version); the console log says what the other two would have accepted.
 *
 * Prices come from JForex only. The strategy reads JForex's 15-minute bid and ask candles (onBar, plus IHistory for
 * the warm-up and for any gap), drops weekend bars (Friday 17:00 to Sunday 17:00 New York) and bars with zero volume
 * on either side, and builds its own timeframe bars from them: 1h on the UTC hour, 4h and 1d anchored at 17:00 New
 * York. These are the study's bars (spec market-data), not JForex's native 4h and daily candles.
 *
 * The rules are those of the frozen Java reference (src/MwS2Reference.java), turned into a bar-by-bar engine:
 *   - SMA(20) and SMA(50) of bid closes, compared in integer price steps (0.001 for JPY pairs, 0.00001 otherwise);
 *   - a crossover at a bar's close is counted only if its direction differs from the last counted one;
 *   - a counted crossover closes any open position at the next bar's open and, if the version accepts it, opens a
 *     position in its direction right after;
 *   - the stop is 3 x ATR(14) from the entry fill, where ATR(14) is Wilder's average true range of bid bars at the
 *     crossover bar, a measure of how much price normally moves per bar; it is a server-side stop-loss order;
 *   - S1 breakouts are the entry signals of the S1 rules (θ, turning points, setups), run here with no position.
 *
 * What differs from the study, because the strategy trades real orders:
 *   - fills, commission and swaps are JForex's own, not the bars-only fill model;
 *   - "the next bar's open" is the first tick at or after the end of the crossover bar, outside the weekend;
 *   - the order goes in with a stop from the current price, then the stop moves to 3 x ATR from the actual fill,
 *     rounded to 0.1 pip, the tester's price step;
 *   - the moving averages, ATR and S1 detector start on the warm-up bars read from history, not on the first
 *     exported bar; ATR and the S1 turning points can differ from the study for a while after the warm-up start.
 *
 * Every S1 breakout, crossover and closed trade is printed to the console as one JSON object per line, prefixed
 * "MW_EVENT ". Bar indices count timeframe bars from the start of the warm-up.
 */
public class MwS2Strategy implements IStrategy {

    public enum Tf {
        M15("15m", 15 * 60_000L), H1("1h", 3_600_000L), H4("4h", 4 * 3_600_000L), D1("1d", 86_400_000L);

        final String label;
        final long ms;

        Tf(String label, long ms) {
            this.label = label;
            this.ms = ms;
        }
    }

    public enum Version {
        S2_0("S2-0"), S2_A("S2-A"), S2_B("S2-B");

        final String label;

        Version(String label) {
            this.label = label;
        }
    }

    // ------------------------------------------------------------------ parameters
    @Configurable("Instrument")
    public Instrument instrument = Instrument.USDJPY;
    @Configurable("Timeframe (built from 15-minute bid/ask; 4h and 1d anchored at 17:00 New York)")
    public Tf timeframe = Tf.H4;
    @Configurable("Version: S2-0 no filter, S2-A same-direction breakout, S2-B no opposite breakout")
    public Version version = Version.S2_A;
    @Configurable("Notional per trade, USD")
    public double notionalUsd = 100_000;
    @Configurable("Warm-up timeframe bars read from history")
    public int warmupBars = 600;
    @Configurable("Maximum slippage, pips")
    public double slippagePips = 5;
    @Configurable("Close the open position when the strategy stops")
    public boolean closeOnStop = true;
    @Configurable("Print every event to the console")
    public boolean logEvents = true;

    // the study's rule constants (directive-s2 v1, and directive v1 for the S1 breakouts)
    static final int SMA_FAST = 20;
    static final int SMA_SLOW = 50;
    static final int BREAKOUT_WINDOW = 20;
    static final int ATR_PERIOD = 14;
    static final double STOP_ATR_MULT = 3.0;
    static final int SIGMA_WINDOW = 100;
    static final double THETA_MULT = 5.0;
    static final int EXPIRY_BARS = 60;
    static final int TIME_STOP_BARS = 60;

    static final long M15 = 15 * 60_000L;
    static final int FETCH_RETRIES = 8;
    static final int FETCH_PAUSE_SECONDS = 15;
    static final long FETCH_CHUNK_MS = 30 * 86_400_000L;

    // ------------------------------------------------------------------ state
    private IContext context;
    private IConsole console;
    private IHistory history;
    private IEngine engine;
    private Aggregator agg;
    private S1Core s1;
    private S2Core core;
    private long lastFed = Long.MIN_VALUE;
    private boolean live;

    // actions decided at a bar's close, done at the next tick at or after actAfter
    private boolean pendingExit;
    private int pendingDir;
    private int pendingCross = -1;
    private double pendingAtr;
    private long actAfter;

    // the position: at most one order at a time
    private IOrder order;
    private final Map<IOrder, Trade> trades = new LinkedHashMap<>();
    private int orderCount;
    private int closedTrades;
    private int skippedEntries;

    /** The S1 rules run with no position: only their signals (the breakouts) are used. */
    private static final Book NO_POSITION = new Book() {
        @Override public boolean open() { return false; }
        @Override public int dir() { return 0; }
        @Override public int entryBar() { return -1; }
        @Override public String entryBlock(int bar) { return "breakout_only"; }
    };

    private final S2Book book = new S2Book() {
        @Override public boolean open() { return order != null; }
        @Override public String entryBlock(int bar) { return live ? null : "warm_up"; }
    };

    @Override
    public void onStart(IContext context) {
        this.context = context;
        this.console = context.getConsole();
        this.history = context.getHistory();
        this.engine = context.getEngine();
        context.setSubscribedInstruments(Collections.singleton(instrument), true);
        agg = new Aggregator(timeframe);
        s1 = new S1Core(null);
        core = new S2Core(version.label, priceScale(instrument), this::emit);
        console.getOut().println("RUN_HEADER strategy=MwS2Strategy instrument=" + instrument + " tf=" + timeframe.label
                + " version=" + version.label + " notionalUsd=" + notionalUsd + " warmupBars=" + warmupBars
                + " slippagePips=" + slippagePips + " closeOnStop=" + closeOnStop);
    }

    /** Integer price steps for the moving averages: 0.001 for JPY pairs (pip scale 2), 0.00001 otherwise. */
    static long priceScale(Instrument instrument) {
        return Math.round(Math.pow(10, instrument.getPipScale() + 1));
    }

    // ------------------------------------------------------------------ prices
    @Override
    public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) {
        if (instrument != this.instrument || period != Period.FIFTEEN_MINS) {
            return;
        }
        long t = bidBar.getTime();
        try {
            if (lastFed == Long.MIN_VALUE) {
                long from = Market.bucket(t - (long) (warmupBars * timeframe.ms * 7.0 / 5.0) - 7 * 86_400_000L, timeframe);
                replay(from, t - M15);
                console.getOut().println("WARMUP_DONE bars=" + core.n() + " tps=" + s1.tps.size());
            } else if (t > lastFed + M15) {
                replay(lastFed + M15, t - M15);
            }
            live = true;
            if (t > lastFed) {
                feed(t, bidBar, askBar);
            }
        } catch (Exception e) {
            console.getErr().println("STRATEGY_FAILED " + e);
            e.printStackTrace(console.getErr());
            context.stop();
        }
    }

    /** Feeds the 15-minute candles of [from, to] (open times) from history, in chunks. */
    private void replay(long from, long to) throws Exception {
        for (long a = from; a <= to; a += FETCH_CHUNK_MS) {
            long b = Math.min(to, a + FETCH_CHUNK_MS - M15);
            List<IBar> bid = fetch(OfferSide.BID, a, b);
            List<IBar> ask = fetch(OfferSide.ASK, a, b);
            for (int k = 0; k < bid.size(); k++) {
                if (bid.get(k).getTime() != ask.get(k).getTime()) {
                    throw new IllegalStateException("bid and ask candle times differ at " + bid.get(k).getTime());
                }
                if (bid.get(k).getTime() > lastFed) {
                    feed(bid.get(k).getTime(), bid.get(k), ask.get(k));
                }
            }
        }
    }

    /** One candle per 15-minute slot with no filter; a short answer (the data server throttles) is retried. */
    private List<IBar> fetch(OfferSide side, long from, long to) throws Exception {
        long expected = (to - from) / M15 + 1;
        for (int attempt = 0; ; attempt++) {
            List<IBar> bars = history.getBars(instrument, Period.FIFTEEN_MINS, side, Filter.NO_FILTER, from, to);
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

    private void feed(long t, IBar bid, IBar ask) throws JFException {
        lastFed = t;
        agg.add(t, ohlc(bid), ohlc(ask), bid.getVolume(), ask.getVolume(), this::onTimeframeBar);
    }

    private static double[] ohlc(IBar b) {
        return new double[] {b.getOpen(), b.getHigh(), b.getLow(), b.getClose()};
    }

    /** A timeframe bar has closed: run the rules and keep their orders for the next open. */
    private void onTimeframeBar(long t, double[] bid, double[] ask, long nextOpen) {
        int brk = s1.step(t, bid, ask, NO_POSITION).signalDir;
        S2Decision d = core.step(t, bid, ask, brk, book);
        if (!live) {
            return;
        }
        if (d.exit) {
            pendingExit = true;
        }
        if (d.entryDir != 0) {
            pendingDir = d.entryDir;
            pendingCross = d.crossBar;
            pendingAtr = d.atr;
        }
        actAfter = nextOpen;
    }

    // ------------------------------------------------------------------ orders
    @Override
    public void onTick(Instrument instrument, ITick tick) throws JFException {
        if (instrument != this.instrument || (!pendingExit && pendingCross < 0)) {
            return;
        }
        long now = tick.getTime();
        if (now < actAfter || Market.weekend(now)) {
            return;
        }
        // the exit first, then the entry
        if (pendingExit) {
            if (order != null) {
                trades.get(order).exitReason = "crossover";
                IOrder o = order;
                order = null;
                o.close();
            }
            pendingExit = false;
        }
        if (pendingCross >= 0) {
            int cross = pendingCross;
            pendingCross = -1;
            enter(pendingDir, cross, pendingAtr, tick);
        }
    }

    private void enter(int dir, int crossBar, double atr, ITick tick) throws JFException {
        double price = dir == 1 ? tick.getAsk() : tick.getBid();
        if (order != null) {
            skip(dir, crossBar, "position_open");
            return;
        }
        // a first stop from the current price; moved to the exact level once the fill is known
        double stop = orderStop(price - dir * STOP_ATR_MULT * atr);
        double against = dir == 1 ? tick.getBid() : tick.getAsk(); // the side the stop is checked against
        if (dir == 1 ? stop >= against : stop <= against) {
            skip(dir, crossBar, "stop_beyond_price");
            return;
        }
        IEngine.OrderCommand cmd = dir == 1 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
        String label = "mws2" + version.label.substring(3).toLowerCase() + "_" + timeframe.label + "_" + (++orderCount);
        IOrder o = engine.submitOrder(label, instrument, cmd, units(price) / 1_000_000.0, 0, slippagePips, stop, 0);
        Trade tr = new Trade();
        tr.dir = dir;
        tr.crossBar = crossBar;
        tr.entryBar = core.n(); // the bar now forming
        tr.atr = atr;
        tr.orderStop = stop;
        trades.put(o, tr);
        order = o;
    }

    private void skip(int dir, int crossBar, String cause) {
        skippedEntries++;
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("ev", "skipped_entry");
        e.put("version", version.label);
        e.put("dir", dir);
        e.put("cross_bar", crossBar);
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
        e.put("version", version.label);
        e.put("label", o.getLabel());
        e.put("dir", tr.dir);
        e.put("cross_bar", tr.crossBar);
        e.put("entry_bar", tr.entryBar);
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
        console.getOut().println("RUN_SUMMARY strategy=MwS2Strategy instrument=" + instrument + " tf=" + timeframe.label
                + " version=" + version.label + " bars=" + (core == null ? 0 : core.n())
                + " breakouts=" + (core == null ? 0 : core.breakouts) + " crossovers=" + (core == null ? 0 : core.crossovers)
                + " counted=" + (core == null ? 0 : core.counted) + " orders=" + orderCount + " trades=" + closedTrades
                + " skipped=" + skippedEntries);
    }

    private void emit(Map<String, Object> e) {
        if (logEvents && console != null) {
            console.getOut().println("MW_EVENT " + Json.write(e));
        }
    }

    /** One order's record, from submission to close. */
    static final class Trade {
        int dir;
        int crossBar;
        int entryBar;
        double atr;
        double stop = Double.NaN;
        double orderStop;
        double fill = Double.NaN;
        long fillTime;
        String exitReason;
        boolean logged;
    }

    // ------------------------------------------------------------------ S2 rules
    /** What the S2 rules need to know about the position. */
    interface S2Book {
        boolean open();
        /** Null if an entry decided at the close of this bar may trade, else the cause it may not. */
        String entryBlock(int bar);
    }

    /** Orders from one bar's close, done at the next open: the exit first, then the entry. */
    static final class S2Decision {
        boolean exit;
        int entryDir;
        int crossBar = -1;
        double atr = Double.NaN;
    }

    /**
     * S2 rules, one bar at a time: the integer SMA comparison, counted crossovers, Wilder's ATR and the three filters
     * of the frozen reference. step(bar i) does what the reference's loop does at the close of bar i, for one version;
     * the fills at the open of bar i and the stop inside it are the book's business and must be done before step.
     */
    static final class S2Core {
        static final String[] VERSIONS = {"S2-0", "S2-A", "S2-B"};

        final String version;
        final long scale;
        final Sink sink;
        final List<Long> t = new ArrayList<>();
        final List<double[]> bid = new ArrayList<>();
        final List<Long> prefix = new ArrayList<>();
        final List<Integer> sign = new ArrayList<>();
        final List<Double> atr = new ArrayList<>();
        final List<Integer> brk = new ArrayList<>();
        int breakouts, crossovers, counted;
        private int lastCounted;
        private double atrSum;
        private double atrLast = Double.NaN;

        S2Core(String version, long scale, Sink sink) {
            this.version = version;
            this.scale = scale;
            this.sink = sink;
            prefix.add(0L);
        }

        int n() {
            return t.size();
        }

        S2Decision step(long time, double[] b, double[] a, int brkDir, S2Book book) {
            int i = t.size();
            t.add(time);
            bid.add(b);
            brk.add(brkDir);
            // +1 if SMA fast is above SMA slow, -1 below, 0 equal; Integer.MIN_VALUE where undefined
            prefix.add(prefix.get(i) + Math.round(b[3] * scale));
            int s = Integer.MIN_VALUE;
            if (i >= SMA_SLOW - 1) {
                long sf = prefix.get(i + 1) - prefix.get(i + 1 - SMA_FAST);
                long ss = prefix.get(i + 1) - prefix.get(i + 1 - SMA_SLOW);
                s = Long.signum(SMA_SLOW * sf - SMA_FAST * ss);
            }
            sign.add(s);
            atr.add(atr(i));
            if (brkDir != 0) {
                breakouts++;
                Map<String, Object> e = new LinkedHashMap<>();
                e.put("ev", "breakout");
                e.put("bar", i);
                e.put("dir", brkDir);
                e.put("t", time);
                emit(e);
            }
            S2Decision d = new S2Decision();
            // a crossover at the close
            if (i >= SMA_SLOW && sign.get(i - 1) != Integer.MIN_VALUE) {
                int was = sign.get(i - 1), now = sign.get(i);
                int dir = now > 0 && was <= 0 ? 1 : (now < 0 && was >= 0 ? -1 : 0);
                if (dir != 0) {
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
                        for (String v : VERSIONS) {
                            e.put(v, accept(v, i, dir));
                        }
                        d.exit = book.open();
                        if (accept(version, i, dir)) {
                            String block = book.entryBlock(i);
                            if (block == null && Double.isNaN(atr.get(i))) {
                                block = "no_atr";
                            }
                            if (block == null) {
                                d.entryDir = dir;
                                d.crossBar = i;
                                d.atr = atr.get(i);
                            } else {
                                e.put("blocked", block);
                            }
                        }
                    }
                    emit(e);
                }
            }
            return d;
        }

        /** Wilder's ATR on bid bars: TR from bar 1; first value on bar ATR_PERIOD, the mean of TR 1..ATR_PERIOD. */
        private double atr(int i) {
            if (i == 0) {
                return Double.NaN;
            }
            double h = bid.get(i)[1], l = bid.get(i)[2], pc = bid.get(i - 1)[3];
            double tr = Math.max(h - l, Math.max(Math.abs(h - pc), Math.abs(l - pc)));
            if (i < ATR_PERIOD) {
                atrSum += tr;
                return Double.NaN;
            }
            if (i == ATR_PERIOD) {
                atrSum += tr;
                atrLast = atrSum / ATR_PERIOD;
            } else {
                atrLast = ((ATR_PERIOD - 1) * atrLast + tr) / ATR_PERIOD;
            }
            return atrLast;
        }

        /** S2-0 takes every counted crossover; S2-A needs a same-direction breakout in the window; S2-B needs the
         *  latest breakout in the window not to point the other way. */
        boolean accept(String v, int i, int dir) {
            if (v.equals("S2-0")) {
                return true;
            }
            int latest = 0;
            boolean same = false;
            for (int k = Math.max(0, i - BREAKOUT_WINDOW + 1); k <= i; k++) {
                if (brk.get(k) != 0) {
                    latest = brk.get(k);
                    if (brk.get(k) == dir) same = true;
                }
            }
            return v.equals("S2-A") ? same : latest != -dir;
        }

        private void emit(Map<String, Object> e) {
            if (sink != null) {
                sink.event(e);
            }
        }
    }

    // ------------------------------------------------------------------ market data
    static final class Market {
        static final ZoneId NY = ZoneId.of("America/New_York");

        /** Weekend: open time from Friday 17:00 to Sunday 17:00 New York. */
        static boolean weekend(long ms) {
            ZonedDateTime z = Instant.ofEpochMilli(ms).atZone(NY);
            int dow = z.getDayOfWeek().getValue(); // 1 = Monday .. 7 = Sunday
            int h = z.getHour();
            return (dow == 5 && h >= 17) || dow == 6 || (dow == 7 && h < 17);
        }

        /** UTC start of the timeframe bar containing a 15-minute bar opening at ms. */
        static long bucket(long ms, Tf tf) {
            switch (tf) {
                case M15:
                    return ms;
                case H1:
                    return ms - Math.floorMod(ms, 3_600_000L);
                case H4: {
                    LocalDateTime local = Instant.ofEpochMilli(ms).atZone(NY).toLocalDateTime().withMinute(0).withSecond(0).withNano(0);
                    int back = Math.floorMod(local.getHour() - 17, 4);
                    return ZonedDateTime.of(local.minusHours(back), NY).toInstant().toEpochMilli(); // overlap: earlier offset
                }
                case D1: {
                    LocalDateTime local = Instant.ofEpochMilli(ms).atZone(NY).toLocalDateTime();
                    LocalDate day = local.minusHours(17).toLocalDate();
                    return ZonedDateTime.of(day.atTime(17, 0), NY).toInstant().toEpochMilli();
                }
                default:
                    throw new IllegalArgumentException("timeframe " + tf);
            }
        }
    }

    /**
     * Builds timeframe bars from 15-minute candles fed in time order: weekend candles and candles with zero volume on
     * either side are dropped; a timeframe bar is the first open, highest high, lowest low and last close of its
     * candles, per side. A bar is handed out as soon as its last 15-minute slot has been fed.
     */
    static final class Aggregator {
        interface Out {
            void bar(long t, double[] bid, double[] ask, long nextOpen);
        }

        final Tf tf;
        long key;
        double[] b;
        double[] a;

        Aggregator(Tf tf) {
            this.tf = tf;
        }

        void add(long t, double[] bid, double[] ask, double bidVol, double askVol, Out out) {
            long k = Market.bucket(t, tf);
            if (b != null && k != key) {
                flush(out, t);
            }
            if (!Market.weekend(t) && bidVol > 0 && askVol > 0) {
                if (b == null) {
                    key = k;
                    b = bid.clone();
                    a = ask.clone();
                } else {
                    b[1] = Math.max(b[1], bid[1]);
                    b[2] = Math.min(b[2], bid[2]);
                    b[3] = bid[3];
                    a[1] = Math.max(a[1], ask[1]);
                    a[2] = Math.min(a[2], ask[2]);
                    a[3] = ask[3];
                }
            }
            if (b != null && Market.bucket(t + M15, tf) != key) {
                flush(out, t + M15);
            }
        }

        void flush(Out out, long nextOpen) {
            if (b != null) {
                double[] bb = b, aa = a;
                b = null;
                a = null;
                out.bar(key, bb, aa, nextOpen);
            }
        }
    }

    // ------------------------------------------------------------------ rules
    static final class Tp {
        final char type; // 'H' or 'L'
        final double price;
        final int extremeBar;
        final int confirmBar;

        Tp(char type, double price, int extremeBar, int confirmBar) {
            this.type = type;
            this.price = price;
            this.extremeBar = extremeBar;
            this.confirmBar = confirmBar;
        }
    }

    static final class Setup {
        final int id;
        final String kind;
        final int dir;
        final double neckline;
        final double stop;
        final int activationBar;

        Setup(int id, String kind, int dir, double neckline, double stop, int activationBar) {
            this.id = id;
            this.kind = kind;
            this.dir = dir;
            this.neckline = neckline;
            this.stop = stop;
            this.activationBar = activationBar;
        }
    }

    /** What the rules need to know about the position. */
    interface Book {
        boolean open();
        int dir();
        int entryBar();
        /** Null if an entry signalled at the close of this bar may trade, else the cause it may not. */
        String entryBlock(int bar);
    }

    interface Sink {
        void event(Map<String, Object> e);
    }

    /** Orders from one bar's close, done at the next open: the exit first, then the entry. */
    static final class Decision {
        String exit;
        Setup entry;
        int signalBar = -1;
        int signalDir; // the taken signal's direction, whether it trades or not
    }

    /**
     * S1 rules, one bar at a time: θ, the turning-point detector and the setup engine of the frozen reference, fed bar
     * by bar. step(bar i) does what the reference's loop does at the close of bar i; the fills at the open of bar i and
     * the stop inside it are the Book's business and must be done before step is called.
     */
    static final class S1Core {
        final List<Long> t = new ArrayList<>();
        final List<double[]> bid = new ArrayList<>();
        final List<double[]> ask = new ArrayList<>();
        final List<Double> ret = new ArrayList<>();
        final List<Double> theta = new ArrayList<>();
        final List<Tp> tps = new ArrayList<>();
        final Sink sink;
        int signals;

        // detector
        private int start = -1;
        private char seek = 'B';
        private double hi, lo, run = Double.NaN;
        private int hiBar, loBar, runBar = -1;

        // setups
        private List<Setup> active = new ArrayList<>();
        private int nextId = 1;

        S1Core(Sink sink) {
            this.sink = sink;
        }

        int n() {
            return t.size();
        }

        Decision step(long time, double[] b, double[] a, Book book) {
            int i = t.size();
            t.add(time);
            bid.add(b);
            ask.add(a);
            ret.add(i == 0 ? 0.0 : Math.log(b[3]) - Math.log(bid.get(i - 1)[3]));
            theta.add(theta(i));
            Tp tp = detect(i);
            return engine(i, tp, book);
        }

        /** θ_i = mult x sample sd of the window log returns ending at bar i (NaN before bar window). */
        private double theta(int i) {
            if (i < SIGMA_WINDOW) {
                return Double.NaN;
            }
            double sum = 0;
            for (int j = i - SIGMA_WINDOW + 1; j <= i; j++) {
                sum += ret.get(j);
            }
            double mean = sum / SIGMA_WINDOW;
            double ss = 0;
            for (int j = i - SIGMA_WINDOW + 1; j <= i; j++) {
                double d = ret.get(j) - mean;
                ss += d * d;
            }
            return THETA_MULT * Math.sqrt(ss / (SIGMA_WINDOW - 1));
        }

        private double hb(int i) { return bid.get(i)[1]; }
        private double lb(int i) { return bid.get(i)[2]; }
        private double th(int i) { return theta.get(i); }

        /** The turning point confirmed at the close of bar i, if any (bid highs, lows and closes). */
        private Tp detect(int i) {
            if (start < 0) {
                if (Double.isNaN(th(i))) {
                    return null;
                }
                start = i;
                hi = hb(i);
                hiBar = i;
                lo = lb(i);
                loBar = i;
            }
            double logC = Math.log(bid.get(i)[3]);
            Tp tp = null;
            if (seek == 'B') {
                // two-sided search first
                if (i > start) {
                    if (hb(i) > hi) { hi = hb(i); hiBar = i; }
                    if (lb(i) < lo) { lo = lb(i); loBar = i; }
                }
                boolean high = Math.log(hi) - logC >= th(hiBar);
                boolean low = logC - Math.log(lo) >= th(loBar);
                if (high && low) {
                    if (hiBar <= loBar) { low = false; } else { high = false; }
                }
                if (high) {
                    tp = new Tp('H', hi, hiBar, i);
                    seek = 'L';
                    runBar = argExtreme(hiBar + 1, i, false);
                    run = runBar < 0 ? Double.NaN : lb(runBar);
                } else if (low) {
                    tp = new Tp('L', lo, loBar, i);
                    seek = 'H';
                    runBar = argExtreme(loBar + 1, i, true);
                    run = runBar < 0 ? Double.NaN : hb(runBar);
                }
            } else if (seek == 'H') {
                if (runBar < 0 || hb(i) > run) { run = hb(i); runBar = i; }
                if (Math.log(run) - logC >= th(runBar)) {
                    tp = new Tp('H', run, runBar, i);
                    seek = 'L';
                    runBar = argExtreme(runBar + 1, i, false);
                    run = runBar < 0 ? Double.NaN : lb(runBar);
                }
            } else {
                if (runBar < 0 || lb(i) < run) { run = lb(i); runBar = i; }
                if (logC - Math.log(run) >= th(runBar)) {
                    tp = new Tp('L', run, runBar, i);
                    seek = 'H';
                    runBar = argExtreme(runBar + 1, i, true);
                    run = runBar < 0 ? Double.NaN : hb(runBar);
                }
            }
            if (tp != null) {
                tps.add(tp);
            }
            return tp;
        }

        /** First bar in [from, to] with the highest bid high (high=true) or lowest bid low; -1 if empty. */
        private int argExtreme(int from, int to, boolean high) {
            int best = -1;
            for (int i = from; i <= to; i++) {
                if (best < 0 || (high ? hb(i) > hb(best) : lb(i) < lb(best))) {
                    best = i;
                }
            }
            return best;
        }

        private Decision engine(int i, Tp tp, Book book) {
            Decision d = new Decision();
            if (tp != null) {
                Map<String, Object> e = new LinkedHashMap<>();
                e.put("ev", "tp");
                e.put("type", String.valueOf(tp.type));
                e.put("price", tp.price);
                e.put("extreme_bar", tp.extremeBar);
                e.put("confirm_bar", tp.confirmBar);
                e.put("extreme_t", t.get(tp.extremeBar));
                e.put("confirm_t", t.get(i));
                emit(e);
            }
            // exits decided at the close
            boolean open = book.open();
            if (open) {
                char opposite = book.dir() == 1 ? 'H' : 'L';
                if (tp != null && tp.type == opposite) {
                    d.exit = "opposite_tp";
                } else if (i == book.entryBar() + TIME_STOP_BARS - 1) {
                    d.exit = "time";
                }
            }
            boolean positionOpen = open && d.exit == null;
            double close = bid.get(i)[3];
            // cancellations of earlier setups
            List<Setup> kept = new ArrayList<>();
            for (Setup s : active) {
                boolean beyondStop = s.dir == 1 ? close < s.stop : close > s.stop;
                if (beyondStop) {
                    setupEvent(i, "cancel", s, "stop_close");
                } else if (tp != null) {
                    setupEvent(i, "cancel", s, "new_tp");
                } else {
                    kept.add(s);
                }
            }
            active = kept;
            // activations: doubles before head-and-shoulders
            if (tp != null) {
                for (Setup proto : shapes(tps.size() - 1, th(tp.extremeBar), i)) {
                    Setup s = new Setup(nextId++, proto.kind, proto.dir, proto.neckline, proto.stop, i);
                    if (positionOpen) {
                        setupEvent(i, "discard", s, "position_open");
                    } else {
                        setupEvent(i, "activate", s, null);
                        active.add(s);
                    }
                }
            }
            // signals, then expiry
            List<Setup> sig = new ArrayList<>();
            for (Setup s : active) {
                if (s.dir == 1 ? close > s.neckline : close < s.neckline) {
                    sig.add(s);
                }
            }
            if (!sig.isEmpty()) {
                Setup taken = sig.get(0);
                for (int k = 1; k < sig.size(); k++) {
                    setupEvent(i, "discard", sig.get(k), "not_taken");
                }
                String block = book.entryBlock(i);
                if (block == null && positionOpen) {
                    block = "position_open"; // one position at a time
                }
                setupEvent(i, "signal", taken, block);
                signals++;
                d.signalDir = taken.dir;
                if (block == null) {
                    d.entry = taken;
                    d.signalBar = i;
                }
                active.removeAll(sig);
            }
            kept = new ArrayList<>();
            for (Setup s : active) {
                if (i - s.activationBar + 1 >= EXPIRY_BARS) {
                    setupEvent(i, "cancel", s, "expiry");
                } else {
                    kept.add(s);
                }
            }
            active = kept;
            return d;
        }

        /** Setups completed by turning point k (the just-confirmed one), θ at its extreme bar. */
        private List<Setup> shapes(int k, double theta, int bar) {
            List<Setup> out = new ArrayList<>();
            if (k >= 3) {
                Tp p1 = tps.get(k - 3), p2 = tps.get(k - 2), p3 = tps.get(k - 1), p4 = tps.get(k);
                boolean near = Math.abs(Math.log(p4.price) - Math.log(p2.price)) <= 0.5 * theta;
                if (p4.type == 'L' && p3.price < p1.price && near) out.add(new Setup(0, "DB", 1, p3.price, p4.price, bar));
                if (p4.type == 'H' && p3.price > p1.price && near) out.add(new Setup(0, "DT", -1, p3.price, p4.price, bar));
            }
            if (k >= 4) {
                Tp p1 = tps.get(k - 4), p3 = tps.get(k - 2), p4 = tps.get(k - 1), p5 = tps.get(k);
                if (p5.type == 'H' && p3.price > p1.price && p3.price > p5.price) out.add(new Setup(0, "HS", -1, p4.price, p5.price, bar));
                if (p5.type == 'L' && p3.price < p1.price && p3.price < p5.price) out.add(new Setup(0, "IHS", 1, p4.price, p5.price, bar));
            }
            return out;
        }

        private void setupEvent(int bar, String kind, Setup s, String cause) {
            Map<String, Object> e = new LinkedHashMap<>();
            e.put("ev", "setup");
            e.put("kind", kind);
            e.put("setup", s.kind);
            e.put("id", s.id);
            e.put("bar", bar);
            e.put("t", t.get(bar));
            e.put("neckline", s.neckline);
            e.put("stop", s.stop);
            if (cause != null) {
                e.put("cause", cause);
            }
            emit(e);
        }

        private void emit(Map<String, Object> e) {
            if (sink != null) {
                sink.event(e);
            }
        }
    }

    // ------------------------------------------------------------------ minimal JSON writer
    static final class Json {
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
