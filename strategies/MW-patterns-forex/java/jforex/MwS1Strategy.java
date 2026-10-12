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
 * S1, modified (directive v1): double top/bottom and head-and-shoulders breakouts on swing turning points, as a
 * self-contained JForex strategy. Everything it needs is in this file, so the JForex GUI can compile it alone.
 *
 * Prices come from JForex only. The strategy reads JForex's 15-minute bid and ask candles (onBar, plus IHistory for
 * the warm-up and for any gap), drops weekend bars (Friday 17:00 to Sunday 17:00 New York) and bars with zero volume
 * on either side, and builds its own timeframe bars from them: 1h on the UTC hour, 4h and 1d anchored at 17:00 New
 * York. These are the study's bars (spec market-data), not JForex's native 4h and daily candles.
 *
 * The rules are those of the frozen Java reference (src/MwS1Reference.java), turned into a bar-by-bar engine:
 *   - θ, the reversal threshold: 5 x the sample standard deviation of the last 100 bid-close log returns;
 *   - turning points: a swing high (low) is confirmed when the bid close falls (rises) θ below (above) the running
 *     extreme, in log terms, with θ read at the extreme bar;
 *   - setups: double bottom/top on four turning points, head-and-shoulders on five; a setup is cancelled by a close
 *     beyond its stop, a new turning point, or after 60 bars;
 *   - entry: a bid close beyond the neckline; the trade opens at the next bar's open, with the stop at the setup's
 *     last turning point;
 *   - exits: the stop (a server-side stop-loss order), an opposite turning point, or the time stop 60 bars after the
 *     entry bar; the last two close at the next bar's open.
 *
 * What differs from the study, because the strategy trades real orders:
 *   - fills, commission and swaps are JForex's own, not the bars-only fill model;
 *   - "the next bar's open" is the first tick at or after the end of the signal bar, outside the weekend;
 *   - the stop-loss price is the setup's stop rounded to 0.1 pip, the tester's price step;
 *   - one position at a time (spec trade-execution): a signal while a position is open and not exiting is skipped
 *     and logged, and an entry whose stop is already beyond the current price is skipped and logged;
 *   - the detector starts on the warm-up bars read from history, not on the first exported bar, so the first
 *     turning points can differ from the study until both have confirmed a turning point on the same bar.
 *
 * Every turning point, setup event and closed trade is printed to the console as one JSON object per line, prefixed
 * "MW_EVENT ". Bar indices count timeframe bars from the start of the warm-up.
 */
public class MwS1Strategy implements IStrategy {

    public enum Tf {
        M15("15m", 15 * 60_000L), H1("1h", 3_600_000L), H4("4h", 4 * 3_600_000L), D1("1d", 86_400_000L);

        final String label;
        final long ms;

        Tf(String label, long ms) {
            this.label = label;
            this.ms = ms;
        }
    }

    // ------------------------------------------------------------------ parameters
    @Configurable("Instrument")
    public Instrument instrument = Instrument.USDJPY;
    @Configurable("Timeframe (built from 15-minute bid/ask; 4h and 1d anchored at 17:00 New York)")
    public Tf timeframe = Tf.H4;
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

    // the study's rule constants (directive v1)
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
    private S1Core core;
    private long lastFed = Long.MIN_VALUE;
    private boolean live;

    // actions decided at a bar's close, done at the next tick at or after actAfter
    private String pendingExit;
    private Setup pendingEntry;
    private int pendingSignalBar;
    private long actAfter;

    // the position: at most one order at a time
    private IOrder order;
    private final Map<IOrder, Trade> trades = new LinkedHashMap<>();
    private int orderCount;
    private int closedTrades;
    private int skippedEntries;

    private final Book book = new Book() {
        @Override public boolean open() { return order != null; }
        @Override public int dir() { return trades.get(order).dir; }
        @Override public int entryBar() { return trades.get(order).entryBar; }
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
        core = new S1Core(this::emit);
        console.getOut().println("RUN_HEADER strategy=MwS1Strategy instrument=" + instrument + " tf=" + timeframe.label
                + " notionalUsd=" + notionalUsd + " warmupBars=" + warmupBars + " slippagePips=" + slippagePips
                + " closeOnStop=" + closeOnStop);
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
                console.getOut().println("WARMUP_DONE bars=" + core.n() + " tps=" + core.tps.size());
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
        Decision d = core.step(t, bid, ask, book);
        if (!live) {
            return;
        }
        if (d.exit != null) {
            pendingExit = d.exit;
        }
        if (d.entry != null) {
            pendingEntry = d.entry;
            pendingSignalBar = d.signalBar;
        }
        actAfter = nextOpen;
    }

    // ------------------------------------------------------------------ orders
    @Override
    public void onTick(Instrument instrument, ITick tick) throws JFException {
        if (instrument != this.instrument || (pendingExit == null && pendingEntry == null)) {
            return;
        }
        long now = tick.getTime();
        if (now < actAfter || Market.weekend(now)) {
            return;
        }
        // the exit first, then the entry
        if (pendingExit != null) {
            if (order != null) {
                trades.get(order).exitReason = pendingExit;
                IOrder o = order;
                order = null;
                o.close();
            }
            pendingExit = null;
        }
        if (pendingEntry != null) {
            Setup s = pendingEntry;
            pendingEntry = null;
            enter(s, tick);
        }
    }

    private void enter(Setup s, ITick tick) throws JFException {
        if (order != null) {
            skip(s, "position_open");
            return;
        }
        double stop = orderStop(s.stop);
        double against = s.dir == 1 ? tick.getBid() : tick.getAsk(); // the side the stop is checked against
        if (s.dir == 1 ? stop >= against : stop <= against) {
            skip(s, "stop_beyond_price");
            return;
        }
        double price = s.dir == 1 ? tick.getAsk() : tick.getBid();
        IEngine.OrderCommand cmd = s.dir == 1 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
        String label = "mws1_" + timeframe.label + "_" + (++orderCount);
        IOrder o = engine.submitOrder(label, instrument, cmd, units(price) / 1_000_000.0, 0, slippagePips, stop, 0);
        Trade tr = new Trade();
        tr.setup = s.kind;
        tr.dir = s.dir;
        tr.signalBar = pendingSignalBar;
        tr.entryBar = core.n(); // the bar now forming
        tr.stop = s.stop;
        tr.orderStop = stop;
        trades.put(o, tr);
        order = o;
    }

    private void skip(Setup s, String cause) {
        skippedEntries++;
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("ev", "skipped_entry");
        e.put("setup", s.kind);
        e.put("id", s.id);
        e.put("signal_bar", pendingSignalBar);
        e.put("stop", s.stop);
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
        e.put("setup", tr.setup);
        e.put("dir", tr.dir);
        e.put("signal_bar", tr.signalBar);
        e.put("entry_bar", tr.entryBar);
        e.put("entry_t", tr.fillTime);
        e.put("entry_fill", tr.fill);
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
        console.getOut().println("RUN_SUMMARY strategy=MwS1Strategy instrument=" + instrument + " tf=" + timeframe.label
                + " bars=" + (core == null ? 0 : core.n()) + " tps=" + (core == null ? 0 : core.tps.size())
                + " signals=" + (core == null ? 0 : core.signals) + " orders=" + orderCount + " trades=" + closedTrades
                + " skipped=" + skippedEntries);
    }

    private void emit(Map<String, Object> e) {
        if (logEvents && console != null) {
            console.getOut().println("MW_EVENT " + Json.write(e));
        }
    }

    /** One order's record, from submission to close. */
    static final class Trade {
        String setup;
        int dir;
        int signalBar;
        int entryBar;
        double stop;
        double orderStop;
        double fill = Double.NaN;
        long fillTime;
        String exitReason;
        boolean logged;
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
