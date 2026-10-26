import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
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
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IOrder;
import com.dukascopy.api.IStrategy;
import com.dukascopy.api.ITick;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFException;
import com.dukascopy.api.JFTimeZone;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;
import com.dukascopy.api.Unit;
import com.dukascopy.api.feed.IBarFeedListener;

/**
 * FX spread mean reversion with a Kalman hedge ratio (docs/statarb-kalman-spec.md rev. 3, run F), as one native
 * JForex strategy. It trades leg A against leg B, for example EURJPY/GBPJPY or AUDUSD/USDCAD.
 *
 * Native: the platform's candle feed of the configured period drives it (onBar of both legs), every price comes from
 * the feed or IHistory, and it keeps no candles of its own. The Kalman filter keeps only its state; the one-month
 * window of the z-score is read from IHistory when it is needed. No built-in indicator fits this model: JForex has no
 * Kalman filter, and its feed indicators read one instrument on one price side, while the spread statistics combine
 * the log mid prices of two instruments. So the arithmetic is coded here, on feed data.
 *
 * The pair frame. A bar t is used only if both legs have a candle opening at t that the WEEKENDS filter keeps (an
 * inner join on exact timestamps); a candle missing in either leg is skipped, never filled. y = ln of leg A's mid
 * close, x = ln of leg B's mid close, mid = (bid + ask) / 2. Windows count rows of this joined frame.
 *
 * The model, at the close of each joined bar t, from entry to exit:
 *   1. Hedge ratio. beta_t is the Kalman filter's prior slope, from bars up to t-1. The filter starts on the M joined
 *      bars before the first live bar: x is centred on their mean, (a, b) is their least-squares fit,
 *      q_a = 1 / M^2, q_b = q_a / max(var(x~), 1e-12), P = diag(q_a M, q_b M), observation noise 1. At every bar it
 *      predicts (P00 += q_a, P11 += q_b), outputs b, then updates with bar t.
 *   2. Spread statistics over the H joined bars before t (population): alpha = m_y - beta m_x,
 *      sigma = sqrt(max(v_y + beta^2 v_x - 2 beta c_xy, 0)), and z_t = (y_t - beta x_t - alpha) / sigma.
 *   3. Entry while FLAT: short the spread if zEntry <= z < 3.5, long if -3.5 < z <= -zEntry. alpha, beta and sigma
 *      are frozen. Leg A: side s. Leg B: side -s sign(beta), not traded if beta = 0. Both are market orders on the
 *      first tick at or after the close (the open of t+1).
 *   4. Exits at each close j from the entry fill bar e on, with the frozen z-score zf = (y_j - alpha - beta x_j) /
 *      sigma, first that holds: target s zf >= 0, stop s zf <= -3.5, time j - e >= T_max (joined bars). Both legs
 *      close at market on the first tick at or after the close. Anything open when the strategy stops closes there
 *      (END). The earliest new signal is at the close of the exit fill bar.
 *   5. Size, reporting account of spec Section 5: N = notionalUsd (no compounding), capped so (1 + |beta|) N <=
 *      maxLeverage x equity; u_A = 1000 floor(N / (1000 A V_A)), u_B = 1000 floor(|beta| N / (1000 B V_B)), with A, B
 *      the mid closes at t and V the USD value of a 1.0 move (1, 1 / USDCAD or 1 / USDJPY mid close at t). If u_B = 0,
 *      leg A trades alone and the case is counted.
 *
 * Windows: H = hDays x bars per day (96 / 24 / 6 on 15m / 1h / 4h), M = mMult x H, T_max = 4H.
 *
 * Bar time zone. JForex's own periods start on UTC boundaries (4h candles at 00:00, 04:00, ...). The research data
 * (data/raw) has 4h candles on the 17:00 New York close: 21:00 / 01:00 / ... UTC in summer and 22:00 / 02:00 / ... in
 * winter, which is midnight Eastern European time. barTimeZone = EET builds the period as a custom period in that time
 * zone and reads it through bar-feed subscriptions (bid and ask of both legs), so a 4h run sees the research data's
 * candles. With UTC (the default) the platform's own period and onBar are used. 15m and 1h candles are the same in
 * both time zones.
 *
 * Log lines go through context.getConsole(), one event per line, as KEY,field=value,... . The first line is
 * RUN_HEADER and the last RUN_SUMMARY. Times are UTC milliseconds. TRADE carries the statistic of the spec in bp of
 * leg A's notional on the fill prices (fills only: the platform's own commission and swaps are reported in USD).
 *
 * Subscriptions. onBar comes only for subscribed instruments. In the platform the strategy subscribes both legs and
 * the conversion pair at start; in the Historical Tester (GUI or headless) select them before the start: both legs,
 * plus USDJPY for JPY crosses (headless: instruments=A,B[,USDJPY]). If leg B delivers no candle while leg A
 * delivers 20, the strategy logs NO_LEG_B_BARS and does not trade.
 *
 * JForex traps handled here: amounts are in millions; the pair-frame bar is processed when the second leg's candle
 * arrives, so onBar order between legs does not matter; only the conversion pair the legs need is subscribed; fill
 * prices are captured at ORDER_FILL_OK; a leg already closed is never closed again.
 */
public class StatArbKalman implements IStrategy {

    // ------------------------------------------------------------------ parameters (spec Section 9 defaults)
    @Configurable("Leg A")
    public Instrument instrumentA = Instrument.EURJPY;
    @Configurable("Leg B")
    public Instrument instrumentB = Instrument.GBPJPY;
    @Configurable("Period (FIFTEEN_MINS, ONE_HOUR, FOUR_HOURS)")
    public Period period = Period.FOUR_HOURS;
    @Configurable("H, trading days (z-score window)")
    public int hDays = 21;
    @Configurable("Kalman memory M, multiple of H")
    public int mMult = 8;
    @Configurable("Time stop T_max, multiple of H")
    public int tMaxMult = 4;
    @Configurable("Entry |z| (inclusive)")
    public double zEntry = 2.0;
    @Configurable("Stop |z| (no entry at or beyond)")
    public double zStop = 3.5;
    @Configurable("Notional of leg A, USD (no compounding)")
    public double notionalUsd = 100_000;
    @Configurable("Leverage cap (gross notional / equity)")
    public double maxLeverage = 20.0;
    @Configurable("Maximum slippage, pips")
    public double slippagePips = 5;
    @Configurable("Log every joined bar")
    public boolean logBars = false;
    @Configurable("Bar time zone: UTC (platform periods) or EET (4h candles on the 17:00 New York close, as the research data)")
    public String barTimeZone = "UTC";

    static final Filter FILTER = Filter.WEEKENDS;
    static final double LOT = 1000;
    static final String[] LEG = {"A", "B"};

    // ------------------------------------------------------------------ state
    private IContext context;
    private IConsole console;
    private IHistory history;
    private IEngine engine;
    private IAccount account;

    private int h;
    private int m;
    private int tMax;
    private long interval;
    private Period feed;            // the period every candle and window uses: the configured one, or its EET version
    private boolean customFeed;
    private final Map<Instrument, IBar[]> halfBars = new java.util.HashMap<>();   // per leg: {bid, ask} of one candle
    private final Instrument[] conv = new Instrument[2];      // per leg: null (USD quote) or the USD/quote pair

    private Bar pendingA;
    private Bar pendingB;
    private long row = -1;          // index of the current joined bar, counted from the first live bar

    private boolean kalmanReady;
    private double xMean;
    private double ka;
    private double kb;
    private double p00;
    private double p01;
    private double p11;
    private double qa;
    private double qb;

    private Pos pos;
    private int posCount;
    private final Map<IOrder, Leg> legs = new LinkedHashMap<>();

    private long barsA;
    private long barsB;
    private long joined;
    private long droppedA;
    private long droppedB;
    private int signals;
    private int trades;
    private int legBZero;
    private int capped;
    private int fills;
    private int rejects;
    private int convStale;
    private boolean warnedNoB;
    private long firstBar = -1;
    private long lastBar = -1;
    private boolean summaryPrinted;

    // ------------------------------------------------------------------ start
    @Override
    public void onStart(IContext context) throws JFException {
        this.context = context;
        this.console = context.getConsole();
        this.history = context.getHistory();
        this.engine = context.getEngine();
        this.account = context.getAccount();
        interval = period.getInterval();
        feed = period;
        if ("EET".equalsIgnoreCase(barTimeZone)) {
            if (interval % 3_600_000L != 0) {
                throw new JFException("barTimeZone EET needs a period of whole hours, not " + period);
            }
            feed = Period.createCustomPeriod(Unit.Hour, (int) (interval / 3_600_000L), JFTimeZone.EET);
            customFeed = true;
        } else if (!"UTC".equalsIgnoreCase(barTimeZone)) {
            throw new JFException("barTimeZone must be UTC or EET, not " + barTimeZone);
        }
        long barsPerDay = 86_400_000L / interval;
        h = (int) (hDays * barsPerDay);
        m = mMult * h;
        tMax = tMaxMult * h;
        Instrument[] ins = {instrumentA, instrumentB};
        Set<Instrument> subs = new HashSet<>();
        for (int k = 0; k < 2; k++) {
            subs.add(ins[k]);
            String quote = ins[k].getSecondaryJFCurrency().getCurrencyCode();
            switch (quote) {
                case "USD": conv[k] = null; break;
                case "JPY": conv[k] = Instrument.USDJPY; break;
                case "CAD": conv[k] = Instrument.USDCAD; break;
                default: throw new JFException("no USD conversion for quote currency " + quote);
            }
            if (conv[k] != null) {
                subs.add(conv[k]);
            }
        }
        // Only the legs and the conversion pairs they need: every subscribed pair makes the tester load its ticks.
        context.setSubscribedInstruments(subs, true);
        if (customFeed) {
            IBarFeedListener listener = this::onFeedBar;
            for (Instrument leg : new Instrument[]{instrumentA, instrumentB}) {
                context.subscribeToBarsFeed(leg, feed, OfferSide.BID, listener);
                context.subscribeToBarsFeed(leg, feed, OfferSide.ASK, listener);
            }
        }
        ITick last = history.getLastTick(instrumentA);
        log("RUN_HEADER", "strategy", "StatArbKalman", "legA", instrumentA, "legB", instrumentB, "period", period,
                "barTimeZone", barTimeZone, "feed", feed, "filter", FILTER, "H", h, "M", m, "T_max", tMax, "zEntry", zEntry, "zStop", zStop,
                "notionalUsd", notionalUsd, "maxLeverage", maxLeverage, "convA", conv[0] == null ? "none" : conv[0],
                "convB", conv[1] == null ? "none" : conv[1], "startTime", last == null ? -1 : last.getTime(),
                "equity", account.getEquity(), "currency", account.getAccountCurrency());
    }

    // ------------------------------------------------------------------ the pair frame: join both legs' candles
    @Override
    public void onBar(Instrument instr, Period p, IBar askBar, IBar bidBar) throws JFException {
        if (customFeed || p != period || (instr != instrumentA && instr != instrumentB)) {
            return;
        }
        onLegBar(instr, askBar, bidBar);
    }

    /** The custom-period feed delivers bid and ask candles separately: pair them on the exact time. */
    private void onFeedBar(Instrument instr, Period p, OfferSide side, IBar bar) {
        IBar[] two = halfBars.computeIfAbsent(instr, k -> new IBar[2]);
        int k = side == OfferSide.BID ? 0 : 1;
        two[k] = bar;
        IBar other = two[1 - k];
        if (other == null || other.getTime() != bar.getTime()) {
            return;
        }
        two[0] = null;
        two[1] = null;
        try {
            onLegBar(instr, k == 1 ? bar : other, k == 0 ? bar : other);
        } catch (JFException e) {
            log("FEED_ERROR", "instrument", instr, "t", bar.getTime(), "error", String.valueOf(e.getMessage()).replace(',', ';'));
        }
    }

    /** One leg's closed candle (ask and bid). */
    private void onLegBar(Instrument instr, IBar askBar, IBar bidBar) throws JFException {
        long t = bidBar.getTime();
        // Only candles the WEEKENDS filter keeps, so the live bars and the history windows are the same series.
        List<IBar> one = history.getBars(instr, feed, OfferSide.BID, FILTER, 1, t, 0);
        if (one.isEmpty() || one.get(0).getTime() != t) {
            return;
        }
        Bar b = new Bar(t, bidBar.getOpen(), askBar.getOpen(), bidBar.getClose(), askBar.getClose());
        if (instr == instrumentA) {
            barsA++;
            if (pendingA != null) {
                droppedA++;                       // the previous A candle never found a B candle
            }
            pendingA = b;
        } else {
            barsB++;
            if (pendingB != null) {
                droppedB++;
            }
            pendingB = b;
        }
        if (!warnedNoB && barsB == 0 && barsA >= 20) {
            warnedNoB = true;
            console.getErr().println("StatArbKalman: no " + instrumentB + " candles; subscribe it before the start");
            log("NO_LEG_B_BARS", "legB", instrumentB, "barsA", barsA);
        }
        if (pendingA == null || pendingB == null) {
            return;
        }
        if (pendingA.t == pendingB.t) {
            Bar a = pendingA, bb = pendingB;
            pendingA = null;
            pendingB = null;
            onJoinedBar(a, bb);
        } else if (pendingA.t < pendingB.t) {
            droppedA++;
            pendingA = null;
        } else {
            droppedB++;
            pendingB = null;
        }
    }

    /** The close of joined bar t. */
    private void onJoinedBar(Bar a, Bar b) throws JFException {
        long t = a.t;
        joined++;
        row++;
        if (firstBar < 0) {
            firstBar = t;
        }
        lastBar = t;
        double y = Math.log(a.midClose());
        double x = Math.log(b.midClose());
        if (!kalmanReady) {
            startKalman(t);
        }
        double beta = kb;                 // prior slope, from bars up to t-1

        if (pos != null && pos.filled && !pos.closing && row >= pos.entryRow) {
            double zf = (y - pos.alpha - pos.beta * x) / pos.sigma;
            String reason = null;
            if (pos.dir * zf >= 0.0) {
                reason = "target";
            } else if (pos.dir * zf <= -zStop) {
                reason = "stop";
            } else if (row - pos.entryRow >= tMax) {
                reason = "time";
            }
            if (reason != null) {
                log("EXIT_SIGNAL", "t", t, "pos", pos.id, "reason", reason, "zf", zf, "held", row - pos.entryRow,
                        "y", y, "x", x);
                pos.closing = true;
                pos.exitReason = reason;
                pos.exitSigT = t;
                pos.exitDueAt = t + interval;
            }
        } else if (pos == null) {
            signal(t, a, b, y, x, beta);
        }
        if (logBars) {
            log("BAR", "t", t, "row", row, "y", y, "x", x, "beta", beta, "state", state());
        }
        updateKalman(y, x);
    }

    // ------------------------------------------------------------------ Kalman filter (spec Section 3.2)
    private void startKalman(long t) throws JFException {
        Window w = window(t, m);
        double sx = 0, sy = 0;
        for (int i = 0; i < m; i++) {
            sx += w.x[i];
            sy += w.y[i];
        }
        xMean = sx / m;
        double sxx = 0, sxy = 0;
        for (int i = 0; i < m; i++) {
            double xc = w.x[i] - xMean;
            sxx += xc * xc;
            sxy += xc * w.y[i];
        }
        // Least squares of y on (1, x~): x~ sums to 0 over the burn-in, so the intercept is the mean of y.
        ka = sy / m;
        kb = sxx > 0 ? sxy / sxx : 0.0;
        qa = 1.0 / ((double) m * m);
        qb = qa / Math.max(sxx / m, 1e-12);
        p00 = qa * m;
        p01 = 0.0;
        p11 = qb * m;
        kalmanReady = true;
        log("KALMAN_START", "t", t, "burnin_first", w.t[0], "burnin_last", w.t[m - 1], "rows", m, "a", ka, "b", kb,
                "x_mean", xMean, "q_a", qa, "q_b", qb);
    }

    private void updateKalman(double y, double x) {
        p00 += qa;
        p11 += qb;
        double xt = x - xMean;
        double e = y - ka - kb * xt;
        double s = p00 + 2.0 * p01 * xt + p11 * xt * xt + 1.0;
        double k0 = (p00 + p01 * xt) / s;
        double k1 = (p01 + p11 * xt) / s;
        ka += k0 * e;
        kb += k1 * e;
        double h0 = p00 + xt * p01;
        double h1 = p01 + xt * p11;
        double n00 = p00 - k0 * h0, n01 = p01 - k0 * h1, n11 = p11 - k1 * h1;
        p00 = n00;
        p01 = n01;
        p11 = n11;
    }

    // ------------------------------------------------------------------ entry
    private void signal(long t, Bar a, Bar b, double y, double x, double beta) throws JFException {
        Window w = window(t, h);
        double my = 0, mx = 0;
        for (int i = 0; i < h; i++) {
            my += w.y[i];
            mx += w.x[i];
        }
        my /= h;
        mx /= h;
        double vy = 0, vx = 0, cxy = 0;
        for (int i = 0; i < h; i++) {
            double dy = w.y[i] - my, dx = w.x[i] - mx;
            vy += dy * dy;
            vx += dx * dx;
            cxy += dy * dx;
        }
        vy /= h;
        vx /= h;
        cxy /= h;
        double alpha = my - beta * mx;
        double sigma = Math.sqrt(Math.max(vy + beta * beta * vx - 2 * beta * cxy, 0.0));
        double z = (y - beta * x - alpha) / sigma;
        if (!(Math.abs(z) < Double.POSITIVE_INFINITY)) {
            return;                                   // sigma = 0 or a NaN input: no entry
        }
        int s = 0;
        if (z >= zEntry && z < zStop) {
            s = -1;
        } else if (z <= -zEntry && z > -zStop) {
            s = 1;
        }
        if (s == 0) {
            return;
        }
        signals++;
        double eq = account.getEquity();
        double n = Math.min(notionalUsd, maxLeverage * eq / (1 + Math.abs(beta)));
        boolean cap = n < notionalUsd;
        double vA = vAt(0, t, a), vB = vAt(1, t, b);
        double uA = LOT * Math.floor(n / (LOT * a.midClose() * vA));
        double uB = beta == 0.0 ? 0.0 : LOT * Math.floor(Math.abs(beta) * n / (LOT * b.midClose() * vB));
        log("SIGNAL", "t", t, "row", row, "dir", s, "z", z, "alpha", alpha, "beta", beta, "sigma", sigma, "y", y,
                "x", x, "window_first", w.t[0], "window_last", w.t[h - 1], "mid_a", a.midClose(), "mid_b", b.midClose(),
                "v_a", vA, "v_b", vB, "n_usd", n, "capped", cap, "u_a", uA, "u_b", uB, "equity", eq);
        if (cap) {
            capped++;
        }
        if (uB == 0) {
            legBZero++;
        }
        if (uA <= 0) {
            log("SKIP", "t", t, "kind", "SIZE_ZERO", "u_a", uA);
            return;
        }
        pos = new Pos(++posCount, s, t, row + 1, alpha, beta, sigma, z, uA, uB);
        pos.entryDueAt = t + interval;
    }

    /** V at the close of candle t for leg k: 1, or 1 / mid close of its USD conversion pair's candle t. */
    private double vAt(int k, long t, Bar own) throws JFException {
        Instrument c = conv[k];
        if (c == null) {
            return 1.0;
        }
        Instrument legInstr = k == 0 ? instrumentA : instrumentB;
        if (c == legInstr) {
            return 1.0 / own.midClose();
        }
        // The last candle of the conversion pair at or before t: if it has none at t, the last earlier one (counted).
        List<IBar> bb = history.getBars(c, feed, OfferSide.BID, FILTER, 1, t, 0);
        List<IBar> ba = history.getBars(c, feed, OfferSide.ASK, FILTER, 1, t, 0);
        if (bb.isEmpty() || ba.isEmpty()) {
            log("V_MISSING", "t", t, "pair", c);
            return Double.NaN;
        }
        if (bb.get(0).getTime() != t) {
            convStale++;
            log("V_STALE", "t", t, "pair", c, "barTime", bb.get(0).getTime());
        }
        return 2.0 / (bb.get(0).getClose() + ba.get(0).getClose());
    }

    // ------------------------------------------------------------------ windows from IHistory
    /** The n joined bars strictly before t: their open times and log mid closes of both legs. */
    private Window window(long t, int n) throws JFException {
        int margin = Math.max(50, n / 20);
        for (int attempt = 0; attempt < 6; attempt++) {
            int count = n + margin + 1;
            Map<Long, double[]> a = mids(instrumentA, t, count);
            Map<Long, double[]> b = mids(instrumentB, t, count);
            List<Long> times = new ArrayList<>();
            for (Long k : a.keySet()) {
                if (k < t && b.containsKey(k)) {
                    times.add(k);
                }
            }
            if (times.size() >= n) {
                Window w = new Window(n);
                int off = times.size() - n;
                for (int i = 0; i < n; i++) {
                    long k = times.get(off + i);
                    w.t[i] = k;
                    w.y[i] = Math.log(a.get(k)[0]);
                    w.x[i] = Math.log(b.get(k)[0]);
                }
                return w;
            }
            margin *= 2;
        }
        throw new JFException("not enough joined history before " + t + " for a window of " + n);
    }

    /** Mid closes of one instrument's last count candles at or before t, by open time (ascending). */
    private Map<Long, double[]> mids(Instrument instr, long t, int count) throws JFException {
        List<IBar> bid = history.getBars(instr, feed, OfferSide.BID, FILTER, count, t, 0);
        List<IBar> ask = history.getBars(instr, feed, OfferSide.ASK, FILTER, count, t, 0);
        Map<Long, double[]> out = new LinkedHashMap<>();
        Map<Long, Double> askClose = new java.util.HashMap<>();
        for (IBar x : ask) {
            askClose.put(x.getTime(), x.getClose());
        }
        for (IBar x : bid) {
            Double ac = askClose.get(x.getTime());
            if (ac != null) {
                out.put(x.getTime(), new double[]{(x.getClose() + ac) / 2});
            }
        }
        return out;
    }

    private String state() {
        if (pos == null) {
            return "FLAT";
        }
        if (pos.entryDueAt > 0) {
            return pos.dir == 1 ? "PENDING_LONG" : "PENDING_SHORT";
        }
        if (pos.closing) {
            return "PENDING_EXIT";
        }
        return pos.dir == 1 ? "LONG" : "SHORT";
    }

    // ------------------------------------------------------------------ orders on the first tick after the close
    @Override
    public void onTick(Instrument instr, ITick tick) throws JFException {
        if (pos == null || (instr != instrumentA && instr != instrumentB)) {
            return;
        }
        long now = tick.getTime();
        if (pos.entryDueAt > 0 && now >= pos.entryDueAt) {
            pos.entryDueAt = 0;
            submit(now);
        }
        if (pos != null && pos.exitDueAt > 0 && now >= pos.exitDueAt) {
            pos.exitDueAt = 0;
            closeAll(pos.exitReason);
        }
    }

    private void submit(long now) throws JFException {
        Instrument[] ins = {instrumentA, instrumentB};
        int[] side = {pos.dir, pos.beta == 0.0 ? 0 : (pos.dir * pos.beta < 0 ? 1 : -1)};
        double[] units = {pos.uA, pos.uB};
        for (int k = 0; k < 2; k++) {
            if (units[k] <= 0 || side[k] == 0) {
                continue;
            }
            IEngine.OrderCommand cmd = side[k] == 1 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
            String label = "SAK_" + pos.id + "_" + LEG[k];
            IOrder o = engine.submitOrder(label, ins[k], cmd, units[k] / 1_000_000.0, 0, slippagePips);
            Leg l = new Leg(pos, k, side[k], o);
            pos.leg[k] = l;
            legs.put(o, l);
            ITick tk = history.getLastTick(ins[k]);
            log("ORDER", "t", now, "pos", pos.id, "leg", LEG[k], "instrument", ins[k], "side", side[k],
                    "units", units[k], "bid", tk.getBid(), "ask", tk.getAsk());
        }
        pos.submitted = true;
    }

    private void closeAll(String reason) {
        pos.closing = true;
        pos.exitReason = reason;
        for (Leg l : pos.leg) {
            if (l != null && l.filled && !l.closed) {
                safeClose(l.order, reason);
            }
        }
    }

    /** Close an order only while it is FILLED, so no exception can stop the strategy. */
    private void safeClose(IOrder o, String why) {
        if (o.getState() != IOrder.State.FILLED) {
            log("CLOSE_SKIPPED", "label", o.getLabel(), "state", o.getState(), "why", why);
            return;
        }
        try {
            o.close();
        } catch (JFException ex) {
            log("CLOSE_FAILED", "label", o.getLabel(), "why", why, "error", String.valueOf(ex.getMessage()).replace(',', ';'));
        }
    }

    @Override
    public void onMessage(IMessage message) throws JFException {
        IOrder o = message.getOrder();
        Leg l = o == null ? null : legs.get(o);
        if (l == null) {
            return;
        }
        Pos p = l.pos;
        switch (message.getType()) {
            case ORDER_FILL_OK: {
                l.fill = o.getOpenPrice();
                l.fillTime = o.getFillTime();
                l.filled = true;
                fills++;
                log("FILL", "t", l.fillTime, "pos", p.id, "leg", LEG[l.idx], "side", l.side, "price", l.fill,
                        "units", o.getAmount() * 1_000_000.0, "sig", p.sigT);
                if (p.allFilled()) {
                    p.filled = true;
                }
                if (p.closing) {
                    safeClose(o, "ON_FILL");
                }
                break;
            }
            case ORDER_CLOSE_OK: {
                if (l.closed) {
                    break;           // an end-of-data close completed after it was booked in onStop
                }
                l.close = o.getClosePrice();
                l.closeTime = o.getCloseTime();
                l.closed = true;
                log("LEG_CLOSED", "t", l.closeTime, "pos", p.id, "leg", LEG[l.idx], "reason", p.exitReason, "price",
                        l.close, "commission_usd", o.getCommissionInUSD(), "pnl_usd", o.getProfitLossInUSD());
                finishIfDone(p);
                break;
            }
            case ORDER_SUBMIT_REJECTED:
            case ORDER_FILL_REJECTED: {
                rejects++;
                log("ORDER_REJECTED", "pos", p.id, "leg", LEG[l.idx], "label", o.getLabel(), "content",
                        String.valueOf(message.getContent()).replace(',', ';'));
                l.rejected = true;
                l.closed = true;
                // A position with a rejected leg is closed: the spread trade needs both legs.
                if (!p.closing) {
                    p.exitReason = "REJECTED";
                    closeAll("REJECTED");
                }
                if (p.allFilled()) {
                    p.filled = true;
                }
                finishIfDone(p);
                break;
            }
            default:
                break;
        }
    }

    /** When every leg is closed: book the trade, with the statistic in bp of leg A's notional on fill prices. */
    private void finishIfDone(Pos p) {
        if (p.done) {
            return;
        }
        long exitT = 0;
        double usd = 0, comm = 0;
        for (Leg l : p.leg) {
            if (l == null) {
                continue;
            }
            if (!l.closed) {
                return;
            }
            if (l.filled) {
                exitT = Math.max(exitT, l.closeTime);
                usd += l.order.getProfitLossInUSD();
                comm += l.order.getCommissionInUSD();
            }
        }
        p.done = true;
        trades++;
        Leg a = p.leg[0], b = p.leg[1];
        double fillsA = a != null && a.filled ? Math.log(a.close / a.fill) : Double.NaN;
        double fillsB = b != null && b.filled ? Math.log(b.close / b.fill) : 0.0;
        double bp = 1e4 * p.dir * (fillsA - p.beta * fillsB);
        log("TRADE", "pos", p.id, "dir", p.dir, "sig", p.sigT, "entry_fill", a == null ? -1 : a.fillTime,
                "exit_sig", p.exitSigT, "exit_fill", exitT, "reason", p.exitReason, "z", p.z, "alpha", p.alpha,
                "beta", p.beta, "sigma", p.sigma, "u_a", p.uA, "u_b", p.uB, "fill_a", a == null ? Double.NaN : a.fill,
                "close_a", a == null ? Double.NaN : a.close, "fill_b", b == null ? Double.NaN : b.fill,
                "close_b", b == null ? Double.NaN : b.close, "fills_bp", bp, "pnl_usd", usd, "commission_usd", comm);
        if (pos == p) {
            pos = null;
        }
    }

    @Override public void onAccount(IAccount account) { }

    @Override
    public void onStop() throws JFException {
        if (context == null) {
            return;
        }
        // END: anything still open closes here. The tester completes the closes after onStop returns, so the exit is
        // booked now from each leg's last tick (bid for a buy, ask for a sell), before RUN_SUMMARY.
        if (pos != null && !pos.done) {
            Pos p = pos;
            p.exitReason = p.exitReason == null ? "end" : p.exitReason;
            for (Leg l : p.leg) {
                if (l == null || l.closed) {
                    continue;
                }
                if (l.filled) {
                    Instrument ins = l.idx == 0 ? instrumentA : instrumentB;
                    ITick last = history.getLastTick(ins);
                    safeClose(l.order, "END_OF_DATA");
                    l.close = l.side == 1 ? last.getBid() : last.getAsk();
                    l.closeTime = last.getTime();
                    log("LEG_CLOSED", "t", l.closeTime, "pos", p.id, "leg", LEG[l.idx], "reason", "end", "price", l.close,
                            "commission_usd", Double.NaN, "pnl_usd", Double.NaN);
                }
                l.closed = true;
            }
            if (p.leg[0] == null && p.leg[1] == null) {
                log("PENDING_DROPPED", "pos", p.id, "sig", p.sigT);
            } else {
                finishIfDone(p);
            }
        }
        log("RUN_SUMMARY", "strategy", "StatArbKalman", "legA", instrumentA, "legB", instrumentB, "period", period,
                "barsA", barsA, "barsB", barsB, "joined", joined, "droppedA", droppedA, "droppedB", droppedB,
                "firstBar", firstBar, "lastBar", lastBar, "signals", signals, "trades", trades, "fills", fills,
                "legBZero", legBZero, "capped", capped, "convStale", convStale, "rejects", rejects,
                "equity", account.getEquity());
        summaryPrinted = true;
    }

    // ------------------------------------------------------------------ log
    private void log(String key, Object... kv) {
        if (summaryPrinted) {
            return;
        }
        StringBuilder sb = new StringBuilder(key);
        for (int i = 0; i + 1 < kv.length; i += 2) {
            sb.append(',').append(kv[i]).append('=').append(kv[i + 1]);
        }
        console.getOut().println(sb);
    }

    // ------------------------------------------------------------------ records
    private static final class Bar {
        final long t;
        final double ob;
        final double oa;
        final double cb;
        final double ca;

        Bar(long t, double ob, double oa, double cb, double ca) {
            this.t = t;
            this.ob = ob;
            this.oa = oa;
            this.cb = cb;
            this.ca = ca;
        }

        double midClose() {
            return (cb + ca) / 2;
        }
    }

    private static final class Window {
        final long[] t;
        final double[] y;
        final double[] x;

        Window(int n) {
            t = new long[n];
            y = new double[n];
            x = new double[n];
        }
    }

    private static final class Pos {
        final int id;
        final int dir;
        final long sigT;
        final long entryRow;
        final double alpha;
        final double beta;
        final double sigma;
        final double z;
        final double uA;
        final double uB;
        final Leg[] leg = new Leg[2];
        long entryDueAt;
        long exitDueAt;
        long exitSigT = -1;
        boolean submitted;
        boolean filled;
        boolean closing;
        boolean done;
        String exitReason;

        Pos(int id, int dir, long sigT, long entryRow, double alpha, double beta, double sigma, double z, double uA,
            double uB) {
            this.id = id;
            this.dir = dir;
            this.sigT = sigT;
            this.entryRow = entryRow;
            this.alpha = alpha;
            this.beta = beta;
            this.sigma = sigma;
            this.z = z;
            this.uA = uA;
            this.uB = uB;
        }

        boolean allFilled() {
            if (!submitted) {
                return false;
            }
            for (Leg l : leg) {
                if (l != null && !l.filled && !l.rejected) {
                    return false;
                }
            }
            return true;
        }
    }

    private static final class Leg {
        final Pos pos;
        final int idx;
        final int side;
        final IOrder order;
        boolean filled;
        boolean closed;
        boolean rejected;
        double fill = Double.NaN;
        long fillTime;
        double close = Double.NaN;
        long closeTime;

        Leg(Pos pos, int idx, int side, IOrder order) {
            this.pos = pos;
            this.idx = idx;
            this.side = side;
            this.order = order;
        }
    }
}
