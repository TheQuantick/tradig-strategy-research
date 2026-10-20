import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.time.ZoneOffset;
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
 * Filtered Donchian breakout with Turtle management (docs/donchian-breakout-spec.md rev. 5), as one native JForex
 * strategy. The live 4h candle feed drives it (onBar), adds are checked on every tick (onTick), stops are server-side
 * stop-loss orders, and every indicator comes from feed-based IIndicators calls anchored at the bar time. It keeps no
 * candles of its own.
 *
 * The model, at the close of each 4h bid candle t, from entry to exit:
 *   1. Channels over the n candles before t: HH20/LL20 (entry), HH10/LL10 (exit), HH55/LL55 (failsafe) and
 *      MID55 = (HH55 + LL55) / 2. A feed call anchored at t returns [.., t-1, t]; the value at t-1 is the max or min of
 *      candles t-n .. t-1, so the signal candle is never inside its own channel. ADX(14) is also read at t-1.
 *   2. A long breakout: ADX[t-1] > 20, C > MID55 and C > HH20. A long failsafe: ADX[t-1] > 20 and C > HH55. Shorts
 *      mirror. All comparisons are strict. With filtersOn = false (run U), the ADX and MID55 conditions are always true.
 *   3. Turtle skip-after-winner: with no shadow open, a breakout is entered if the last finished breakout was not a
 *      winner, or if the same candle is a failsafe in the same direction; otherwise a shadow (a paper trade with one
 *      Unit and a fixed 2N stop) opens. With a shadow open, only a failsafe (either direction) is entered, and the
 *      shadow is dropped without a result.
 *   4. Unit size U = 1000 floor(riskPerN * Es / (1000 * N * V)), where N is the Turtle N (20-day Wilder ATR) over the
 *      150 daily bid bars that closed at or before the open of t, V converts the quote currency to USD (mid close of the
 *      conversion pair), and Es is the equity after drawdown scaling. N is frozen for the position.
 *   5. Adds: one more Unit each time the ask (long) or bid (short) reaches the last fill +/- N/2, up to 4 Units. Every
 *      Unit's stop moves to the new fill -/+ 2N. A cap rejection disarms the level until price retraces and returns.
 *   6. Exits: the shared stop (server side), or a close beyond the opposite 10-candle channel, closed at the next tick.
 *      No direct reversal: the exit close evaluates no entry. A position open when the strategy stops is closed there.
 *   7. lastWinner: the gross P&L (quote currency, all Units, before commission and swaps) of the last real position,
 *      or the result of the last shadow (a stop is a loss; a channel exit at the next open wins on a gross profit).
 *
 * Log lines go through context.getConsole(), one event per line, as KEY,field=value,..., for engine/validate.py. The
 * first line is RUN_HEADER and the last is RUN_SUMMARY. Times are UTC milliseconds.
 *
 * JForex traps handled here: amounts are in millions; stop-loss prices are rounded to the instrument's 0.1-pip step;
 * ADX is asked for 1,000 values so its Wilder seed has decayed; the conversion pair is subscribed at start; fill prices
 * are captured at ORDER_FILL_OK, because the tester later shifts the open price to book swaps.
 */
public class DonchianTurtle implements IStrategy {

    // ------------------------------------------------------------------ parameters (spec Section 9 defaults)
    @Configurable("Instrument")
    public Instrument instrument = Instrument.EURUSD;
    @Configurable("Filters on (run F); off = ADX and MID55 always true (run U)")
    public boolean filtersOn = true;
    @Configurable("Risk per N per Unit (rho)")
    public double riskPerN = 0.01;
    @Configurable("Entry channel, 4h candles")
    public int entryPeriod = 20;
    @Configurable("Exit channel, 4h candles")
    public int exitPeriod = 10;
    @Configurable("Midpoint and failsafe channel, 4h candles")
    public int longPeriod = 55;
    @Configurable("ADX period")
    public int adxPeriod = 14;
    @Configurable("ADX threshold (strict)")
    public double adxThreshold = 20.0;
    @Configurable("N period, daily bars")
    public int nPeriod = 20;
    @Configurable("N window, daily bars")
    public int nWindowDays = 150;
    @Configurable("Stop distance, N")
    public double stopN = 2.0;
    @Configurable("Add step, N")
    public double addStepN = 0.5;
    @Configurable("Maximum Units")
    public int maxUnits = 4;
    @Configurable("Drawdown step")
    public double ddStep = 0.10;
    @Configurable("Drawdown cut per step")
    public double ddCut = 0.20;
    @Configurable("Leverage cap (x equity)")
    public double maxLeverage = 20.0;
    @Configurable("Lot step and minimum, units")
    public double lotStepUnits = 1000;
    @Configurable("Maximum slippage, pips")
    public double slippagePips = 5;
    @Configurable("Log every 4h candle and daily window")
    public boolean logBars = true;
    @Configurable("Validation only: log the feed's 4h candles before the first candle (ADX warm-up)")
    public boolean logWarmup = false;

    static final Period PERIOD = Period.FOUR_HOURS;
    static final Filter FILTER = Filter.WEEKENDS;
    static final int ADX_WINDOW = 1000;

    // ------------------------------------------------------------------ state
    private IContext context;
    private IConsole console;
    private IHistory history;
    private IEngine engine;
    private IIndicators indicators;
    private IAccount account;

    private Instrument convPair;          // null: the quote is USD
    private boolean convInverse;
    private boolean lastWinner;
    private Pos pos;
    private Shadow shadow;
    private double anchor = Double.NaN;
    private int lastYear = Integer.MIN_VALUE;
    private double eqLast;
    private double vLast = Double.NaN;
    private int posCount;
    private int orderCount;
    private final Map<IOrder, Unit> units = new LinkedHashMap<>();

    private int barsUsed;
    private int barsFiltered;
    private int signals;
    private int entries;
    private int shadowsOpened;
    private int skips;
    private int fills;
    private int closedPositions;
    private int rejects;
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
        this.indicators = context.getIndicators();
        this.account = context.getAccount();
        String quote = instrument.getSecondaryJFCurrency().getCurrencyCode();
        switch (quote) {
            case "USD": convPair = null; break;
            case "JPY": convPair = Instrument.USDJPY; convInverse = true; break;
            case "CAD": convPair = Instrument.USDCAD; convInverse = true; break;
            case "CHF": convPair = Instrument.USDCHF; convInverse = true; break;
            case "GBP": convPair = Instrument.GBPUSD; convInverse = false; break;
            default: throw new JFException("no USD conversion for quote currency " + quote);
        }
        // The instrument and the one conversion pair it needs: every subscribed pair makes the tester load its
        // ticks, and the data server throttles old-tick downloads.
        Set<Instrument> subs = new HashSet<>();
        subs.add(instrument);
        if (convPair != null) {
            subs.add(convPair);
        }
        context.setSubscribedInstruments(subs, true);
        eqLast = account.getEquity();
        log("RUN_HEADER", "strategy", "DonchianTurtle", "instrument", instrument, "period", PERIOD, "filter", FILTER,
                "filtersOn", filtersOn, "riskPerN", riskPerN, "entryPeriod", entryPeriod, "exitPeriod", exitPeriod,
                "longPeriod", longPeriod, "adxPeriod", adxPeriod, "adxThreshold", adxThreshold, "nPeriod", nPeriod,
                "nWindowDays", nWindowDays, "stopN", stopN, "addStepN", addStepN, "maxUnits", maxUnits,
                "ddStep", ddStep, "ddCut", ddCut, "maxLeverage", maxLeverage, "lotStepUnits", lotStepUnits,
                "conversion", convPair == null ? "none" : convPair + (convInverse ? "(inverse)" : ""),
                "startTime", history.getLastTick(instrument) == null ? -1 : history.getLastTick(instrument).getTime(),
                "equity", eqLast, "currency", account.getAccountCurrency());
    }

    // ------------------------------------------------------------------ the 4h close
    @Override
    public void onBar(Instrument instr, Period period, IBar askBar, IBar bidBar) throws JFException {
        if (instr != instrument || period != PERIOD) {
            return;
        }
        long t = bidBar.getTime();
        // Only candles the WEEKENDS filter keeps: the indicators see the same series.
        List<IBar> kept = history.getBars(instrument, PERIOD, OfferSide.BID, FILTER, 1, t, 0);
        if (kept.isEmpty() || kept.get(0).getTime() != t) {
            barsFiltered++;
            return;
        }
        barsUsed++;
        if (firstBar < 0) {
            firstBar = t;
            if (logWarmup) {
                for (IBar w : history.getBars(instrument, PERIOD, OfferSide.BID, FILTER, ADX_WINDOW + 100, t, 0)) {
                    log("WARMUP_BAR", "t", w.getTime(), "o", w.getOpen(), "h", w.getHigh(), "l", w.getLow(),
                            "c", w.getClose(), "vol", w.getVolume());
                }
            }
        }
        lastBar = t;
        if (bidBar.getVolume() == 0 || askBar.getVolume() == 0) {
            log("NO_TICKS_BAR", "t", t);
        }

        double c = bidBar.getClose();
        double hh20 = chanHigh(entryPeriod, t), ll20 = chanLow(entryPeriod, t);
        double hh10 = chanHigh(exitPeriod, t), ll10 = chanLow(exitPeriod, t);
        double hh55 = chanHigh(longPeriod, t), ll55 = chanLow(longPeriod, t);
        double mid55 = (hh55 + ll55) / 2;
        double[] adxs = indicators.adx(instrument, PERIOD, OfferSide.BID, adxPeriod, FILTER, ADX_WINDOW, t, 0);
        double adx1 = adxs.length >= 2 ? adxs[adxs.length - 2] : Double.NaN;      // ADX at t-1

        // Equity at this close, the yearly drawdown anchor, and V at this close.
        double eq = account.getEquity();
        int year = Instant.ofEpochMilli(t).atZone(ZoneOffset.UTC).getYear();
        if (Double.isNaN(anchor)) {
            anchor = eq;
            lastYear = year;
        } else if (year != lastYear) {
            anchor = eq;
            lastYear = year;
        }
        eqLast = eq;
        vLast = vAt(t);
        double dd = Math.max(0.0, (anchor - eq) / anchor);
        int k = (int) Math.floor(dd / ddStep);
        double es = Math.min(eq, anchor * Math.pow(1.0 - ddCut, k));

        // N from the daily bars closed at or before the open of t.
        long prevDay = history.getPreviousBarStart(Period.DAILY, t);
        List<IBar> daily = history.getBars(instrument, Period.DAILY, OfferSide.BID, FILTER, nWindowDays, prevDay, 0);
        double n = daily.size() >= nWindowDays ? wilderN(daily, nPeriod) : Double.NaN;

        if (logBars) {
            log("BAR", "t", t, "o", bidBar.getOpen(), "h", bidBar.getHigh(), "l", bidBar.getLow(), "c", c,
                    "oa", askBar.getOpen(), "ha", askBar.getHigh(), "la", askBar.getLow(), "ca", askBar.getClose(),
                    "vol", bidBar.getVolume(), "hh10", hh10, "ll10", ll10, "hh20", hh20, "ll20", ll20, "hh55", hh55,
                    "ll55", ll55, "mid55", mid55, "adx1", adx1, "equity", eq, "anchor", anchor, "k", k, "v", vLast,
                    "state", state(), "units", pos == null ? 0 : pos.filled);
            log("DAILY", "t", t, "count", daily.size(), "first", daily.isEmpty() ? -1 : daily.get(0).getTime(),
                    "last", daily.isEmpty() ? -1 : daily.get(daily.size() - 1).getTime(), "n", n);
        }

        // The shadow on this 4h candle: its fixed stop, then its channel exit at the close.
        if (shadow != null && shadow.filled && !shadow.exitPending) {
            boolean hit = shadow.dir == 1 ? bidBar.getLow() <= shadow.stop : askBar.getHigh() >= shadow.stop;
            if (hit) {
                log("SHADOW", "event", "STOP", "t", t, "sig", shadow.sigT, "dir", shadow.dir, "price", shadow.stop);
                setLastWinner(false, t, "SHADOW_STOP");
                shadow = null;
            } else if (shadow.dir == 1 ? c < ll10 : c > hh10) {
                shadow.exitPending = true;
                shadow.dueAt = t + PERIOD.getInterval();
                log("SHADOW", "event", "EXIT_SIGNAL", "t", t, "sig", shadow.sigT, "dir", shadow.dir);
            }
        }

        if (pos != null) {
            // E2 decision; breakouts and failsafes are ignored while a position is open.
            if (!pos.closing && pos.filled > 0 && (pos.dir == 1 ? c < ll10 : c > hh10)) {
                log("EXIT_SIGNAL", "t", t, "pos", pos.id, "dir", pos.dir, "c", c, "ll10", ll10, "hh10", hh10);
                // Sent on the first tick at or after this candle's close: the open of t+1 (Sunday's first tick
                // after a Friday close, not Friday's last price).
                pos.closing = true;
                pos.exitReason = "CHANNEL";
                pos.exitDueAt = t + PERIOD.getInterval();
            }
            return;
        }

        boolean gate = !filtersOn || adx1 > adxThreshold;
        int bo = 0;
        if (gate && c > hh20 && (!filtersOn || c > mid55)) {
            bo = 1;
        } else if (gate && c < ll20 && (!filtersOn || c < mid55)) {
            bo = -1;
        }
        int fs = gate && c > hh55 ? 1 : (gate && c < ll55 ? -1 : 0);
        if (bo == 0 && fs == 0) {
            return;
        }
        signals++;
        String decision;
        int dir = 0;
        String kind = null;
        if (shadow != null) {
            if (fs != 0) {
                dir = fs;
                kind = "FAILSAFE_SHADOW";
                decision = "ENTER";
            } else {
                decision = "IGNORED_SHADOW_OPEN";
            }
        } else if (bo != 0) {
            if (!lastWinner) {
                dir = bo;
                kind = "BREAKOUT";
                decision = "ENTER";
            } else if (fs == bo) {
                dir = bo;
                kind = "FAILSAFE_SAME_BAR";
                decision = "ENTER";
            } else {
                dir = bo;
                decision = "SHADOW";
            }
        } else {
            decision = "NONE";
        }
        log("SIGNAL", "t", t, "bo", bo, "fs", fs, "decision", decision, "dir", dir, "lastWinner", lastWinner,
                "state", state(), "c", c, "hh20", hh20, "ll20", ll20, "hh55", hh55, "ll55", ll55, "mid55", mid55,
                "adx1", adx1, "n", n);
        if (dir == 0) {
            return;
        }
        if (Double.isNaN(n)) {
            skip(t, "WARMUP_DAILY", dir, 0, Double.NaN);
            return;
        }
        if (decision.equals("SHADOW")) {
            shadow = new Shadow(dir, n, t);
            shadow.dueAt = t + PERIOD.getInterval();
            shadowsOpened++;
            log("SHADOW", "event", "OPEN", "t", t, "sig", t, "dir", dir, "n", n);
            return;
        }
        double v = vLast;
        double qstar = riskPerN * es / (n * v);
        double u = lotStepUnits * Math.floor(riskPerN * es / (lotStepUnits * n * v));
        if (u <= 0) {
            skip(t, "SIZE_ZERO", dir, u, qstar);
            return;
        }
        if (u * c * v > maxLeverage * eq) {
            skip(t, "LEVERAGE_ENTRY", dir, u, qstar);
            return;
        }
        if (shadow != null) {
            log("SHADOW", "event", "DROP_FAILSAFE", "t", t, "sig", shadow.sigT, "dir", shadow.dir);
            shadow = null;
        }
        enter(dir, kind, t, n, u, v, eq, es, k, qstar);
    }

    private double chanHigh(int len, long t) throws JFException {
        double[] x = indicators.max(instrument, PERIOD, OfferSide.BID, IIndicators.AppliedPrice.HIGH, len, FILTER, 2, t, 0);
        return x.length == 2 ? x[0] : Double.NaN;
    }

    private double chanLow(int len, long t) throws JFException {
        double[] x = indicators.min(instrument, PERIOD, OfferSide.BID, IIndicators.AppliedPrice.LOW, len, FILTER, 2, t, 0);
        return x.length == 2 ? x[0] : Double.NaN;
    }

    /** V at the close of 4h candle t: 1, 1 / mid or mid of the conversion pair's candle t. */
    private double vAt(long t) throws JFException {
        if (convPair == null) {
            return 1.0;
        }
        List<IBar> b = history.getBars(convPair, PERIOD, OfferSide.BID, FILTER, 1, t, 0);
        List<IBar> a = history.getBars(convPair, PERIOD, OfferSide.ASK, FILTER, 1, t, 0);
        if (b.isEmpty() || a.isEmpty()) {
            log("V_MISSING", "t", t, "pair", convPair);
            return vLast;
        }
        if (b.get(0).getTime() != t) {
            log("V_STALE", "t", t, "pair", convPair, "barTime", b.get(0).getTime());
        }
        double mid = (b.get(0).getClose() + a.get(0).getClose()) / 2;
        return convInverse ? 1.0 / mid : mid;
    }

    /** Turtle N over a fixed window: TR from the second bar on, seeded with the mean of the first p, then Wilder. */
    static double wilderN(List<IBar> d, int p) {
        if (d.size() <= p) {
            return Double.NaN;
        }
        double sum = 0;
        for (int i = 1; i <= p; i++) {
            sum += trueRange(d.get(i), d.get(i - 1).getClose());
        }
        double n = sum / p;
        for (int i = p + 1; i < d.size(); i++) {
            n = ((p - 1) * n + trueRange(d.get(i), d.get(i - 1).getClose())) / p;
        }
        return n;
    }

    static double trueRange(IBar b, double prevClose) {
        return Math.max(b.getHigh() - b.getLow(), Math.max(Math.abs(b.getHigh() - prevClose), Math.abs(b.getLow() - prevClose)));
    }

    private String state() {
        if (pos != null) {
            return "OPEN";
        }
        if (shadow != null) {
            return shadow.exitPending ? "SHADOW_EXIT_PENDING" : "SHADOW";
        }
        return "FLAT";
    }

    private void skip(long t, String kind, int dir, double u, double qstar) {
        skips++;
        log("SKIP", "t", t, "kind", kind, "dir", dir, "u", u, "qstar", qstar);
    }

    private void setLastWinner(boolean value, long t, String source) {
        lastWinner = value;
        log("LAST_WINNER", "t", t, "value", value, "source", source);
    }

    // ------------------------------------------------------------------ orders
    private void enter(int dir, String kind, long sigT, double n, double u, double v, double eq, double es, int k,
                       double qstar) throws JFException {
        pos = new Pos(++posCount, dir, kind, sigT, n, u, v);
        entries++;
        log("ENTRY", "t", sigT, "pos", pos.id, "dir", dir, "kind", kind, "n", n, "u", u, "v", v, "equity", eq,
                "es", es, "k", k, "qstar", qstar, "risk", stopN * n * u * v);
        // The first Unit is sent on the first tick at or after the signal candle's close (see onTick).
        pos.entryDueAt = sigT + PERIOD.getInterval();
    }

    private void submitUnit(int idx) throws JFException {
        ITick tick = history.getLastTick(instrument);
        double px = pos.dir == 1 ? tick.getAsk() : tick.getBid();
        double sl = roundStop(px - pos.dir * stopN * pos.n);
        IEngine.OrderCommand cmd = pos.dir == 1 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
        String label = "DT_" + pos.id + "_" + idx + "_" + (++orderCount);
        IOrder o = engine.submitOrder(label, instrument, cmd, pos.u / 1_000_000.0, 0, slippagePips, sl, 0);
        Unit un = new Unit(pos, idx);
        units.put(o, un);
        pos.orders.add(o);
        if (idx > 1) {
            pos.pendingAdd = true;
        }
    }

    private void closeAll(String reason) throws JFException {
        pos.closing = true;
        pos.exitReason = reason;
        for (IOrder o : pos.orders) {
            if (o.getState() == IOrder.State.FILLED) {
                o.close();
            }
        }
    }

    private double roundStop(double stop) {
        return new BigDecimal(stop).setScale(instrument.getPipScale() + 1, RoundingMode.HALF_UP).doubleValue();
    }

    // ------------------------------------------------------------------ ticks: shadow fills and exits, adds
    @Override
    public void onTick(Instrument instr, ITick tick) throws JFException {
        if (instr != instrument) {
            return;
        }
        long now = tick.getTime();
        // Orders decided at a candle's close go out on the first tick at or after that close (the open of t+1).
        if (pos != null && pos.entryDueAt > 0 && now >= pos.entryDueAt) {
            pos.entryDueAt = 0;
            submitUnit(1);
        }
        if (pos != null && pos.exitDueAt > 0 && now >= pos.exitDueAt) {
            pos.exitDueAt = 0;
            closeAll(pos.exitReason);
        }
        boolean shadowDue = shadow != null && now >= shadow.dueAt;
        if (shadowDue && shadow.exitPending) {
            double px = shadow.dir == 1 ? tick.getBid() : tick.getAsk();
            boolean win = shadow.dir * (px - shadow.fill) > 0;
            log("SHADOW", "event", "EXIT", "t", tick.getTime(), "sig", shadow.sigT, "dir", shadow.dir, "price", px,
                    "win", win);
            setLastWinner(win, tick.getTime(), "SHADOW_CHANNEL");
            shadow = null;
        }
        if (shadowDue && shadow != null && !shadow.filled) {
            shadow.fill = shadow.dir == 1 ? tick.getAsk() : tick.getBid();
            shadow.stop = shadow.fill - shadow.dir * stopN * shadow.n;
            shadow.filled = true;
            log("SHADOW", "event", "FILL", "t", tick.getTime(), "sig", shadow.sigT, "dir", shadow.dir,
                    "price", shadow.fill, "stop", shadow.stop);
        }
        if (pos == null || pos.closing || pos.filled == 0 || pos.pendingAdd || pos.filled >= maxUnits) {
            return;
        }
        double px = pos.dir == 1 ? tick.getAsk() : tick.getBid();
        if (!pos.armed) {
            if (pos.dir * (px - pos.level) < 0) {
                pos.armed = true;
                log("ADD_REARMED", "t", tick.getTime(), "pos", pos.id, "level", pos.level);
            }
            return;
        }
        if (pos.dir * (px - pos.level) >= 0) {
            if ((pos.filled + 1) * pos.u * px * vLast > maxLeverage * eqLast) {
                pos.armed = false;
                skips++;
                log("SKIP", "t", tick.getTime(), "kind", "LEVERAGE_ADD", "dir", pos.dir, "u", pos.u, "level", pos.level);
                return;
            }
            log("ADD_TRIGGER", "t", tick.getTime(), "pos", pos.id, "unit", pos.filled + 1, "level", pos.level,
                    "price", px);
            submitUnit(pos.filled + 1);
        }
    }

    @Override
    public void onMessage(IMessage message) throws JFException {
        IOrder o = message.getOrder();
        Unit un = o == null ? null : units.get(o);
        if (un == null) {
            return;
        }
        Pos p = un.pos;
        switch (message.getType()) {
            case ORDER_FILL_OK: {
                un.fill = o.getOpenPrice();
                un.fillTime = o.getFillTime();
                fills++;
                p.filled++;
                p.lastFill = un.fill;
                p.stop = un.fill - p.dir * stopN * p.n;
                p.level = un.fill + p.dir * addStepN * p.n;
                p.armed = true;
                p.pendingAdd = false;
                log("FILL", "t", un.fillTime, "pos", p.id, "unit", un.idx, "dir", p.dir, "price", un.fill,
                        "amount", o.getAmount() * 1_000_000.0, "stop", p.stop, "next_level", p.level,
                        "bid", history.getLastTick(instrument).getBid(), "ask", history.getLastTick(instrument).getAsk());
                if (p.closing) {
                    // An add that filled after the position started closing: close it with the rest.
                    o.close();
                    break;
                }
                double sl = roundStop(p.stop);
                for (IOrder x : p.orders) {
                    if (x.getState() == IOrder.State.FILLED && x.getStopLossPrice() != sl) {
                        try {
                            x.setStopLossPrice(sl);
                        } catch (JFException ex) {
                            log("STOP_MOVE_FAILED", "label", x.getLabel(), "stop", sl, "error", ex.getMessage());
                        }
                    }
                }
                log("STOP_MOVED", "t", un.fillTime, "pos", p.id, "units", p.filled, "stop", p.stop, "order_stop", sl);
                break;
            }
            case ORDER_CLOSE_OK: {
                if (p.done) {
                    break;          // an end-of-data close completed after the position was booked in onStop
                }
                un.close = o.getClosePrice();
                un.closeTime = o.getCloseTime();
                un.closed = true;
                boolean bySl = message.getReasons().contains(IMessage.Reason.ORDER_CLOSED_BY_SL);
                if (bySl && p.exitReason == null) {
                    p.exitReason = "STOP";
                }
                p.closing = true;
                log("UNIT_CLOSED", "t", un.closeTime, "pos", p.id, "unit", un.idx, "price", un.close, "by_sl", bySl,
                        "commission_usd", o.getCommissionInUSD(), "pnl_usd", o.getProfitLossInUSD());
                finishIfDone(p);
                break;
            }
            case ORDER_SUBMIT_REJECTED:
            case ORDER_FILL_REJECTED: {
                rejects++;
                log("ORDER_REJECTED", "pos", p.id, "unit", un.idx, "label", o.getLabel(), "content",
                        String.valueOf(message.getContent()).replace(',', ';'));
                units.remove(o);
                p.orders.remove(o);
                p.pendingAdd = false;
                if (p.filled == 0 && pos == p) {
                    pos = null;
                }
                finishIfDone(p);
                break;
            }
            case ORDER_CHANGED_REJECTED:
                log("ORDER_CHANGE_REJECTED", "pos", p.id, "unit", un.idx, "label", o.getLabel(), "content",
                        String.valueOf(message.getContent()).replace(',', ';'));
                break;
            default:
                break;
        }
    }

    /** When every filled Unit is closed: book the position and set lastWinner from its gross P&L. */
    private void finishIfDone(Pos p) {
        if (p.done || p.filled == 0 || p.pendingAdd) {
            return;
        }
        double gross = 0;
        int closed = 0;
        long exitT = 0;
        double exitPx = Double.NaN;
        for (IOrder o : p.orders) {
            Unit un = units.get(o);
            if (un == null || Double.isNaN(un.fill)) {
                continue;
            }
            if (!un.closed) {
                return;
            }
            closed++;
            gross += p.dir * p.u * (un.close - un.fill);
            exitT = Math.max(exitT, un.closeTime);
            exitPx = un.close;
        }
        p.done = true;
        closedPositions++;
        log("EXIT", "t", exitT, "pos", p.id, "dir", p.dir, "kind", p.kind, "sig", p.sigT, "reason",
                p.exitReason == null ? "CLOSED" : p.exitReason, "units", closed, "price", exitPx, "gross_quote", gross,
                "n", p.n, "u", p.u);
        setLastWinner(gross > 0, exitT, "REAL");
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
        // E3: a position still open at the end is closed here and tagged END_OF_DATA. The tester completes the
        // close orders after onStop returns, so the exit is booked now from the last tick (bid for a long, ask for a
        // short), before RUN_SUMMARY; the late close messages then find the position done.
        if (pos != null && !pos.done && pos.filled > 0) {
            Pos p = pos;
            ITick last = history.getLastTick(instrument);
            double px = p.dir == 1 ? last.getBid() : last.getAsk();
            try {
                closeAll("END_OF_DATA");
            } catch (JFException ex) {
                log("END_CLOSE_FAILED", "error", ex.getMessage());
            }
            for (IOrder o : p.orders) {
                Unit un = units.get(o);
                if (un != null && !Double.isNaN(un.fill) && !un.closed) {
                    un.close = px;
                    un.closeTime = last.getTime();
                    un.closed = true;
                }
            }
            p.exitReason = "END_OF_DATA";
            finishIfDone(p);
        }
        if (shadow != null) {
            log("SHADOW", "event", "DROP_END_OF_DATA", "sig", shadow.sigT, "dir", shadow.dir);
            shadow = null;
        }
        log("RUN_SUMMARY", "strategy", "DonchianTurtle", "instrument", instrument, "filtersOn", filtersOn,
                "bars", barsUsed, "barsFiltered", barsFiltered, "firstBar", firstBar, "lastBar", lastBar,
                "signals", signals, "entries", entries, "shadows", shadowsOpened, "skips", skips, "fills", fills,
                "positions", closedPositions, "rejects", rejects, "equity", account.getEquity());
        // The tester delivers the end-of-data close confirmations after onStop; the log ends here.
        summaryPrinted = true;
    }

    // ------------------------------------------------------------------ log
    private void log(String key, Object... kv) {
        if (summaryPrinted) {
            return;
        }
        StringBuilder b = new StringBuilder(key);
        for (int i = 0; i + 1 < kv.length; i += 2) {
            b.append(',').append(kv[i]).append('=').append(kv[i + 1]);
        }
        console.getOut().println(b);
    }

    // ------------------------------------------------------------------ records
    private static final class Pos {
        final int id;
        final int dir;
        final String kind;
        final long sigT;
        final double n;
        final double u;
        final double vSig;
        final List<IOrder> orders = new ArrayList<>();
        int filled;
        double lastFill = Double.NaN;
        double stop = Double.NaN;
        double level = Double.NaN;
        boolean armed = true;
        boolean pendingAdd;
        boolean closing;
        boolean done;
        String exitReason;
        long entryDueAt;
        long exitDueAt;

        Pos(int id, int dir, String kind, long sigT, double n, double u, double vSig) {
            this.id = id;
            this.dir = dir;
            this.kind = kind;
            this.sigT = sigT;
            this.n = n;
            this.u = u;
            this.vSig = vSig;
        }
    }

    private static final class Unit {
        final Pos pos;
        final int idx;
        double fill = Double.NaN;
        long fillTime;
        double close = Double.NaN;
        long closeTime;
        boolean closed;

        Unit(Pos pos, int idx) {
            this.pos = pos;
            this.idx = idx;
        }
    }

    private static final class Shadow {
        final int dir;
        final double n;
        final long sigT;
        boolean filled;
        double fill = Double.NaN;
        double stop = Double.NaN;
        boolean exitPending;
        long dueAt;

        Shadow(int dir, double n, long sigT) {
            this.dir = dir;
            this.n = n;
            this.sigT = sigT;
        }
    }
}
