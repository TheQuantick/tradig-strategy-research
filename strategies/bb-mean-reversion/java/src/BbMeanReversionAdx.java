import java.math.BigDecimal;
import java.math.RoundingMode;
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
 * Bollinger Band mean reversion with an ADX range filter (docs/bb-mean-reversion-adx-spec.md rev. 3), as one native
 * JForex strategy. The candle feed of the configured period drives it (onBar), stops are server-side stop-loss orders,
 * targets are take-profit orders, and every indicator comes from feed-based IIndicators calls anchored at the bar time.
 * It keeps no candles of its own.
 *
 * The model, at the close of each bid candle t of the period, from entry to exit:
 *   1. Indicators at t, including candle t: BB(20, 2) of the bid close with the population SD (MID, UB, LB), Wilder
 *      ADX(14) and ATR(14) on bid. A feed call anchored at t returns [.., t-1, t]: the last element is t.
 *   2. A long when FLAT: ADX[t] < 25, C[t] > LB[t], C[t] < MID[t], and L[t] <= LB[t] or C[t-1] <= LB[t-1]. A short
 *      mirrors it at UB. With adxFilterOn = false (run U), the ADX condition is always true and E4 never fires.
 *   3. Size U = 2000 floor(min(0.01 E / (D V), 20 E / (Cmid V)) / 2000), D = 1.5 ATR[t], E the sizing equity
 *      (sizingEquity, 50,000 USD: sizes do not compound, user decision 2026-10-20; 0 = the account equity at this close),
 *      V the USD value of a 1.0 move (from the conversion pair's mid close of candle t), Cmid the mid close.
 *   4. Two market orders of U/2 (half A and half B) go out on the first tick at or after the close (the open of t+1).
 *      Both carry one stop at the first fill -/+ D, never moved. Half A's take-profit is MID, half B's the opposite
 *      band; at every later close both move to the new bands, or close at market if the level is already crossed.
 *   5. E4: with a position open, ADX[t] > 30 closes everything on the first tick after the close. End of data (E5):
 *      anything open when the strategy stops is closed and booked at the last tick.
 *
 * Log lines go through context.getConsole(), one event per line, as KEY,field=value,..., for engine/validate.py. The
 * first line is RUN_HEADER and the last is RUN_SUMMARY. Times are UTC milliseconds.
 *
 * JForex traps handled here: amounts are in millions; stop-loss and take-profit prices are rounded to the instrument's
 * 0.1-pip step, in the direction that keeps the trigger identical to the model's comparison on that price grid (a
 * long's stop down and take-profit up, a short's the reverse: a bid at or below 1.14541 is a bid at or below a stop of
 * 1.145415); ADX and ATR are asked for 1,000 values so their Wilder seed has decayed; the bbands output order is
 * upper, middle, lower; only the one conversion pair is subscribed; fill prices are captured at ORDER_FILL_OK.
 */
public class BbMeanReversionAdx implements IStrategy {

    // ------------------------------------------------------------------ parameters (spec Section 9 defaults)
    @Configurable("Instrument")
    public Instrument instrument = Instrument.EURUSD;
    @Configurable("Period (FIVE_MINS, FIFTEEN_MINS, ONE_HOUR, FOUR_HOURS)")
    public Period period = Period.ONE_HOUR;
    @Configurable("ADX filter on (run F); off = ADX entry always true and no ADX exit (run U)")
    public boolean adxFilterOn = true;
    @Configurable("Risk per position at the stop (share of equity)")
    public double riskPct = 0.01;
    @Configurable("Bollinger period")
    public int bbPeriod = 20;
    @Configurable("Bollinger width, standard deviations")
    public double bbDev = 2.0;
    @Configurable("ADX period")
    public int adxPeriod = 14;
    @Configurable("ADX entry threshold (strict <)")
    public double adxEntry = 25.0;
    @Configurable("ADX exit threshold (strict >)")
    public double adxExit = 30.0;
    @Configurable("ATR period")
    public int atrPeriod = 14;
    @Configurable("Stop distance, ATR")
    public double stopAtr = 1.5;
    @Configurable("Leverage cap (x equity)")
    public double maxLeverage = 20.0;
    @Configurable("Lot step and minimum, units (two halves)")
    public double lotStepUnits = 2000;
    @Configurable("Sizing equity, USD (0 = account equity at each close, compounding)")
    public double sizingEquity = 50_000;
    @Configurable("Maximum slippage, pips")
    public double slippagePips = 5;
    @Configurable("Log every candle")
    public boolean logBars = true;

    static final Filter FILTER = Filter.WEEKENDS;
    static final int WARM_WINDOW = 1000;
    static final double MID_TIE = 1e-7;
    static final String[] HALF = {"A", "B"};

    // ------------------------------------------------------------------ state
    private IContext context;
    private IConsole console;
    private IHistory history;
    private IEngine engine;
    private IIndicators indicators;
    private IAccount account;

    private Instrument convPair;          // null: the quote is USD
    private boolean convInverse;
    private Pos pos;
    private int posCount;
    private final Map<IOrder, Half> halves = new LinkedHashMap<>();

    private int barsUsed;
    private int barsFiltered;
    private int signals;
    private int ignored;
    private int entries;
    private int skips;
    private int fills;
    private int closedPositions;
    private int targetUpdates;
    private int targetMarketCloses;
    private int rejects;
    private int changeRejects;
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
        ITick last = history.getLastTick(instrument);
        log("RUN_HEADER", "strategy", "BbMeanReversionAdx", "instrument", instrument, "period", period,
                "filter", FILTER, "adxFilterOn", adxFilterOn, "riskPct", riskPct, "bbPeriod", bbPeriod, "bbDev", bbDev,
                "adxPeriod", adxPeriod, "adxEntry", adxEntry, "adxExit", adxExit, "atrPeriod", atrPeriod,
                "stopAtr", stopAtr, "maxLeverage", maxLeverage, "lotStepUnits", lotStepUnits, "sizingEquity", sizingEquity,
                "conversion", convPair == null ? "none" : convPair + (convInverse ? "(inverse)" : ""),
                "startTime", last == null ? -1 : last.getTime(), "equity", account.getEquity(),
                "currency", account.getAccountCurrency());
    }

    // ------------------------------------------------------------------ the close of candle t
    @Override
    public void onBar(Instrument instr, Period p, IBar askBar, IBar bidBar) throws JFException {
        if (instr != instrument || p != period) {
            return;
        }
        long t = bidBar.getTime();
        // Only candles the WEEKENDS filter keeps: the indicators see the same series.
        List<IBar> two = history.getBars(instrument, period, OfferSide.BID, FILTER, 2, t, 0);
        if (two.isEmpty() || two.get(two.size() - 1).getTime() != t) {
            barsFiltered++;
            return;
        }
        barsUsed++;
        if (firstBar < 0) {
            firstBar = t;
        }
        lastBar = t;

        double c = bidBar.getClose();
        double cPrev = two.size() == 2 ? two.get(0).getClose() : Double.NaN;
        double[][] bb = indicators.bbands(instrument, period, OfferSide.BID, IIndicators.AppliedPrice.CLOSE, bbPeriod,
                bbDev, bbDev, IIndicators.MaType.SMA, FILTER, 2, t, 0);
        double ub = bb[0][1], mid = bb[1][1], lb = bb[2][1], ubPrev = bb[0][0], lbPrev = bb[2][0];
        double[] adxs = indicators.adx(instrument, period, OfferSide.BID, adxPeriod, FILTER, WARM_WINDOW, t, 0);
        double adx = adxs.length > 0 ? adxs[adxs.length - 1] : Double.NaN;
        double[] atrs = indicators.atr(instrument, period, OfferSide.BID, atrPeriod, FILTER, WARM_WINDOW, t, 0);
        double atr = atrs.length > 0 ? atrs[atrs.length - 1] : Double.NaN;
        double eq = account.getEquity();
        double v = vAt(t);

        if (logBars) {
            log("BAR", "t", t, "o", bidBar.getOpen(), "h", bidBar.getHigh(), "l", bidBar.getLow(), "c", c,
                    "oa", askBar.getOpen(), "ha", askBar.getHigh(), "la", askBar.getLow(), "ca", askBar.getClose(),
                    "vol", bidBar.getVolume(), "mid", mid, "ub", ub, "lb", lb, "ub_prev", ubPrev, "lb_prev", lbPrev,
                    "c_prev", cPrev, "adx", adx, "atr", atr, "equity", eq, "v", v, "state", state());
        }
        if (bidBar.getVolume() == 0 || askBar.getVolume() == 0) {
            log("NO_TICKS_BAR", "t", t);
        }

        // A close exactly on the middle band gives no entry. The feed's middle band carries float noise from its
        // sum (103.79100000000001 for an exact mean of 103.791), so equality is taken within MID_TIE: prices are
        // multiples of 1e-5, the exact 20-bar mean a multiple of 5e-7, so a close off the mean differs by at least
        // that much.
        boolean onMid = Math.abs(c - mid) < MID_TIE;
        int raw = 0;
        if (!onMid && c > lb && c < mid && (bidBar.getLow() <= lb || cPrev <= lbPrev)) {
            raw = 1;
        } else if (!onMid && c < ub && c > mid && (bidBar.getHigh() >= ub || cPrev >= ubPrev)) {
            raw = -1;
        }
        boolean gate = !adxFilterOn || adx < adxEntry;

        if (pos != null) {
            if (pos.closing || pos.entryDueAt > 0) {
                return;
            }
            if (adxFilterOn && adx > adxExit) {
                // E4: everything still open closes on the first tick at or after this close (the open of t+1).
                log("EXIT_SIGNAL", "t", t, "pos", pos.id, "dir", pos.dir, "adx", adx);
                pos.closing = true;
                pos.exitReason = "E4_ADX";
                pos.exitDueAt = t + period.getInterval();
                return;
            }
            // Levels for candle t+1 come from candle t.
            moveTarget(pos.half[0], mid, t);
            moveTarget(pos.half[1], pos.dir == 1 ? ub : lb, t);
            if (raw != 0 && gate) {
                ignored++;
                log("SIGNAL_IGNORED", "t", t, "pos", pos.id, "dir", raw, "state", state());
            }
            return;
        }
        if (raw == 0 || !gate) {
            return;
        }
        signals++;
        double d = stopAtr * atr;
        double cmid = (c + askBar.getClose()) / 2;
        double es = sizingEquity > 0 ? sizingEquity : eq;
        double qRisk = riskPct * es / (d * v);
        double qLev = maxLeverage * es / (cmid * v);
        double u = lotStepUnits * Math.floor(Math.min(qRisk, qLev) / lotStepUnits);
        log("SIGNAL", "t", t, "dir", raw, "c", c, "c_prev", cPrev, "l", bidBar.getLow(), "h", bidBar.getHigh(),
                "mid", mid, "ub", ub, "lb", lb, "ub_prev", ubPrev, "lb_prev", lbPrev, "adx", adx, "atr", atr,
                "equity", eq, "v", v, "u", u, "q_risk", qRisk, "q_lev", qLev, "risk", u * d * v);
        if (u <= 0) {
            skips++;
            log("SKIP", "t", t, "kind", "SIZE_ZERO", "dir", raw, "u", u);
            return;
        }
        pos = new Pos(++posCount, raw, t, atr, d, u, v);
        pos.tpA = mid;
        pos.tpB = raw == 1 ? ub : lb;
        pos.entryDueAt = t + period.getInterval();
        entries++;
    }

    /** V at the close of candle t: 1, 1 / mid or mid of the conversion pair's candle t. */
    private double vAt(long t) throws JFException {
        if (convPair == null) {
            return 1.0;
        }
        List<IBar> b = history.getBars(convPair, period, OfferSide.BID, FILTER, 1, t, 0);
        List<IBar> a = history.getBars(convPair, period, OfferSide.ASK, FILTER, 1, t, 0);
        if (b.isEmpty() || a.isEmpty()) {
            log("V_MISSING", "t", t, "pair", convPair);
            return Double.NaN;
        }
        if (b.get(0).getTime() != t) {
            log("V_STALE", "t", t, "pair", convPair, "barTime", b.get(0).getTime());
        }
        double m = (b.get(0).getClose() + a.get(0).getClose()) / 2;
        return convInverse ? 1.0 / m : m;
    }

    private String state() {
        if (pos == null) {
            return "FLAT";
        }
        boolean a = pos.half[0] != null && pos.half[0].isOpen();
        boolean b = pos.half[1] != null && pos.half[1].isOpen();
        if (pos.entryDueAt > 0) {
            return "ENTRY_PENDING";
        }
        return a && b ? "OPEN_AB" : (b ? "OPEN_B" : (a ? "OPEN_A" : "CLOSING"));
    }

    // ------------------------------------------------------------------ orders
    private boolean crossed(int dir, double level, ITick tick) {
        return dir == 1 ? level <= tick.getBid() : level >= tick.getAsk();
    }

    private void submit(ITick tick) throws JFException {
        double px = pos.dir == 1 ? tick.getAsk() : tick.getBid();
        double sl = roundStop(pos.dir, px - pos.dir * pos.d);
        IEngine.OrderCommand cmd = pos.dir == 1 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
        double[] tp = {pos.tpA, pos.tpB};
        for (int k = 0; k < 2; k++) {
            boolean x = crossed(pos.dir, tp[k], tick);
            String label = "BMR_" + pos.id + "_" + HALF[k];
            IOrder o = engine.submitOrder(label, instrument, cmd, pos.u / 2 / 1_000_000.0, 0, slippagePips, sl,
                    x ? 0 : roundTarget(pos.dir, tp[k]));
            Half h = new Half(pos, k, o);
            h.closeOnFill = x;
            h.level = tp[k];
            pos.half[k] = h;
            halves.put(o, h);
            log("ORDER", "t", tick.getTime(), "pos", pos.id, "half", HALF[k], "dir", pos.dir, "amount", pos.u / 2,
                    "stop", sl, "tp", x ? 0 : roundTarget(pos.dir, tp[k]), "level", tp[k], "crossed", x, "bid", tick.getBid(),
                    "ask", tick.getAsk());
        }
    }

    /** Move one half's take-profit to level at the close of candle t, or close it if level is already crossed. */
    private void moveTarget(Half h, double level, long t) throws JFException {
        if (h == null || !h.isOpen()) {
            return;
        }
        ITick tick = history.getLastTick(instrument);
        h.level = level;
        if (crossed(h.pos.dir, level, tick)) {
            targetMarketCloses++;
            h.marketReason = h.idx == 0 ? "E2_TARGET1" : "E3_TARGET2";
            log("TARGET_CROSSED", "t", t, "tick_t", tick.getTime(), "pos", h.pos.id, "half", HALF[h.idx], "level", level,
                    "bid", tick.getBid(), "ask", tick.getAsk());
            safeClose(h.order, "TARGET_CROSSED");
            return;
        }
        double tp = roundTarget(h.pos.dir, level);
        targetUpdates++;
        log("TARGET_UPDATE", "t", t, "pos", h.pos.id, "half", HALF[h.idx], "level", level, "tp", tp,
                "stop", h.order.getStopLossPrice());
        if (h.order.getTakeProfitPrice() != tp) {
            try {
                h.order.setTakeProfitPrice(tp);
            } catch (JFException ex) {
                changeRejects++;
                log("TARGET_REJECTED", "t", t, "pos", h.pos.id, "half", HALF[h.idx], "tp", tp, "error",
                        String.valueOf(ex.getMessage()).replace(',', ';'));
            }
        }
    }

    /** Close an order only while it is FILLED; an order already closed (for example by its stop on the tick that
     *  filled it, at a weekend gap) is logged and left alone, so no exception can stop the strategy. */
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

    private void closeOpen(String reason) throws JFException {
        pos.closing = true;
        pos.exitReason = reason;
        for (Half h : pos.half) {
            if (h != null && h.isOpen()) {
                safeClose(h.order, reason);
            }
        }
    }

    // Rounding starts from the double's shortest decimal form (BigDecimal.valueOf), not its exact binary value: a level
    // printed as 1.12944 may be stored just below it, and a short's take-profit must then stay at 1.12944, where an ask
    // of 1.12944 reaches the model's level.

    /** A long's stop rounds down and a short's up, so the order triggers exactly when the model's stop does. */
    private double roundStop(int dir, double price) {
        return BigDecimal.valueOf(price).setScale(instrument.getPipScale() + 1,
                dir == 1 ? RoundingMode.FLOOR : RoundingMode.CEILING).doubleValue();
    }

    /** A long's take-profit rounds up and a short's down, so the order fills exactly when the model's target does. */
    private double roundTarget(int dir, double price) {
        return BigDecimal.valueOf(price).setScale(instrument.getPipScale() + 1,
                dir == 1 ? RoundingMode.CEILING : RoundingMode.FLOOR).doubleValue();
    }

    // ------------------------------------------------------------------ ticks: orders due at the open of t+1
    @Override
    public void onTick(Instrument instr, ITick tick) throws JFException {
        if (instr != instrument || pos == null) {
            return;
        }
        long now = tick.getTime();
        if (pos.entryDueAt > 0 && now >= pos.entryDueAt) {
            pos.entryDueAt = 0;
            submit(tick);
        }
        if (pos != null && pos.exitDueAt > 0 && now >= pos.exitDueAt) {
            pos.exitDueAt = 0;
            closeOpen(pos.exitReason);
        }
    }

    @Override
    public void onMessage(IMessage message) throws JFException {
        IOrder o = message.getOrder();
        Half h = o == null ? null : halves.get(o);
        if (h == null) {
            return;
        }
        Pos p = h.pos;
        switch (message.getType()) {
            case ORDER_FILL_OK: {
                h.fill = o.getOpenPrice();
                h.fillTime = o.getFillTime();
                h.filled = true;
                fills++;
                if (Double.isNaN(p.fill)) {
                    // One stop for both halves, from the first fill.
                    p.fill = h.fill;
                    p.stop = p.fill - p.dir * p.d;
                }
                double sl = roundStop(p.dir, p.stop);
                if (o.getStopLossPrice() != sl) {
                    try {
                        o.setStopLossPrice(sl);
                    } catch (JFException ex) {
                        changeRejects++;
                        log("STOP_REJECTED", "pos", p.id, "half", HALF[h.idx], "stop", sl, "error",
                                String.valueOf(ex.getMessage()).replace(',', ';'));
                    }
                }
                log("FILL", "t", h.fillTime, "pos", p.id, "half", HALF[h.idx], "dir", p.dir, "sig", p.sigT,
                        "price", h.fill, "amount", o.getAmount() * 1_000_000.0, "stop", p.stop, "order_stop", sl,
                        "tp", o.getTakeProfitPrice(), "atr", p.atr, "u", p.u, "v", p.vSig);
                if (p.closing || h.closeOnFill) {
                    if (h.closeOnFill) {
                        h.marketReason = h.idx == 0 ? "E2_TARGET1" : "E3_TARGET2";
                        targetMarketCloses++;
                    }
                    safeClose(o, "ON_FILL");
                }
                break;
            }
            case ORDER_CLOSE_OK: {
                if (h.closed) {
                    break;          // an end-of-data close completed after it was booked in onStop
                }
                h.close = o.getClosePrice();
                h.closeTime = o.getCloseTime();
                h.closed = true;
                boolean bySl = message.getReasons().contains(IMessage.Reason.ORDER_CLOSED_BY_SL);
                boolean byTp = message.getReasons().contains(IMessage.Reason.ORDER_CLOSED_BY_TP);
                String reason;
                if (bySl) {
                    reason = "E1_STOP";
                } else if (byTp) {
                    reason = h.idx == 0 ? "E2_TARGET1" : "E3_TARGET2";
                } else if (h.marketReason != null) {
                    reason = h.marketReason;
                } else {
                    reason = p.exitReason == null ? "CLOSED" : p.exitReason;
                }
                log("HALF_CLOSED", "t", h.closeTime, "pos", p.id, "half", HALF[h.idx], "reason", reason,
                        "price", h.close, "by_sl", bySl, "by_tp", byTp, "market", h.marketReason != null && !bySl && !byTp,
                        "stop", o.getStopLossPrice(), "level", h.level, "commission_usd", o.getCommissionInUSD(),
                        "pnl_usd", o.getProfitLossInUSD());
                finishIfDone(p);
                break;
            }
            case ORDER_SUBMIT_REJECTED:
            case ORDER_FILL_REJECTED: {
                rejects++;
                log("ORDER_REJECTED", "pos", p.id, "half", HALF[h.idx], "label", o.getLabel(), "content",
                        String.valueOf(message.getContent()).replace(',', ';'));
                h.closed = true;
                h.rejected = true;
                finishIfDone(p);
                break;
            }
            case ORDER_CHANGED_REJECTED:
                changeRejects++;
                log("ORDER_CHANGE_REJECTED", "pos", p.id, "half", HALF[h.idx], "label", o.getLabel(), "content",
                        String.valueOf(message.getContent()).replace(',', ';'));
                break;
            default:
                break;
        }
    }

    /** When both halves are closed: book the position. */
    private void finishIfDone(Pos p) {
        if (p.done) {
            return;
        }
        double gross = 0;
        long exitT = 0;
        for (Half h : p.half) {
            if (h == null || !h.closed) {
                return;
            }
            if (h.filled) {
                gross += p.dir * (p.u / 2) * (h.close - h.fill);
                exitT = Math.max(exitT, h.closeTime);
            }
        }
        p.done = true;
        closedPositions++;
        log("EXIT", "t", exitT, "pos", p.id, "dir", p.dir, "sig", p.sigT, "fill", p.fill, "stop", p.stop,
                "gross_quote", gross, "u", p.u);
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
        // E5: anything still open at the end is closed here and tagged END_OF_DATA. The tester completes the close
        // orders after onStop returns, so the exit is booked now from the last tick (bid for a long, ask for a short),
        // before RUN_SUMMARY; the late close messages then find the halves closed.
        if (pos != null && !pos.done) {
            Pos p = pos;
            ITick last = history.getLastTick(instrument);
            double px = p.dir == 1 ? last.getBid() : last.getAsk();
            for (Half h : p.half) {
                if (h == null || h.closed) {
                    continue;
                }
                if (h.filled) {
                    safeClose(h.order, "END_OF_DATA");
                    log("HALF_CLOSED", "t", last.getTime(), "pos", p.id, "half", HALF[h.idx], "reason", "END_OF_DATA",
                            "price", px, "by_sl", false, "by_tp", false, "market", false, "stop", h.order.getStopLossPrice(),
                            "level", h.level, "commission_usd", Double.NaN, "pnl_usd", Double.NaN);
                    h.close = px;
                    h.closeTime = last.getTime();
                }
                h.closed = true;
            }
            finishIfDone(p);
        }
        log("RUN_SUMMARY", "strategy", "BbMeanReversionAdx", "instrument", instrument, "period", period,
                "adxFilterOn", adxFilterOn, "bars", barsUsed, "barsFiltered", barsFiltered, "firstBar", firstBar,
                "lastBar", lastBar, "signals", signals, "ignored", ignored, "entries", entries, "skips", skips,
                "fills", fills, "positions", closedPositions, "targetUpdates", targetUpdates,
                "targetMarketCloses", targetMarketCloses, "rejects", rejects, "changeRejects", changeRejects,
                "equity", account.getEquity());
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
        final long sigT;
        final double atr;
        final double d;
        final double u;
        final double vSig;
        final Half[] half = new Half[2];
        double tpA = Double.NaN;
        double tpB = Double.NaN;
        double fill = Double.NaN;
        double stop = Double.NaN;
        boolean closing;
        boolean done;
        String exitReason;
        long entryDueAt;
        long exitDueAt;

        Pos(int id, int dir, long sigT, double atr, double d, double u, double vSig) {
            this.id = id;
            this.dir = dir;
            this.sigT = sigT;
            this.atr = atr;
            this.d = d;
            this.u = u;
            this.vSig = vSig;
        }
    }

    private static final class Half {
        final Pos pos;
        final int idx;
        final IOrder order;
        boolean filled;
        boolean closed;
        boolean rejected;
        boolean closeOnFill;
        String marketReason;
        double level = Double.NaN;
        double fill = Double.NaN;
        long fillTime;
        double close = Double.NaN;
        long closeTime;

        Half(Pos pos, int idx, IOrder order) {
            this.pos = pos;
            this.idx = idx;
            this.order = order;
        }

        boolean isOpen() {
            return filled && !closed;
        }
    }
}
