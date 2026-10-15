import java.time.Instant;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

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
 * Neckline breakout with a trend filter (OpenSpec change breakout-trend-filter), as a native JForex strategy.
 *
 * Single module, as required by docs/jforex-strategy-implementaion-rules.md: the platform candle feed (onBar) of the
 * tested period drives it, SMA and ATR are JForex's built-in indicators on bid candles, and only what has no built-in
 * equivalent is coded here: sigma (the volatility of the last 100 bid close-to-close log returns), the turning-point
 * detector and the four pattern setups. It runs unchanged in the headless tester and in the JForex platform.
 *
 * The rules, at the close of each candle, in the step order of the Python engine (engine/execution.py):
 *   1. fills at the open of this candle: a scheduled exit, then a scheduled entry;
 *   2. the stop inside this candle (long: bid low strictly below the stop; short: ask high strictly above it);
 *   3. a turning point confirmed at the close (a swing of at least theta = 5 x sigma from the running extreme);
 *   4. close-based exits: the opposite turning point, or the time stop (exit at the open of entry candle + 60);
 *   5. setup cancellations: close beyond the stop level, a new turning point;
 *   6. activation of the setups the turning point completes (double top/bottom, head-and-shoulders, inverse);
 *   7. breakouts: the first active setup with a close strictly beyond its neckline is taken only if
 *      SMA20 vs SMA50 agrees with its direction (modes TREND, TREND_GAP) and, in TREND_GAP, the MA gap
 *      |SMA20 - SMA50| / ATR(14) is at least minGap; every setup that broke out is removed;
 *   8. setup expiry on the 60th candle after activation.
 *
 * Positions: the decision logic runs on a bar-model ledger (fills at candle opens, stops at the worse of the stop level
 * and the open), which is what the Python engine is compared with. Real orders follow it so the strategy also trades:
 * a market order at the next tick with a server-side stop-loss at the setup's stop, and a market close for the other
 * exits. Both the bar-model and the real fills are logged.
 *
 * Warm-up: at the first candle, the last REPLAY_CANDLES + 100 candles before it are read from history and run through
 * the same logic with no entries, so the detector and the setups start in the state the Python engine reaches on the
 * same candles. The first live candle's time is printed (WARMUP_DONE first_live_t=...); the Python validation run
 * uses the same candles and blocks entries whose fill is before first_live_t + 1 ms.
 *
 * Every event is printed as one JSON object per line, prefixed "MW_EVENT ".
 */
public class MwBreakoutTrend implements IStrategy {

    public enum Mode { NONE, TREND, TREND_GAP }

    // ------------------------------------------------------------------ parameters
    @Configurable("Instrument")
    public Instrument instrument = Instrument.USDJPY;
    @Configurable("Period")
    public Period period = Period.ONE_HOUR;
    @Configurable("Filter mode: NONE (unfiltered breakout), TREND (gap filter off), TREND_GAP (gap filter on)")
    public Mode mode = Mode.TREND;
    @Configurable("min_gap for TREND_GAP (calibrated per pair and timeframe by the Python engine)")
    public double minGap = Double.NaN;
    @Configurable("Candle filter for indicators and history")
    public Filter filter = Filter.WEEKENDS;
    @Configurable("Study start, UTC ISO instant: no entry fills before it")
    public String studyStartUtc = "2014-01-01T00:00:00Z";
    @Configurable("Notional per trade, USD")
    public double notionalUsd = 100_000;
    @Configurable("Maximum slippage, pips")
    public double slippagePips = 5;
    @Configurable("Close the open position when the strategy stops")
    public boolean closeOnStop = true;
    @Configurable("Print every event to the console")
    public boolean logEvents = true;

    // the study's frozen constants
    static final int SIGMA_WINDOW = 100;
    static final double THETA_MULT = 5.0;
    static final double DOUBLE_TOLERANCE = 0.5;
    static final int EXPIRY_BARS = 60;
    static final int TIME_STOP_BARS = 60;
    static final int SMA_FAST = 20;
    static final int SMA_SLOW = 50;
    static final int ATR_PERIOD = 14;
    static final int ATR_WINDOW = 1000;
    static final int REPLAY_CANDLES = 2000;
    static final ZoneId NY = ZoneId.of("America/New_York");

    // ------------------------------------------------------------------ platform
    private IContext context;
    private IConsole console;
    private IHistory history;
    private IEngine engine;
    private IIndicators indicators;
    private long studyStart;
    private Instrument conversion;

    // ------------------------------------------------------------------ state
    private boolean warmedUp;
    private boolean replaying;
    private long firstLiveT = Long.MAX_VALUE;
    private int barIndex = -1;            // valid candles seen, replay included
    private int candles;
    private long lastT = -1;
    private int noTickCandles;
    private final Detector detector = new Detector();
    private final List<TurningPoint> tps = new ArrayList<>();
    private final List<Setup> active = new ArrayList<>();
    private int nextSetupId = 1;
    private Position pos;
    private String pendingExit;
    private Position pendingEntry;
    private int orderCount;
    private int modelTrades;
    private int realTrades;
    private final Map<IOrder, RealTrade> orders = new LinkedHashMap<>();
    private final Set<String> loggedOrders = new HashSet<>();

    /** Candle data the detector needs from the candle being processed, plus history look-ups. */
    interface BarAccess {
        /** Highest high (wantHigh) or lowest low strictly after time `afterT` up to and including `toT`; first wins. */
        Extreme range(long afterT, long toT, boolean wantHigh) throws JFException;

        /** theta at the candle opening at time t. */
        double theta(long t) throws JFException;
    }

    @Override
    public void onStart(IContext context) {
        this.context = context;
        this.console = context.getConsole();
        this.history = context.getHistory();
        this.engine = context.getEngine();
        this.indicators = context.getIndicators();
        this.studyStart = Instant.parse(studyStartUtc).toEpochMilli();
        Set<Instrument> subs = new HashSet<>();
        subs.add(instrument);
        conversion = conversionInstrument(instrument);
        if (conversion != null) {
            subs.add(conversion);
        }
        context.setSubscribedInstruments(subs, true);
        if (mode == Mode.TREND_GAP && Double.isNaN(minGap)) {
            console.getErr().println("CONFIG_ERROR mode=TREND_GAP needs minGap");
            context.stop();
            return;
        }
        console.getOut().println("RUN_HEADER strategy=MwBreakoutTrend instrument=" + instrument + " period=" + period
                + " mode=" + mode + " minGap=" + minGap + " filter=" + filter + " studyStartUtc=" + studyStartUtc
                + " notionalUsd=" + notionalUsd + " slippagePips=" + slippagePips);
    }

    // ------------------------------------------------------------------ candles
    @Override
    public void onBar(Instrument inst, Period p, IBar askBar, IBar bidBar) throws JFException {
        if (inst != instrument || p != period) {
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
        if (!warmedUp) {
            warmUp(t);
        }
        candles++;
        lastT = t;
        process(t, bar(bidBar), bar(askBar), liveAccess());
    }

    private static double[] bar(IBar b) {
        return new double[]{b.getOpen(), b.getHigh(), b.getLow(), b.getClose()};
    }

    /** Runs the last REPLAY_CANDLES + 100 candles before t through the same logic, with no entries. */
    private void warmUp(long t) throws JFException {
        warmedUp = true;
        firstLiveT = t;
        int count = REPLAY_CANDLES + SIGMA_WINDOW;
        long prev = history.getPreviousBarStart(period, t);
        List<IBar> bids = history.getBars(instrument, period, OfferSide.BID, filter, count, prev, 0);
        List<IBar> asks = history.getBars(instrument, period, OfferSide.ASK, filter, count, prev, 0);
        List<double[]> b = new ArrayList<>(), a = new ArrayList<>();
        List<Long> times = new ArrayList<>();
        for (int k = 0; k < Math.min(bids.size(), asks.size()); k++) {
            if (bids.get(k).getVolume() == 0 || asks.get(k).getVolume() == 0 || bids.get(k).getTime() != asks.get(k).getTime()) {
                continue;
            }
            b.add(bar(bids.get(k)));
            a.add(bar(asks.get(k)));
            times.add(bids.get(k).getTime());
        }
        int n = times.size();
        double[] theta = new double[n];
        for (int k = 0; k < n; k++) {
            theta[k] = k < SIGMA_WINDOW ? Double.NaN : THETA_MULT * sigmaOf(b, k);
        }
        BarAccess replay = new BarAccess() {
            @Override public Extreme range(long afterT, long toT, boolean wantHigh) {
                Extreme e = null;
                for (int k = 0; k < n; k++) {
                    long tk = times.get(k);
                    if (tk <= afterT || tk > toT) continue;
                    double px = wantHigh ? b.get(k)[1] : b.get(k)[2];
                    if (e == null || (wantHigh ? px > e.price : px < e.price)) e = new Extreme(px, tk, theta[k]);
                }
                return e;
            }

            @Override public double theta(long tk) {
                int k = times.indexOf(tk);
                return k < 0 ? Double.NaN : theta[k];
            }
        };
        replaying = true;
        for (int k = 0; k < n; k++) {
            process(times.get(k), b.get(k), a.get(k), replay);
        }
        replaying = false;
        console.getOut().println("WARMUP_DONE candles=" + n + " first_replay_t=" + (n > 0 ? times.get(0) : -1)
                + " first_live_t=" + firstLiveT + " turning_points=" + tps.size());
    }

    /** sigma at index k of a list of bid candles: sample sd of the 100 log returns ending at k (mean first, oldest first). */
    private static double sigmaOf(List<double[]> b, int k) {
        double[] r = new double[SIGMA_WINDOW];
        for (int j = 0; j < SIGMA_WINDOW; j++) {
            int i = k - SIGMA_WINDOW + 1 + j;
            r[j] = Math.log(b.get(i)[3]) - Math.log(b.get(i - 1)[3]);
        }
        return sd(r);
    }

    private static double sd(double[] r) {
        double s = 0;
        for (double x : r) s += x;
        double mean = s / r.length;
        double v = 0;
        for (double x : r) v += (x - mean) * (x - mean);
        return Math.sqrt(v / (r.length - 1));
    }

    /** Detector look-ups served from the platform history during live candles. */
    private BarAccess liveAccess() {
        return new BarAccess() {
            @Override public Extreme range(long afterT, long toT, boolean wantHigh) throws JFException {
                long from = history.getNextBarStart(period, afterT);
                if (from > toT) {
                    return null;  // confirmed on its own extreme candle: the range is empty
                }
                List<IBar> bars = history.getBars(instrument, period, OfferSide.BID, filter, from, toT);
                Extreme e = null;
                for (IBar x : bars) {
                    if (x.getVolume() == 0 || x.getTime() <= afterT || x.getTime() > toT) continue;
                    double px = wantHigh ? x.getHigh() : x.getLow();
                    if (e == null || (wantHigh ? px > e.price : px < e.price)) e = new Extreme(px, x.getTime(), Double.NaN);
                }
                if (e != null) e.theta = theta(e.t);
                return e;
            }

            @Override public double theta(long tk) throws JFException {
                // a few spare candles, so the last 101 candles with ticks are always available
                List<IBar> bars = history.getBars(instrument, period, OfferSide.BID, filter, SIGMA_WINDOW + 21, tk, 0);
                List<double[]> b = new ArrayList<>();
                for (IBar x : bars) {
                    if (x.getVolume() > 0) b.add(bar(x));
                }
                return b.size() < SIGMA_WINDOW + 1 ? Double.NaN : THETA_MULT * sigmaOf(b, b.size() - 1);
            }
        };
    }

    /** One valid candle through the eight steps. bid and ask are {open, high, low, close}. */
    private void process(long t, double[] bid, double[] ask, BarAccess access) throws JFException {
        barIndex++;
        // 1. fills at the open
        if (pendingExit != null) {
            closeModel(t, pos.dir == 1 ? bid[0] : ask[0], pendingExit);
            pendingExit = null;
        }
        if (pendingEntry != null) {
            pendingEntry.entryIndex = barIndex;
            pendingEntry.entryT = t;
            pendingEntry.entryFill = pendingEntry.dir == 1 ? ask[0] : bid[0];
            pos = pendingEntry;
            pendingEntry = null;
        }
        // 2. the stop
        boolean exitTriggered = false;
        if (pos != null) {
            if (pos.dir == 1 && bid[2] < pos.stop) {
                closeModel(t, Math.min(pos.stop, bid[0]), "stop");
                exitTriggered = true;
            } else if (pos.dir == -1 && ask[1] > pos.stop) {
                closeModel(t, Math.max(pos.stop, ask[0]), "stop");
                exitTriggered = true;
            }
        }
        // 3. turning point at the close
        TurningPoint tp = detector.step(t, bid[1], bid[2], bid[3], access);
        if (tp != null) {
            tps.add(tp);
            if (tps.size() > 5) tps.remove(0);
            Map<String, Object> e = ev("tp");
            e.put("type", tp.type);
            e.put("price", tp.price);
            e.put("extreme_t", tp.extremeT);
            e.put("confirm_t", tp.confirmT);
            emit(e);
        }
        // 4. close-based exits
        if (pos != null) {
            boolean opposite = tp != null && tp.type.equals(pos.dir == 1 ? "H" : "L");
            if (opposite) {
                pendingExit = "opposite_tp";
            } else if (barIndex == pos.entryIndex + TIME_STOP_BARS - 1) {
                pendingExit = "time";
            }
            exitTriggered = exitTriggered || pendingExit != null;
            if (pendingExit != null) {
                closeReal(pendingExit);
            }
        }
        boolean positionOpen = pos != null && !exitTriggered;
        // 5. cancellations
        double close = bid[3];
        List<Setup> survivors = new ArrayList<>();
        for (Setup s : active) {
            boolean beyondStop = s.dir == 1 ? close < s.stop : close > s.stop;
            if (beyondStop) setupEvent(t, "cancel", s, "stop_close");
            else if (tp != null) setupEvent(t, "cancel", s, "new_tp");
            else survivors.add(s);
        }
        active.clear();
        active.addAll(survivors);
        // 6. activations
        if (tp != null) {
            for (Setup s : match(tp)) {
                s.id = nextSetupId++;
                s.activationIndex = barIndex;
                if (positionOpen) {
                    setupEvent(t, "discard", s, "position_open");
                } else {
                    setupEvent(t, "activate", s, null);
                    active.add(s);
                }
            }
        }
        // 7. breakouts
        List<Setup> broken = new ArrayList<>();
        for (Setup s : active) {
            if (s.dir == 1 ? close > s.neckline : close < s.neckline) broken.add(s);
        }
        if (!broken.isEmpty()) {
            Setup taken = broken.get(0);
            double[] ind = trendAndGap(t);
            for (int k = 1; k < broken.size(); k++) {
                setupEvent(t, "discard", broken.get(k), "not_taken");
                breakoutEvent(t, broken.get(k), "not_taken", ind);
            }
            boolean trendOk = mode == Mode.NONE || (taken.dir == 1 ? ind[0] > ind[1] : ind[0] < ind[1]);
            boolean gapOk = mode != Mode.TREND_GAP || ind[2] >= minGap;
            String outcome;
            if (positionOpen) outcome = "position_open";
            else if (!trendOk) outcome = "rejected_trend";
            else if (!gapOk) outcome = "rejected_gap";
            else if (replaying || t + 1 < firstLiveT) outcome = "before_study";
            else if (history.getNextBarStart(period, t) < studyStart) outcome = "before_study";
            else outcome = "taken";
            if (outcome.equals("taken")) {
                setupEvent(t, "signal", taken, null);
                Position np = new Position();
                np.setup = taken.kind;
                np.dir = taken.dir;
                np.signalT = t;
                np.stop = taken.stop;
                np.gap = ind[2];
                np.smaFast = ind[0];
                np.smaSlow = ind[1];
                pendingEntry = np;
                openReal(np, t);
            } else if (outcome.equals("before_study")) {
                setupEvent(t, "signal", taken, "before_study");
            } else {
                setupEvent(t, outcome.equals("position_open") ? "discard" : "reject", taken, outcome);
            }
            breakoutEvent(t, taken, outcome, ind);
            active.removeAll(broken);
        }
        // 8. expiry
        survivors = new ArrayList<>();
        for (Setup s : active) {
            if (barIndex - s.activationIndex + 1 >= EXPIRY_BARS) setupEvent(t, "cancel", s, "expiry");
            else survivors.add(s);
        }
        active.clear();
        active.addAll(survivors);
    }

    /** {SMA20, SMA50, MA gap} of bid closes at the closed candle t, from the built-in indicators. */
    private double[] trendAndGap(long t) throws JFException {
        double fast = indicators.sma(instrument, period, OfferSide.BID, IIndicators.AppliedPrice.CLOSE, SMA_FAST, filter, 1, t, 0)[0];
        double slow = indicators.sma(instrument, period, OfferSide.BID, IIndicators.AppliedPrice.CLOSE, SMA_SLOW, filter, 1, t, 0)[0];
        double[] atrs = indicators.atr(instrument, period, OfferSide.BID, ATR_PERIOD, filter, ATR_WINDOW, t, 0);
        double atr = atrs.length > 0 ? atrs[atrs.length - 1] : Double.NaN;
        return new double[]{fast, slow, Math.abs(fast - slow) / atr};
    }

    // ------------------------------------------------------------------ setups
    /** Setups completed by the just-confirmed turning point (the last of tps), doubles first. */
    private List<Setup> match(TurningPoint last) {
        List<Setup> out = new ArrayList<>();
        int m = tps.size();
        double theta = last.extremeTheta;
        if (m >= 4) {
            TurningPoint p1 = tps.get(m - 4), p2 = tps.get(m - 3), p3 = tps.get(m - 2), p4 = tps.get(m - 1);
            boolean close = Math.abs(Math.log(p4.price) - Math.log(p2.price)) <= DOUBLE_TOLERANCE * theta;
            if (p4.type.equals("L") && p3.price < p1.price && close) out.add(new Setup("DB", 1, p3.price, p4.price));
            if (p4.type.equals("H") && p3.price > p1.price && close) out.add(new Setup("DT", -1, p3.price, p4.price));
        }
        if (m >= 5) {
            TurningPoint p1 = tps.get(m - 5), p3 = tps.get(m - 3), p4 = tps.get(m - 2), p5 = tps.get(m - 1);
            if (p5.type.equals("H") && p3.price > p1.price && p3.price > p5.price) out.add(new Setup("HS", -1, p4.price, p5.price));
            if (p5.type.equals("L") && p3.price < p1.price && p3.price < p5.price) out.add(new Setup("IHS", 1, p4.price, p5.price));
        }
        return out;
    }

    // ------------------------------------------------------------------ bar-model ledger
    private void closeModel(long exitT, double fill, String reason) {
        Position p = pos;
        pos = null;
        modelTrades++;
        Map<String, Object> e = ev("trade");
        e.put("ledger", "bar_model");
        e.put("mode", mode.name());
        e.put("label", p.label);
        e.put("setup", p.setup);
        e.put("dir", p.dir);
        e.put("signal_t", p.signalT);
        e.put("entry_t", p.entryT);
        e.put("entry_fill", p.entryFill);
        e.put("stop", p.stop);
        e.put("exit_t", exitT);
        e.put("exit_fill", fill);
        e.put("exit_reason", reason);
        e.put("gross", p.dir * Math.log(fill / p.entryFill));
        e.put("gap", p.gap);
        e.put("sma_fast", p.smaFast);
        e.put("sma_slow", p.smaSlow);
        emit(e);
    }

    // ------------------------------------------------------------------ real orders
    private void openReal(Position p, long signalT) throws JFException {
        ITick tick = history.getLastTick(instrument);
        if (tick == null) {
            console.getErr().println("NO_TICK t=" + signalT);
            return;
        }
        double price = p.dir == 1 ? tick.getAsk() : tick.getBid();
        int units = units(signalT, price);
        IEngine.OrderCommand cmd = p.dir == 1 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
        p.label = "mwbt_" + (++orderCount);
        IOrder o = engine.submitOrder(p.label, instrument, cmd, units / 1_000_000.0, 0, slippagePips, orderStop(p.stop), 0);
        RealTrade rt = new RealTrade();
        rt.label = p.label;
        rt.dir = p.dir;
        rt.units = units;
        orders.put(o, rt);
        p.order = o;
    }

    private void closeReal(String reason) throws JFException {
        if (pos == null || pos.order == null) return;
        IOrder o = pos.order;
        RealTrade rt = orders.get(o);
        if (rt != null) rt.exitReason = reason;
        if (o.getState() == IOrder.State.FILLED || o.getState() == IOrder.State.OPENED) {
            o.close();
        }
    }

    /** Units of base currency for USD notional, floored to 1,000 (spec market-data, "Position size"). */
    private int units(long signalT, double price) throws JFException {
        double usdPerBase = 1.0;
        String base = instrument.getPrimaryJFCurrency().getCurrencyCode();
        if (!base.equals("USD")) {
            List<IBar> c = history.getBars(conversion, period, OfferSide.BID, filter, 1, signalT, 0);
            usdPerBase = c.isEmpty() ? price : c.get(c.size() - 1).getClose();
        }
        return (int) (Math.floor(notionalUsd / usdPerBase / 1000.0) * 1000.0);
    }

    static Instrument conversionInstrument(Instrument inst) {
        switch (inst.getPrimaryJFCurrency().getCurrencyCode()) {
            case "EUR": return Instrument.EURUSD;
            case "GBP": return Instrument.GBPUSD;
            case "AUD": return Instrument.AUDUSD;
            case "NZD": return Instrument.NZDUSD;
            default: return null;
        }
    }

    /** The tester accepts stop-loss prices in 0.1-pip steps only. */
    private double orderStop(double stop) {
        int decimals = instrument.getPipScale() + 1;
        return new java.math.BigDecimal(stop).setScale(decimals, java.math.RoundingMode.HALF_UP).doubleValue();
    }

    @Override
    public void onMessage(IMessage message) {
        IOrder o = message.getOrder();
        RealTrade rt = o == null ? null : orders.get(o);
        if (rt == null) return;
        switch (message.getType()) {
            case ORDER_FILL_OK:
                rt.fill = o.getOpenPrice();
                rt.fillT = o.getFillTime();
                break;
            case ORDER_CLOSE_OK:
                logReal(o, rt, message.getReasons().contains(IMessage.Reason.ORDER_CLOSED_BY_SL) ? "stop" : rt.exitReason);
                break;
            case ORDER_SUBMIT_REJECTED:
            case ORDER_FILL_REJECTED:
                console.getErr().println("ORDER_REJECTED label=" + o.getLabel() + " " + message.getContent());
                orders.remove(o);
                break;
            default:
                break;
        }
    }

    private void logReal(IOrder o, RealTrade rt, String reason) {
        if (!loggedOrders.add(rt.label)) return;
        realTrades++;
        Map<String, Object> e = ev("trade");
        e.put("ledger", "real");
        e.put("label", rt.label);
        e.put("dir", rt.dir);
        e.put("entry_t", rt.fillT);
        e.put("entry_fill", rt.fill);
        e.put("exit_t", o.getCloseTime());
        e.put("exit_fill", o.getClosePrice());
        e.put("exit_reason", reason == null ? "closed" : reason);
        e.put("units", rt.units);
        if (rt.fill > 0 && o.getClosePrice() > 0) e.put("gross", rt.dir * Math.log(o.getClosePrice() / rt.fill));
        e.put("commission_usd", o.getCommissionInUSD());
        e.put("pnl_usd", o.getProfitLossInUSD());
        emit(e);
    }

    @Override public void onTick(Instrument instrument, ITick tick) { }

    @Override public void onAccount(IAccount account) { }

    @Override
    public void onStop() {
        if (context == null) return;
        try {
            if (pos != null && pos.order != null && closeOnStop) {
                RealTrade rt = orders.get(pos.order);
                if (rt != null) rt.exitReason = "end_of_data";
                IOrder o = pos.order;
                if (o.getState() == IOrder.State.FILLED || o.getState() == IOrder.State.OPENED) o.close();
                if (rt != null && (o.getState() == IOrder.State.CLOSED || o.getState() == IOrder.State.CANCELED)) logReal(o, rt, "end_of_data");
            }
            if (pos != null) {
                IBar lb = history.getBar(instrument, period, pos.dir == 1 ? OfferSide.BID : OfferSide.ASK, 1);
                closeModel(lb.getTime() + period.getInterval(), lb.getClose(), "end_of_data");
            }
        } catch (Exception ex) {
            console.getErr().println("STOP_CLOSE_FAILED " + ex);
        }
        console.getOut().println("RUN_SUMMARY strategy=MwBreakoutTrend mode=" + mode + " candles=" + candles
                + " no_tick_candles=" + noTickCandles + " orders=" + orderCount + " model_trades=" + modelTrades
                + " real_trades=" + realTrades + " last_t=" + lastT);
    }

    // ------------------------------------------------------------------ logging
    private Map<String, Object> ev(String kind) {
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("ev", kind);
        return e;
    }

    private void setupEvent(long t, String kind, Setup s, String cause) {
        Map<String, Object> e = ev("setup");
        e.put("kind", kind);
        e.put("setup", s.kind);
        e.put("id", s.id);
        e.put("t", t);
        e.put("neckline", s.neckline);
        e.put("stop", s.stop);
        if (cause != null) e.put("cause", cause);
        emit(e);
    }

    private void breakoutEvent(long t, Setup s, String outcome, double[] ind) {
        Map<String, Object> e = ev("breakout");
        e.put("t", t);
        e.put("id", s.id);
        e.put("setup", s.kind);
        e.put("dir", s.dir);
        e.put("outcome", outcome);
        e.put("sma_fast", ind[0]);
        e.put("sma_slow", ind[1]);
        e.put("gap", ind[2]);
        emit(e);
    }

    private void emit(Map<String, Object> e) {
        if (!logEvents) return;
        e.put("replay", replaying);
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

    /** Weekend: open time from Friday 17:00 to Sunday 17:00 New York. */
    static boolean weekend(long ms) {
        ZonedDateTime z = Instant.ofEpochMilli(ms).atZone(NY);
        int dow = z.getDayOfWeek().getValue();
        int h = z.getHour();
        return (dow == 5 && h >= 17) || dow == 6 || (dow == 7 && h < 17);
    }

    // ------------------------------------------------------------------ detector
    /** Confirmed turning points on bid candles, as engine/swings.py (spec swing-pattern-detection), in the time domain. */
    static final class Detector {
        String mode = "start";       // start, both, H (seeking a high), L (seeking a low)
        double hPx, lPx, runPx;
        long hT, lT, runT;
        double hTheta, lTheta, runTheta;
        boolean runEmpty;

        TurningPoint step(long t, double high, double low, double close, BarAccess access) throws JFException {
            double thetaT = access.theta(t);
            if (mode.equals("start")) {
                if (Double.isNaN(thetaT)) return null;
                mode = "both";
                hPx = high; hT = t; hTheta = thetaT;
                lPx = low; lT = t; lTheta = thetaT;
            } else if (mode.equals("both")) {
                if (high > hPx) { hPx = high; hT = t; hTheta = thetaT; }
                if (low < lPx) { lPx = low; lT = t; lTheta = thetaT; }
            }
            double lc = Math.log(close);
            if (mode.equals("both")) {
                boolean hitH = Math.log(hPx) - lc >= hTheta;
                boolean hitL = lc - Math.log(lPx) >= lTheta;
                if (hitH && (!hitL || hT <= lT)) return confirm("H", hPx, hT, hTheta, t, access);
                if (hitL) return confirm("L", lPx, lT, lTheta, t, access);
                return null;
            }
            if (mode.equals("H")) {
                if (runEmpty || high > runPx) { runPx = high; runT = t; runTheta = thetaT; runEmpty = false; }
                if (Math.log(runPx) - lc >= runTheta) return confirm("H", runPx, runT, runTheta, t, access);
            } else {
                if (runEmpty || low < runPx) { runPx = low; runT = t; runTheta = thetaT; runEmpty = false; }
                if (lc - Math.log(runPx) >= runTheta) return confirm("L", runPx, runT, runTheta, t, access);
            }
            return null;
        }

        private TurningPoint confirm(String type, double px, long extremeT, double theta, long t, BarAccess access) throws JFException {
            TurningPoint tp = new TurningPoint(type, px, extremeT, t, theta);
            mode = type.equals("H") ? "L" : "H";
            Extreme e = access.range(extremeT, t, mode.equals("H"));
            if (e == null) {
                runEmpty = true;
            } else {
                runEmpty = false;
                runPx = e.price;
                runT = e.t;
                runTheta = e.theta;
            }
            return tp;
        }
    }

    static final class Extreme {
        final double price;
        final long t;
        double theta;

        Extreme(double price, long t, double theta) {
            this.price = price;
            this.t = t;
            this.theta = theta;
        }
    }

    static final class TurningPoint {
        final String type;
        final double price;
        final long extremeT;
        final long confirmT;
        final double extremeTheta;

        TurningPoint(String type, double price, long extremeT, long confirmT, double extremeTheta) {
            this.type = type;
            this.price = price;
            this.extremeT = extremeT;
            this.confirmT = confirmT;
            this.extremeTheta = extremeTheta;
        }
    }

    static final class Setup {
        final String kind;
        final int dir;
        final double neckline;
        final double stop;
        int id;
        int activationIndex;

        Setup(String kind, int dir, double neckline, double stop) {
            this.kind = kind;
            this.dir = dir;
            this.neckline = neckline;
            this.stop = stop;
        }
    }

    static final class Position {
        String setup;
        String label;
        int dir;
        long signalT;
        long entryT;
        int entryIndex;
        double entryFill;
        double stop;
        double gap;
        double smaFast;
        double smaSlow;
        IOrder order;
    }

    static final class RealTrade {
        String label;
        int dir;
        int units;
        double fill = Double.NaN;
        long fillT;
        String exitReason;
    }
}
