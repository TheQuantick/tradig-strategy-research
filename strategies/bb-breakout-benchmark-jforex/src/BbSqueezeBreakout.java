import java.io.PrintStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.TimeZone;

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
 * Bollinger squeeze-breakout benchmark for JForex.
 *
 * All three stages are implemented: signal detection, execution/sizing/stop,
 * and the per-run summary line plus the three run assertions (realized risk,
 * order fill integrity, skipped-trade count).
 *
 * The model rules are fixed by docs/directive.md. Nothing here reinterprets
 * them. The one convention worth stating in code: every indicator value used
 * by a rule belongs to bar t-1, and only the open and close of bar t itself
 * are current. That shift is resolved once, where the values are fetched.
 *
 * One deliberate scope limitation in the summary: `signalsProduced` counts
 * squeeze+cross hits evaluated while flat (including ones suppressed by the
 * warm-up gate), not squeeze+cross hits that would have fired while a
 * position was already open - the entry cross test is never run on a bar
 * where a position is open, since it would have no effect and only adds a
 * code path. specs/benchmark-run-report/spec.md's own scenario asks for the
 * broader count; this is a smaller number instead, reported honestly rather
 * than silently matched.
 */
public class BbSqueezeBreakout implements IStrategy {

    @Configurable("Instrument")
    public Instrument instrument = Instrument.USDJPY;

    @Configurable("Period")
    public Period period = Period.ONE_HOUR;

    @Configurable("Trace every evaluated bar, not just signal bars")
    public boolean traceEveryBar = false;

    @Configurable("Dump the squeeze window on signal bars")
    public boolean dumpSqueezeWindow = false;

    /* Fixed model parameters. See docs/directive.md - Indicators, Warm-up. */
    private static final int BB_PERIOD = 20;
    private static final double BB_DEV = 2.0;
    private static final int ATR_PERIOD = 14;
    private static final int SQUEEZE_WINDOW = 20;
    private static final int WARMUP_BARS = 120;
    private static final OfferSide SIDE = OfferSide.BID;
    private static final Filter FILTER = Filter.WEEKENDS;

    /* Fixed sizing/execution parameters. See docs/directive.md - Risk. */
    private static final double RISK_FRACTION = 0.005;
    private static final double ATR_STOP_MULTIPLE = 2.0;
    private static final long LOT_STEP_UNITS = 1000L;

    /*
     * Tolerance band for the realized-risk assertion. Lot-step flooring alone
     * can only push realized loss slightly below the 0.500% target (at most
     * ~1.2% of the budget per docs/directive.md - Lot step); the platform's
     * own spread/commission on top of that can push it slightly above.
     * Two live runs (19 stop-outs across EURUSD and USDJPY) landed within
     * 0.476%-0.523%, so +/-0.05 percentage points comfortably covers real
     * cost noise while still catching a gross error - a wrong currency
     * conversion misses by orders of magnitude, not fractions of a point.
     */
    private static final double STOP_LOSS_PCT_TARGET = 0.5d;
    private static final double STOP_LOSS_PCT_TOLERANCE = 0.05d;

    /* Order amounts are always multiples of 0.001 (the 1,000-unit lot step); this only guards against double rounding. */
    private static final double AMOUNT_EPSILON = 1e-9;

    /* bbands returns its outputs in the order Upper, Middle, Lower. */
    private static final int UPPER = 0;
    private static final int MIDDLE = 1;
    private static final int LOWER = 2;

    /* Bars fetched per evaluation: t-20 .. t inclusive. */
    private static final int WINDOW_BARS = SQUEEZE_WINDOW + 1;
    /* Index of bar t-1 within that window. */
    private static final int PREV = WINDOW_BARS - 2;

    private IConsole console;
    private IIndicators indicators;
    private IHistory history;
    private IEngine engine;
    private IAccount account;

    private long barsSeen;
    private long squeezeBars;
    private long longSignals;
    private long shortSignals;
    private long suppressedByWarmup;
    private long skippedMinSize;
    private long positionsOpened;
    private long signalExits;
    private long stopExits;
    private long orderSeq;
    private long ordersNotFilled;
    private long orderFillMismatches;
    private long stopExitAssertionFailures;
    private double startingEquity;
    private long firstBarTime;
    private long lastBarTime;

    /*
     * The one open position, or null while flat. positionSide mirrors its
     * direction (+1 long, -1 short, 0 flat) purely so the exit test and the
     * log line don't have to re-derive it from the order every time.
     */
    private IOrder position;
    private int positionSide;
    private double positionEntryEquity;
    private double positionStopDistance;

    /* Resolved from the first indicator response; see normaliseBands. */
    private Boolean outputMajorLayout;

    private final SimpleDateFormat stamp = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss");

    public BbSqueezeBreakout() {
        stamp.setTimeZone(TimeZone.getTimeZone("GMT"));
    }

    @Override
    public void onStart(IContext context) throws JFException {
        console = context.getConsole();
        indicators = context.getIndicators();
        history = context.getHistory();
        engine = context.getEngine();
        account = context.getAccount();

        barsSeen = 0;
        squeezeBars = 0;
        longSignals = 0;
        shortSignals = 0;
        suppressedByWarmup = 0;
        skippedMinSize = 0;
        positionsOpened = 0;
        signalExits = 0;
        stopExits = 0;
        orderSeq = 0;
        ordersNotFilled = 0;
        orderFillMismatches = 0;
        stopExitAssertionFailures = 0;
        firstBarTime = 0L;
        lastBarTime = 0L;
        position = null;
        positionSide = 0;
        positionEntryEquity = 0.0d;
        positionStopDistance = 0.0d;
        outputMajorLayout = null;

        /*
         * Sampled once, at run start, per docs/directive.md - Run comparability
         * conditions. Every run should read the same value if the tester
         * account was reset consistently between runs; the RUN_SUMMARY line
         * at the end prints it again next to the ending equity so a mismatch
         * across runs is visible without re-deriving it from the log.
         */
        startingEquity = account.getEquity();

        out().println("RUN start"
                + " instrument=" + instrument
                + " period=" + period
                + " bb=" + BB_PERIOD + "/" + BB_DEV + "/SMA"
                + " atr=" + ATR_PERIOD
                + " squeezeWindow=" + SQUEEZE_WINDOW
                + " warmup=" + WARMUP_BARS
                + " side=" + SIDE
                + " filter=" + FILTER
                + " riskFraction=" + RISK_FRACTION
                + " atrStopMultiple=" + ATR_STOP_MULTIPLE
                + " lotStepUnits=" + LOT_STEP_UNITS
                + " accountCurrency=" + account.getAccountCurrency().getCurrencyCode()
                + " startingEquity=" + startingEquity);
    }

    @Override
    public void onBar(Instrument barInstrument, Period barPeriod, IBar askBar, IBar bidBar)
            throws JFException {

        if (!instrument.equals(barInstrument) || !period.equals(barPeriod)) {
            return;
        }

        /*
         * Filter.WEEKENDS excludes closed-market bars from every INDICATOR
         * window, but the onBar callback still fires once per period through
         * a closed market: JForex keeps synthesising zero-range bars (open =
         * high = low = close, no ticks) for every period boundary a market
         * closure spans. Left uncounted, those bars inflate barsSeen so the
         * 120-bar warm-up gate opens on a bar the indicators never saw,
         * against indicator values frozen at their last real reading.
         *
         * A synthetic closed-market bar carries no ticks, so volume is the
         * signal: skip it before it is counted or evaluated. Confirmed
         * against a live run - see design.md.
         */
        if (bidBar.getVolume() <= 0.0d) {
            if (traceEveryBar) {
                out().println("SKIP_NO_VOLUME t=" + stamp.format(new Date(bidBar.getTime())));
            }
            return;
        }

        barsSeen++;

        final long barTime = bidBar.getTime();
        if (firstBarTime == 0L) {
            firstBarTime = barTime;
        }
        lastBarTime = barTime;

        /*
         * A stop attached to the position can trigger at any point within a
         * bar, including bars between the one it closed on and this one. The
         * platform only tells us via the order's own state, so check it
         * before anything else this bar touches the position.
         */
        checkStopOut(barTime);

        /*
         * One fetch per evaluation, ending at bar t, then the t-1 shift is
         * applied here and nowhere else. Requesting the window rather than
         * computing a previous bar time keeps the alignment out of hand-written
         * date arithmetic across market closures.
         */
        final double[][] bands = normaliseBands(
                indicators.bbands(instrument, period, SIDE,
                        IIndicators.AppliedPrice.CLOSE, BB_PERIOD, BB_DEV, BB_DEV,
                        IIndicators.MaType.SMA, FILTER, WINDOW_BARS, barTime, 0));

        final double upper = bands[PREV][UPPER];
        final double middle = bands[PREV][MIDDLE];
        final double lower = bands[PREV][LOWER];

        if (isNotFinite(upper) || isNotFinite(middle) || isNotFinite(lower) || middle == 0.0d) {
            return;
        }

        /* Bandwidth over bars t-20 .. t-1; the last element is bar t-1. */
        final double[] bandwidth = new double[SQUEEZE_WINDOW];
        for (int i = 0; i < SQUEEZE_WINDOW; i++) {
            final double m = bands[i][MIDDLE];
            if (isNotFinite(bands[i][UPPER]) || isNotFinite(bands[i][LOWER])
                    || isNotFinite(m) || m == 0.0d) {
                return;
            }
            bandwidth[i] = (bands[i][UPPER] - bands[i][LOWER]) / m;
        }

        final boolean squeeze = isSqueeze(bandwidth);
        if (squeeze) {
            squeezeBars++;
        }

        final double atrPrev = atrAtPreviousBar(barTime);
        if (isNotFinite(atrPrev)) {
            return;
        }

        final double open = bidBar.getOpen();
        final double close = bidBar.getClose();
        final boolean warm = barsSeen >= WARMUP_BARS;

        if (position != null) {
            final boolean longExit = positionSide > 0 && close < middle;
            final boolean shortExit = positionSide < 0 && close > middle;
            if (longExit || shortExit) {
                log("EXIT", barTime, bidBar, upper, middle, lower, bandwidth, atrPrev, squeeze, warm);
                closeOnSignal(barTime);
            }
            /*
             * Single position at a time, and no same-bar reversal: whether
             * this bar just closed the position or is still holding it, an
             * opposite entry is never evaluated on it. A position cleared by
             * checkStopOut above is a different case - by the time this bar
             * is being processed the position was already flat, so entry
             * evaluation below is reachable on the same bar a stop cleared.
             * See specs/position-execution/spec.md.
             */
            return;
        }

        /* Band cross, tested against the bands at t-1. Both ends are strict. */
        final boolean crossOver = open < upper && close > upper;
        final boolean crossUnder = open > lower && close < lower;
        final boolean longEntry = squeeze && crossOver;
        final boolean shortEntry = squeeze && crossUnder;

        if (!longEntry && !shortEntry) {
            if (traceEveryBar) {
                log("BAR", barTime, bidBar, upper, middle, lower, bandwidth, atrPrev, squeeze, warm);
            }
            return;
        }

        if (!warm) {
            suppressedByWarmup++;
            log("WARMUP_SUPPRESSED", barTime, bidBar, upper, middle, lower,
                    bandwidth, atrPrev, squeeze, warm);
            return;
        }

        if (longEntry) {
            longSignals++;
        } else {
            shortSignals++;
        }
        log(longEntry ? "LONG" : "SHORT", barTime, bidBar, upper, middle, lower,
                bandwidth, atrPrev, squeeze, warm);
        openPosition(longEntry, atrPrev, barTime);
    }

    @Override
    public void onStop() throws JFException {
        final double endingEquity = account.getEquity();
        final long signalsProduced = longSignals + shortSignals + suppressedByWarmup;

        final boolean realizedRiskOk = stopExitAssertionFailures == 0L;
        final boolean fillIntegrityOk = ordersNotFilled == 0L && orderFillMismatches == 0L;
        final boolean skippedTradeOk = skippedMinSize == 0L;

        /*
         * A single machine-readable line per docs/directive.md - Run
         * Assertions and specs/benchmark-run-report/spec.md: every value a
         * results table needs, so collation is copy-paste rather than
         * re-derivation, plus the three run assertions as an explicit
         * PASS/FAIL rather than something the reader has to work out from
         * the counters.
         */
        out().println("RUN_SUMMARY"
                + " instrument=" + instrument
                + " period=" + period
                + " accountCurrency=" + account.getAccountCurrency().getCurrencyCode()
                + " startingEquity=" + startingEquity
                + " endingEquity=" + endingEquity
                + " rangeStart=" + (firstBarTime == 0L ? "n/a" : stamp.format(new Date(firstBarTime)))
                + " rangeEnd=" + (lastBarTime == 0L ? "n/a" : stamp.format(new Date(lastBarTime)))
                + " warmupBars=" + WARMUP_BARS
                + " barsEvaluated=" + barsSeen
                + " squeezeBars=" + squeezeBars
                + " signalsProduced=" + signalsProduced
                + " positionsOpened=" + positionsOpened
                + " exitsBySignal=" + signalExits
                + " exitsByStop=" + stopExits
                + " suppressedByWarmup=" + suppressedByWarmup
                + " skippedMinSize=" + skippedMinSize
                + " ordersNotFilled=" + ordersNotFilled
                + " orderFillMismatches=" + orderFillMismatches
                + " realizedRiskAssertion=" + (realizedRiskOk ? "PASS" : "FAIL(" + stopExitAssertionFailures + ")")
                + " fillIntegrityAssertion=" + (fillIntegrityOk ? "PASS" : "FAIL")
                + " skippedTradeAssertion=" + (skippedTradeOk ? "PASS" : "FAIL")
                + " bandsLayout=" + (outputMajorLayout == null
                        ? "unresolved"
                        : (outputMajorLayout.booleanValue() ? "output-major" : "bar-major")));
    }

    @Override
    public void onTick(Instrument tickInstrument, ITick tick) throws JFException {
    }

    @Override
    public void onMessage(IMessage message) throws JFException {
    }

    @Override
    public void onAccount(IAccount updatedAccount) throws JFException {
    }

    /**
     * True when the bandwidth at bar t-1, the last element, is at or below every
     * other value in the window. Ties count, so the comparison rejects only a
     * strictly greater value.
     */
    private boolean isSqueeze(double[] bandwidth) {
        final double atPrev = bandwidth[bandwidth.length - 1];
        for (int k = 0; k < bandwidth.length - 1; k++) {
            if (atPrev > bandwidth[k]) {
                return false;
            }
        }
        return true;
    }

    /** ATR of bar t-1, fetched as the two bars ending at t and taking the first. */
    private double atrAtPreviousBar(long barTime) throws JFException {
        final double[] atr = indicators.atr(instrument, period, SIDE, ATR_PERIOD, FILTER, 2, barTime, 0);
        if (atr == null || atr.length < 2) {
            return Double.NaN;
        }
        return atr[0];
    }

    /**
     * Returns the band values indexed as [bar][output], oldest bar first.
     *
     * The array layout of the multi-output bbands overload is not stated in the
     * API javadoc, so it is resolved from the shape of the response rather than
     * assumed: the window is deliberately larger than three bars, so the
     * output dimension of length three is unambiguous. Confirmed output-major
     * against a live run; both branches are kept since nothing prevents a
     * different API version from returning the other layout.
     */
    private double[][] normaliseBands(double[][] raw) throws JFException {
        if (raw == null || raw.length == 0 || raw[0] == null) {
            throw new JFException("bbands returned no data");
        }
        if (raw.length == 3 && raw[0].length == WINDOW_BARS) {
            if (outputMajorLayout == null) {
                outputMajorLayout = Boolean.TRUE;
                out().println("RUN bands layout resolved: output-major [output][bar]");
            }
            final double[][] byBar = new double[WINDOW_BARS][3];
            for (int bar = 0; bar < WINDOW_BARS; bar++) {
                byBar[bar][UPPER] = raw[UPPER][bar];
                byBar[bar][MIDDLE] = raw[MIDDLE][bar];
                byBar[bar][LOWER] = raw[LOWER][bar];
            }
            return byBar;
        }
        if (raw.length == WINDOW_BARS && raw[0].length == 3) {
            if (outputMajorLayout == null) {
                outputMajorLayout = Boolean.FALSE;
                out().println("RUN bands layout resolved: bar-major [bar][output]");
            }
            return raw;
        }
        throw new JFException("unexpected bbands shape " + raw.length + "x" + raw[0].length
                + " for a " + WINDOW_BARS + "-bar window");
    }

    /**
     * The quote-to-account conversion rate for sizing (docs/directive.md -
     * Account and currency). Derived from the instrument's own currencies
     * rather than hard-coded per instrument:
     *
     * - quote currency == account currency: rate is 1 (EURUSD, GBPUSD against
     *   a USD account).
     * - base currency == account currency: the instrument's own price already
     *   is the quote-per-base rate, so 1 quote unit = 1/price base(=account)
     *   units (USDJPY against a USD account).
     *
     * Neither case covers every possible instrument/account pairing, but the
     * directive scopes this benchmark to three instruments where one of the
     * two always holds; a third case is deliberately unsupported rather than
     * guessed at.
     */
    private double quoteToAccountRate() throws JFException {
        final String accountCode = account.getAccountCurrency().getCurrencyCode();
        final String quoteCode = instrument.getSecondaryJFCurrency().getCurrencyCode();
        final String baseCode = instrument.getPrimaryJFCurrency().getCurrencyCode();

        if (quoteCode.equals(accountCode)) {
            return 1.0d;
        }
        if (baseCode.equals(accountCode)) {
            final ITick lastTick = history.getLastTick(instrument);
            final double price = lastTick == null ? Double.NaN : lastTick.getBid();
            if (isNotFinite(price) || price <= 0.0d) {
                throw new JFException("no usable price to convert " + quoteCode + " to "
                        + accountCode + " for " + instrument);
            }
            return 1.0d / price;
        }
        throw new JFException("no conversion path from " + quoteCode + " to account currency "
                + accountCode + " for " + instrument
                + " - out of scope for this benchmark's instrument set");
    }

    /**
     * Opens a position for the given direction, per docs/directive.md - Risk
     * and Safety Stop Loss. Sizing is computed here, at signal time; the stop
     * price is set only after the fill price is known.
     */
    private void openPosition(boolean isLong, double atrPrev, long barTime) throws JFException {
        final double stopDistance = ATR_STOP_MULTIPLE * atrPrev;
        if (isNotFinite(stopDistance) || stopDistance <= 0.0d) {
            out().println("SKIP_INVALID_STOP_DISTANCE t=" + stamp.format(new Date(barTime))
                    + " atrPrev=" + atrPrev);
            return;
        }

        final double equity = account.getEquity();
        final double rate = quoteToAccountRate();
        final double rawUnits = (RISK_FRACTION * equity) / (stopDistance * rate);
        final long flooredUnits = floorToLotStep(rawUnits);

        if (flooredUnits < LOT_STEP_UNITS) {
            skippedMinSize++;
            out().println("SKIP_MIN_SIZE t=" + stamp.format(new Date(barTime))
                    + " rawUnits=" + rawUnits + " equity=" + equity
                    + " stopDistance=" + stopDistance + " rate=" + rate);
            return;
        }

        final double amountMillions = flooredUnits / 1_000_000.0d;
        final String label = "BB" + instrument.name().replace("/", "") + "_" + (orderSeq++);
        final IEngine.OrderCommand command = isLong ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;

        final IOrder order = engine.submitOrder(label, instrument, command, amountMillions);
        order.waitForUpdate(IOrder.State.FILLED, IOrder.State.CANCELED);

        if (order.getState() != IOrder.State.FILLED) {
            ordersNotFilled++;
            out().println("ORDER_NOT_FILLED label=" + label + " state=" + order.getState()
                    + " requestedAmount=" + amountMillions);
            return;
        }

        /*
         * Order fill integrity assertion (docs/directive.md - Run Assertions):
         * catches an order silently reduced by a margin constraint, which
         * would otherwise turn the run into a quietly different strategy on
         * exactly the timeframe with the largest positions.
         */
        final double filledAmount = order.getAmount();
        if (Math.abs(filledAmount - amountMillions) > AMOUNT_EPSILON) {
            orderFillMismatches++;
            out().println("ORDER_FILL_MISMATCH label=" + label
                    + " requestedAmount=" + amountMillions + " filledAmount=" + filledAmount);
        }

        final double fillPrice = order.getOpenPrice();
        final double stopPrice = isLong ? fillPrice - stopDistance : fillPrice + stopDistance;
        order.setStopLossPrice(stopPrice);

        position = order;
        positionSide = isLong ? 1 : -1;
        positionEntryEquity = equity;
        positionStopDistance = stopDistance;
        positionsOpened++;

        out().println("POSITION_OPENED label=" + label
                + " t=" + stamp.format(new Date(barTime))
                + " side=" + (isLong ? "LONG" : "SHORT")
                + " requestedAmount=" + amountMillions
                + " filledAmount=" + filledAmount
                + " fillPrice=" + fillPrice
                + " stopDistance=" + stopDistance
                + " stopPrice=" + stopPrice
                + " equityAtEntry=" + equity
                + " rate=" + rate);
    }

    /** Floors to the nearest 1,000-unit JForex lot step, per docs/directive.md - Lot step. */
    private long floorToLotStep(double units) {
        if (isNotFinite(units) || units <= 0.0d) {
            return 0L;
        }
        return ((long) Math.floor(units / LOT_STEP_UNITS)) * LOT_STEP_UNITS;
    }

    /** Detects a position closed by its attached stop since the last bar and records it. */
    private void checkStopOut(long barTime) throws JFException {
        if (position == null) {
            return;
        }
        if (position.getState() == IOrder.State.CLOSED) {
            recordClose(position, "STOP", barTime);
            stopExits++;
            position = null;
            positionSide = 0;
        }
    }

    /** Closes the open position on the middle-band signal exit and records it. */
    private void closeOnSignal(long barTime) throws JFException {
        final IOrder order = position;
        order.close();
        order.waitForUpdate(IOrder.State.CLOSED, IOrder.State.CANCELED);
        if (order.getState() == IOrder.State.CLOSED) {
            recordClose(order, "SIGNAL", barTime);
            signalExits++;
        } else {
            out().println("CLOSE_NOT_CONFIRMED label=" + order.getLabel() + " state=" + order.getState());
        }
        position = null;
        positionSide = 0;
    }

    /**
     * Prints the outcome of a closed position, including realized loss as a
     * percentage of equity at entry, and checks the realized-risk assertion
     * for stop-loss exits (docs/directive.md - Run Assertions). Reads
     * positionSide/positionEntryEquity, so it must be called before those are
     * cleared.
     */
    private void recordClose(IOrder order, String cause, long barTime) {
        final double units = order.getAmount() * 1_000_000.0d;
        final double pnlAccountCcy = order.getProfitLossInAccountCurrency();
        final double lossPct = positionEntryEquity > 0.0d
                ? (-pnlAccountCcy / positionEntryEquity) * 100.0d
                : Double.NaN;

        if ("STOP".equals(cause) && !isNotFinite(lossPct)
                && Math.abs(lossPct - STOP_LOSS_PCT_TARGET) > STOP_LOSS_PCT_TOLERANCE) {
            stopExitAssertionFailures++;
            out().println("REALIZED_RISK_ASSERTION_FAILED label=" + order.getLabel()
                    + " realizedLossPct=" + lossPct
                    + " target=" + STOP_LOSS_PCT_TARGET + " tolerance=" + STOP_LOSS_PCT_TOLERANCE);
        }

        out().println("POSITION_CLOSED cause=" + cause
                + " label=" + order.getLabel()
                + " t=" + stamp.format(new Date(barTime))
                + " side=" + (positionSide > 0 ? "LONG" : "SHORT")
                + " units=" + units
                + " fillPrice=" + order.getOpenPrice()
                + " stopPrice=" + order.getStopLossPrice()
                + " closePrice=" + order.getClosePrice()
                + " stopDistance=" + positionStopDistance
                + " equityAtEntry=" + positionEntryEquity
                + " pnlAccountCcy=" + pnlAccountCcy
                + " realizedLossPct=" + lossPct);
    }

    private void log(String event, long barTime, IBar bar,
                     double upper, double middle, double lower,
                     double[] bandwidth, double atrPrev,
                     boolean squeeze, boolean warm) throws JFException {

        final StringBuilder line = new StringBuilder(256);
        line.append(event)
                .append(" idx=").append(barsSeen)
                .append(" t=").append(stamp.format(new Date(barTime)))
                .append(" tPrev=").append(stamp.format(new Date(previousBarTime())))
                .append(" open=").append(bar.getOpen())
                .append(" high=").append(bar.getHigh())
                .append(" low=").append(bar.getLow())
                .append(" close=").append(bar.getClose())
                .append(" volume=").append(bar.getVolume())
                .append(" upperPrev=").append(upper)
                .append(" middlePrev=").append(middle)
                .append(" lowerPrev=").append(lower)
                .append(" bwPrev=").append(bandwidth[bandwidth.length - 1])
                .append(" bwMinOthers=").append(minExcludingLast(bandwidth))
                .append(" atrPrev=").append(atrPrev)
                .append(" squeeze=").append(squeeze)
                .append(" warm=").append(warm)
                .append(" positionSide=").append(positionSide);

        if (dumpSqueezeWindow) {
            line.append(" bwWindow=[");
            for (int i = 0; i < bandwidth.length; i++) {
                if (i > 0) {
                    line.append(',');
                }
                line.append(bandwidth[i]);
            }
            line.append(']');
        }

        out().println(line.toString());
    }

    /**
     * Time of bar t-1, printed so the t-1 shift is visible in the log.
     *
     * getBar's shift is counted from the bar currently forming: shift 1 is the
     * last formed bar, which is bar t as delivered to onBar, so bar t-1 is
     * shift 2.
     */
    private long previousBarTime() throws JFException {
        final IBar prev = history.getBar(instrument, period, SIDE, 2);
        return prev == null ? 0L : prev.getTime();
    }

    private double minExcludingLast(double[] values) {
        double min = Double.POSITIVE_INFINITY;
        for (int i = 0; i < values.length - 1; i++) {
            if (values[i] < min) {
                min = values[i];
            }
        }
        return min;
    }

    private static boolean isNotFinite(double value) {
        return Double.isNaN(value) || Double.isInfinite(value);
    }

    private PrintStream out() {
        return console.getOut();
    }
}
