import java.io.PrintStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.TimeZone;

import com.dukascopy.api.Configurable;
import com.dukascopy.api.Filter;
import com.dukascopy.api.IAccount;
import com.dukascopy.api.IBar;
import com.dukascopy.api.IConsole;
import com.dukascopy.api.IContext;
import com.dukascopy.api.IDataService;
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
 * Bollinger squeeze-breakout host with Turtle position management, for JForex.
 *
 * openspec/changes/bb-breakout-turtles-jforex, Stage 1 plus Stage 2 steps A-C
 * (tasks 2.1-2.5): the host signal, the Turtle arithmetic with its start-up
 * self-checks, the run header, the daily N fetch with its lookahead check,
 * sizing, one-Unit positions - a market entry with a server-side stop at
 * fill -/+ 2N, the leverage cap, and exits by host EXIT or by the stop - and
 * the yearly drawdown anchor (task 2.3), and in FULL the pyramid: up to 4
 * Units, each added when price moves N/2 beyond the last actual fill, with the
 * common stop moved to the newest fill -/+ 2N on every add (tasks 2.4-2.5). An entry or exit due while
 * the market is closed (a Friday bar that closes after the weekly close) is
 * deferred to the first tick after the reopen.
 *
 * The signal rules are fixed by docs/directive.md and are ported unchanged
 * from strategies/bb-breakout-benchmark-jforex (TSR-3), minus ATR. Position
 * management is fixed by docs/turtle-position-sizing-spec.md rev. 6. Nothing
 * here reinterprets either document.
 *
 * The host and the module meet at one point only: signal(), which returns a
 * Signal and never touches orders. Every indicator value it uses belongs to
 * bar t-1, and only the open and close of bar t itself are current. That
 * shift is resolved once, where the bands are fetched.
 */
public class BbTurtleBreakoutCrypto implements IStrategy {

    public enum Mode { FIXED, UNITS_ONLY, FULL }

    /* Host exit rule (specs/squeeze-breakout-signal - Exit signals). */
    public enum ExitMode { MIDDLE_BAND, FIRST_CLOSE_INSIDE }

    private enum Signal { ENTER_LONG, ENTER_SHORT, EXIT, NONE }

    /* Reasons an entry or add is rejected. See specs/run-diagnostics - Skip log. */
    private enum SkipReason { WARMUP_HOST, WARMUP_DAILY, U_ZERO, LEVERAGE }

    @Configurable("Instrument")
    public Instrument instrument = Instrument.EURUSD;

    @Configurable("Period")
    public Period period = Period.ONE_HOUR;

    @Configurable("mode")
    public Mode mode = Mode.FULL;

    @Configurable("exitMode")
    public ExitMode exitMode = ExitMode.MIDDLE_BAND;

    @Configurable("regimeFilter")
    public boolean regimeFilter = false;

    @Configurable("riskPerN")
    public double riskPerN = 0.01;

    @Configurable("fixedUnits (FIXED mode only)")
    public long fixedUnits = 0L;

    @Configurable("Starting equity (account currency) used for sizing")
    public double startingEquity = 50_000.0d;

    @Configurable("stopNTest: stop distance in N (TEST ONLY; 2.0 is the specified stop)")
    public double stopNTest = STOP_N;

    @Configurable("Trace every evaluated bar, not just signal bars")
    public boolean traceEveryBar = false;

    @Configurable("Dump the squeeze window on signal bars")
    public boolean dumpSqueezeWindow = false;

    @Configurable("Dump the merged daily window behind N on each entry")
    public boolean dumpDailyWindow = false;

    private static final String STRATEGY_NAME = "BbTurtleBreakoutCrypto";

    /* Host model parameters. See docs/directive.md - Indicators, Warm-up. */
    private static final int BB_PERIOD = 20;
    private static final double BB_DEV = 2.0;
    private static final int SQUEEZE_WINDOW = 20;
    private static final int WARMUP_BARS = 120;
    private static final OfferSide SIDE = OfferSide.BID;
    /*
     * Instrument profile (specs/instrument-profile; add-crypto-regime-holdout design.md D1).
     * Instruments that trade every day; every other instrument is 5-day (FX) and keeps the
     * FX strategy's weekend filter, Sunday merge and 1,000-unit step.
     */
    static final java.util.Set<Instrument> SEVEN_DAY = java.util.Set.of(Instrument.BTCUSD, Instrument.ETHUSD);
    /* Order amounts are in millions of units for every instrument (IEngine.submitOrder). */
    static final double AMOUNT_UNIT = 1_000_000.0d;
    /*
     * The JForex tester's largest crypto order: "Order amount ... can't be more than maximum
     * allowed: 0.10000000" (millions), i.e. 100,000 coins (task 3.2). 7DAY Units are capped
     * here; P&L in N per position does not depend on the Unit size (design D2).
     */
    static final double SEVEN_DAY_MAX_UNITS = 100_000.0d;

    /* Frozen Turtle parameters. See docs/turtle-position-sizing-spec.md - Section 9. */
    static final int N_PERIOD = 20;
    static final int N_WINDOW_DAYS = 150;
    /*
     * Daily candles for N. Filter.WEEKENDS removes only the flat Saturday
     * bar; plain DAILY keeps the ~3h Sunday session (21:00-24:00 GMT) as its
     * own bar, whose small TR biases N down. TurtleMath.mergeSundays folds
     * that session into Monday, so the window holds 150 full trading days.
     * Period.DAILY_SUNDAY_IN_MONDAY would do the same, but it is deprecated
     * and equals() DAILY, so the platform may silently ignore it.
     */
    private static final Period N_DAILY = Period.DAILY;
    /* Raw bars fetched so ~1 Sunday in 6 plus the trimmed ends still leave 150. */
    static final int N_FETCH_DAYS = N_WINDOW_DAYS + N_WINDOW_DAYS / 4 + 5;
    static final double ADD_STEP_N = 0.5;
    static final double STOP_N = 2.0;
    /* Resubmissions of a rejected entry or close, each on the next tradable tick, before giving up. */
    static final int MAX_ORDER_RETRIES = 3;
    /* Below this many closed positions the run summary carries flag=INSUFFICIENT_DATA (spec - Aggregate diagnostics). */
    static final int MIN_POSITIONS = 30;
    static final int MAX_UNITS = 4;
    static final double DD_STEP = 0.10;
    static final double DD_CUT = 0.20;
    static final double MAX_LEVERAGE = 20.0;
    static final long LOT_STEP_UNITS = 1000L;
    /* Below this, a fractional-step size count within 1e-9 of the next integer counts as it (D2). */
    static final double STEP_EPSILON = 1e-9;

    /* Regime filter, frozen in add-regime-filter-holdout design.md D1-D2; not tuned on holdout data. */
    static final int VOL_WINDOW = 500;
    static final double VOL_THRESHOLD = 2.0 / 3.0;
    static final int ATR_PERIOD = 14;
    static final int DAILY_SMA = 50;
    /* Enough raw daily bars for 50 after Sunday merging (about 10 Sundays). */
    static final int DAILY_RAW_BARS = 80;

    /* bbands returns its outputs in the order Upper, Middle, Lower. */
    private static final int UPPER = 0;
    private static final int MIDDLE = 1;
    private static final int LOWER = 2;

    /* Bars fetched per evaluation: t-20 .. t inclusive. */
    private static final int WINDOW_BARS = SQUEEZE_WINDOW + 1;
    /* Index of bar t-1 within that window. */
    private static final int PREV = WINDOW_BARS - 2;

    private IContext context;
    private IConsole console;
    private IIndicators indicators;
    private IHistory history;
    private IAccount account;
    private IEngine engine;
    private IDataService dataService;

    /* Set when onStart rejects the run; every callback returns immediately afterwards. */
    private boolean halted;

    private long barsSeen;
    private long squeezeBars;
    private long longSignals;
    private long shortSignals;
    private long entriesSubmitted;
    private long entriesFilled;
    private long addsSubmitted;
    private long addsFilled;
    private long addsRejected;
    private long addLatches;
    private long stopMoves;
    private long fullPyramids;
    private long ordersRejected;
    private long ordersDeferred;
    private long orderRetries;
    private long fillMismatches;
    private long stopSetRejected;
    private long positionsClosed;
    private long stopExits;
    private long hostExits;
    private long otherExits;
    private long lookaheadViolations;
    private long unitsCapped;
    private long regimeEvaluated;
    private long regimeRejected;
    private long regimeUnavailable;
    private final long[] skips = new long[SkipReason.values().length];
    /* Tester deposit at start; the strategy's equity is startingEquity plus the account's change since then. */
    private double accountStartEquity;
    /*
     * The headless tester (ITesterClient) reports 0 equity in onStart and fills
     * the account in later; the GUI tester has it at onStart. Until it is
     * known, the deposit capture and its check wait for the first host bar.
     */
    private boolean accountPending;
    private double anchorEquity;
    /* GMT calendar year of the bar that last set the anchor; 0 until the first eligible host bar. */
    private int anchorYear;
    private long anchorResets;
    private long firstBarTime;
    private long lastBarTime;

    /*
     * Precedence (design.md - Precedence enforced with a pending-close flag and
     * a new-bar guard): processedBarEnd is the close time of the last host bar
     * onBar has handled, weekend bars included. A tick at or past
     * processedBarEnd + one period closes a host bar onBar has not seen yet, so
     * no add may fire on it. classifiedEnd marks the bar close whose callback
     * order has been counted, so each bar close is counted once.
     */
    private long processedBarEnd;
    private long classifiedEnd;
    private long onBarFirst;
    private long onTickFirst;
    private int callbackOrderLogged;
    private long addsBlockedNewBar;

    /* Stage 3 diagnostics (specs/run-diagnostics): one record per closed position, R0's matched-size inputs, the equity curve's drawdown, and cost totals. */
    private final List<ClosedPosition> closedPositions = new java.util.ArrayList<>();
    private final List<Double> matchedUnits = new java.util.ArrayList<>();
    /* The instrument profile, set in onStart by resolveProfile (D1, D3). */
    private boolean sevenDay;
    private Filter filter = Filter.WEEKENDS;
    private double amountStep = LOT_STEP_UNITS;
    private double minAmount = LOT_STEP_UNITS;
    /* The platform's reported increment, logged for 7DAY only; not in the minimum's unit, so not used (D1). */
    private double platformIncrement = Double.NaN;
    private final List<Double> matchedDv = new java.util.ArrayList<>();
    private double peakEquity;
    private double maxDrawdown;
    private double maxDrawdownPct;
    private long entriesAbandoned;
    private double commissionTotal;
    private double spreadCostEst;

    /*
     * +1 long, -1 short, 0 flat. Set when the entry order is submitted, so a
     * signal on the bars before the fill is already treated as positioned,
     * and cleared when the last Unit has closed.
     */
    private int positionSide;

    /* The open position, from entry submission until its last Unit closes; null when flat. */
    private Position position;
    private long positionSeq;

    /* Resolved from the first indicator response; see normaliseBands. */
    private Boolean outputMajorLayout;

    private final SimpleDateFormat stamp = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss");

    public BbTurtleBreakoutCrypto() {
        stamp.setTimeZone(TimeZone.getTimeZone("GMT"));
    }

    @Override
    public void onStart(IContext context) throws JFException {
        this.context = context;
        console = context.getConsole();
        indicators = context.getIndicators();
        history = context.getHistory();
        account = context.getAccount();
        engine = context.getEngine();
        dataService = context.getDataService();

        halted = false;
        barsSeen = 0;
        squeezeBars = 0;
        longSignals = 0;
        shortSignals = 0;
        entriesSubmitted = 0;
        entriesFilled = 0;
        addsSubmitted = 0;
        addsFilled = 0;
        addsRejected = 0;
        addLatches = 0;
        stopMoves = 0;
        fullPyramids = 0;
        ordersRejected = 0;
        ordersDeferred = 0;
        orderRetries = 0;
        fillMismatches = 0;
        stopSetRejected = 0;
        positionsClosed = 0;
        stopExits = 0;
        hostExits = 0;
        otherExits = 0;
        lookaheadViolations = 0;
        unitsCapped = 0;
        regimeEvaluated = 0;
        regimeRejected = 0;
        regimeUnavailable = 0;
        anchorYear = 0;
        anchorResets = 0;
        java.util.Arrays.fill(skips, 0L);
        firstBarTime = 0L;
        lastBarTime = 0L;
        processedBarEnd = 0L;
        classifiedEnd = 0L;
        onBarFirst = 0;
        onTickFirst = 0;
        callbackOrderLogged = 0;
        addsBlockedNewBar = 0;
        closedPositions.clear();
        matchedUnits.clear();
        matchedDv.clear();
        peakEquity = Double.NaN;
        maxDrawdown = 0.0d;
        maxDrawdownPct = 0.0d;
        entriesAbandoned = 0;
        commissionTotal = 0.0d;
        spreadCostEst = 0.0d;
        positionSide = 0;
        position = null;
        positionSeq = 0;
        outputMajorLayout = null;

        accountStartEquity = account.getEquity();
        accountPending = !(accountStartEquity > 0.0d);

        /*
         * Placeholder until the first eligible host bar sets the anchor from
         * equity (updateAnchor); with the run flat at the start, both are the
         * starting equity.
         */
        anchorEquity = startingEquity;

        /*
         * The run header comes first, before validation, so that even a
         * rejected run records the settings it was rejected for. With 60
         * manual runs this line is the only link between a result and its
         * settings (docs/turtle-position-sizing-spec.md - Section 9, Run header).
         */
        out().println("RUN_HEADER"
                + " strategy=" + STRATEGY_NAME
                + " mode=" + mode
                + " riskPerN=" + riskPerN
                + " fixedUnits=" + fixedUnits
                + " exitMode=" + exitMode
                + " regimeFilter=" + regimeFilter
                + " instrument=" + instrument
                + " period=" + period
                + " accountCurrency=" + account.getAccountCurrency().getCurrencyCode()
                + " startingEquity=" + startingEquity
                + " accountEquity=" + accountStartEquity
                + testMarker());
        final String profileProblem = resolveProfile();
        out().println("RUN_PARAMS"
                + " bb=" + BB_PERIOD + "/" + BB_DEV + "/SMA"
                + " squeezeWindow=" + SQUEEZE_WINDOW
                + " warmupHostBars=" + WARMUP_BARS
                + " side=" + SIDE
                + " filter=" + filter
                + " nPeriod=" + N_PERIOD
                + " nWindowDays=" + N_WINDOW_DAYS
                + " addStepN=" + ADD_STEP_N
                + " stopN=" + stopNTest
                + " maxUnits=" + MAX_UNITS
                + " ddStep=" + DD_STEP
                + " ddCut=" + DD_CUT
                + " maxLeverage=" + MAX_LEVERAGE
                + " lotStepUnits=" + LOT_STEP_UNITS
                + " volWindow=" + VOL_WINDOW
                + " volThreshold=" + String.format(java.util.Locale.ROOT, "%.4f", VOL_THRESHOLD)
                + " dailySma=" + DAILY_SMA
                + " atrPeriod=" + ATR_PERIOD
                + " calendar=" + (sevenDay ? "7DAY" : "5DAY")
                + " amountStep=" + fmtUnits(amountStep)
                + " minAmount=" + fmtUnits(minAmount)
                + " amountUnit=" + fmtUnits(AMOUNT_UNIT)
                + (sevenDay ? " platformIncrement=" + platformIncrement + " maxUnits=" + fmtUnits(SEVEN_DAY_MAX_UNITS) : ""));
        if (profileProblem != null) {
            abort("RUN_ABORT instrument profile: " + profileProblem);
            return;
        }

        final String invalid = validateParameters();
        if (invalid != null) {
            abort("RUN_ABORT invalid parameter: " + invalid);
            return;
        }

        final String failed = TurtleMath.selfCheck();
        if (failed != null) {
            abort("SELF_CHECK_FAILED " + failed);
            return;
        }
        out().println("SELF_CHECK passed checks=" + TurtleMath.SELF_CHECK_NAMES);
    }

    @Override
    public void onBar(Instrument barInstrument, Period barPeriod, IBar askBar, IBar bidBar)
            throws JFException {

        if (halted || !instrument.equals(barInstrument) || !period.equals(barPeriod)) {
            return;
        }
        if (accountPending && !resolveAccount(bidBar.getTime())) {
            return;
        }
        processedBarEnd = bidBar.getTime() + period.getInterval();

        /*
         * Filter.WEEKENDS excludes closed-market bars from every INDICATOR
         * window, but onBar still fires once per period through a closed
         * market with a synthetic zero-range, zero-volume bar. Left uncounted,
         * those bars would open the 120-bar warm-up gate on bars the
         * indicators never saw. Confirmed in TSR-3 - see its design.md.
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

        updateAnchor(barTime);
        trackEquity();

        final Signal s = signal(bidBar);
        if (s == Signal.EXIT) {
            closeOnHostExit(barTime);
            return;
        }
        if (s != Signal.ENTER_LONG && s != Signal.ENTER_SHORT) {
            return;
        }

        if (barsSeen < WARMUP_BARS) {
            skip(SkipReason.WARMUP_HOST, barTime, "idx=" + barsSeen + " side=" + s);
            return;
        }

        final int dir = s == Signal.ENTER_LONG ? 1 : -1;
        if (!regimeGate(dir, bidBar)) {
            return;
        }
        onEntrySignal(dir, bidBar);
    }

    @Override
    public void onStop() throws JFException {
        if (position != null) {
            double unrealized = 0.0d;
            for (IOrder unit : position.units) {
                if (unit.getState() == IOrder.State.FILLED) {
                    unrealized += unit.getProfitLossInAccountCurrency();
                }
            }
            out().println("OPEN_AT_END pos=" + position.id
                    + " side=" + (position.dir > 0 ? "LONG" : "SHORT")
                    + " unitsOpen=" + position.openUnits
                    + " pLast=" + position.pLast
                    + " nextAdd=" + position.nextAdd
                    + " stop=" + position.stop
                    + " unrealizedPnl=" + unrealized);
        }
        if (!halted) {
            reportDiagnostics();
        }
        out().println("RUN_SUMMARY"
                + " strategy=" + STRATEGY_NAME
                + " mode=" + mode
                + " riskPerN=" + riskPerN
                + " fixedUnits=" + fixedUnits
                + " exitMode=" + exitMode
                + " regimeFilter=" + regimeFilter
                + " instrument=" + instrument
                + " period=" + period
                + " accountCurrency=" + account.getAccountCurrency().getCurrencyCode()
                + " startingEquity=" + startingEquity
                + " endingEquity=" + equity()
                + " rangeStart=" + (firstBarTime == 0L ? "n/a" : stamp.format(new Date(firstBarTime)))
                + " rangeEnd=" + (lastBarTime == 0L ? "n/a" : stamp.format(new Date(lastBarTime)))
                + " barsEvaluated=" + barsSeen
                + " squeezeBars=" + squeezeBars
                + " longSignals=" + longSignals
                + " shortSignals=" + shortSignals
                + " entriesSubmitted=" + entriesSubmitted
                + " entriesFilled=" + entriesFilled
                + " addsSubmitted=" + addsSubmitted
                + " addsFilled=" + addsFilled
                + " addsRejected=" + addsRejected
                + " addLatches=" + addLatches
                + " stopMoves=" + stopMoves
                + " fullPyramids=" + fullPyramids
                + " addsBlockedNewBar=" + addsBlockedNewBar
                + " callbackOnBarFirst=" + onBarFirst
                + " callbackOnTickFirst=" + onTickFirst
                + " ordersRejected=" + ordersRejected
                + " ordersDeferred=" + ordersDeferred
                + " orderRetries=" + orderRetries
                + " fillMismatches=" + fillMismatches
                + " stopSetRejected=" + stopSetRejected
                + " positionsClosed=" + positionsClosed
                + " stopExits=" + stopExits
                + " hostExits=" + hostExits
                + " otherExits=" + otherExits
                + " openAtEnd=" + (position == null ? 0 : 1)
                + " skipWarmupHost=" + skips[SkipReason.WARMUP_HOST.ordinal()]
                + " skipWarmupDaily=" + skips[SkipReason.WARMUP_DAILY.ordinal()]
                + " skipUZero=" + skips[SkipReason.U_ZERO.ordinal()]
                + " skipLeverage=" + skips[SkipReason.LEVERAGE.ordinal()]
                + " lookaheadViolations=" + lookaheadViolations
                + (sevenDay ? " unitsCapped=" + unitsCapped : "")
                + " regimeEvaluated=" + regimeEvaluated
                + " regimeRejected=" + regimeRejected
                + " regimeUnavailable=" + regimeUnavailable
                + " anchorResets=" + anchorResets
                + " anchor=" + anchorEquity
                + " bandsLayout=" + (outputMajorLayout == null
                        ? "unresolved"
                        : (outputMajorLayout.booleanValue() ? "output-major" : "bar-major"))
                + testMarker());
    }

    @Override
    public void onTick(Instrument tickInstrument, ITick tick) throws JFException {
        if (halted || !instrument.equals(tickInstrument)) {
            return;
        }
        final long now = tick.getTime();
        classifyCallbackOrder(now);
        if (position == null) {
            return;
        }
        final Position p = position;
        if (p.submitPending || p.closePending) {
            if (dataService.isOfflineTime(now, instrument)) {
                return;
            }
            if (p.submitPending) {
                p.submitPending = false;
                sendEntryOrder(p, now);
            } else {
                p.closePending = false;
                sendCloses(p, now);
            }
            return;
        }
        if (mode == Mode.FULL) {
            checkAdd(p, tick);
        }
    }

    /**
     * Counts, once per host bar close, which callback saw it first (task 2.6).
     * The first tick at or past processedBarEnd + one period arrives before
     * onBar has handled the bar that tick closes: onTick first. The first tick
     * at or past processedBarEnd, with that bar already handled: onBar first.
     * The first few are logged as CALLBACK_ORDER lines; RUN_SUMMARY has the
     * totals.
     */
    private void classifyCallbackOrder(long now) {
        if (processedBarEnd == 0L) {
            return;
        }
        final long nextEnd = processedBarEnd + period.getInterval();
        final String first;
        final long barEnd;
        if (now >= nextEnd && classifiedEnd != nextEnd) {
            onTickFirst++;
            classifiedEnd = nextEnd;
            first = "ONTICK";
            barEnd = nextEnd;
        } else if (now >= processedBarEnd && now < nextEnd && classifiedEnd != processedBarEnd) {
            onBarFirst++;
            classifiedEnd = processedBarEnd;
            first = "ONBAR";
            barEnd = processedBarEnd;
        } else {
            return;
        }
        if (callbackOrderLogged < 3) {
            callbackOrderLogged++;
            out().println("CALLBACK_ORDER first=" + first
                    + " barClose=" + stamp.format(new Date(barEnd))
                    + " tick=" + stamp.format(new Date(now)));
        }
    }

    /**
     * Pyramiding (specs/turtle-position-management - Pyramiding), FULL only.
     * An add triggers on the first tick at which the ask (long) reaches
     * P_last + N/2, or the bid (short) reaches P_last - N/2, while fewer than 4
     * Units are open, no add is in flight and no close is pending. It is a
     * market order of the position's frozen U. An add refused by the leverage
     * cap is logged once and latches its level: the level re-arms only after
     * price has moved back through it, and the next level stays measured from
     * the same P_last.
     */
    private void checkAdd(Position p, ITick tick) throws JFException {
        /* stoppedOut: a multi-Unit stop-out closes Unit by Unit; no add between those closes. */
        if (p.closing || p.stoppedOut || p.addInFlight || p.openUnits == 0
                || !TurtleMath.canAddUnit(p.unitsFilled)) {
            return;
        }
        final double price = p.dir > 0 ? tick.getAsk() : tick.getBid();
        final boolean reached = p.dir > 0 ? price >= p.nextAdd : price <= p.nextAdd;

        /*
         * New-bar guard (spec - Event precedence): this tick closes a host bar
         * onBar has not handled yet, and that bar may produce EXIT. No add on it.
         */
        if (tick.getTime() >= processedBarEnd + period.getInterval()) {
            if (reached && !p.addLatched) {
                addsBlockedNewBar++;
                out().println("ADD_BLOCKED pos=" + p.id + " reason=NEW_BAR level=" + p.nextAdd
                        + " t=" + stamp.format(new Date(tick.getTime())) + " price=" + price);
            }
            return;
        }
        if (!reached) {
            if (p.addLatched) {
                p.addLatched = false;
                out().println("ADD_REARMED pos=" + p.id + " level=" + p.nextAdd
                        + " t=" + stamp.format(new Date(tick.getTime())) + " price=" + price);
            }
            return;
        }
        if (p.addLatched) {
            return;
        }
        final double equity = equity();
        final double openNotional = usdNotional(p.openUnits * p.unitSize, price);
        final double notional = usdNotional(p.unitSize, price);
        if (!TurtleMath.leverageOk(openNotional, notional, equity)) {
            p.addLatched = true;
            addLatches++;
            skip(SkipReason.LEVERAGE, tick.getTime(), "pos=" + p.id + " add=" + (p.unitsFilled + 1)
                    + " level=" + p.nextAdd + " price=" + price + " open=" + openNotional
                    + " candidate=" + notional + " cap=" + MAX_LEVERAGE * equity);
            return;
        }
        final int unit = p.unitsFilled + 1;
        final String label = p.unitLabel(unit) + (p.addRejects > 0 ? "_r" + p.addRejects : "");
        final IEngine.OrderCommand command = p.dir > 0 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
        final IOrder order = engine.submitOrder(label, instrument, command, p.unitSize / AMOUNT_UNIT);
        p.units.add(order);
        p.unitIndex.put(label, unit);
        p.spreadAtSend[unit] = tick.getAsk() - tick.getBid();
        p.addInFlight = true;
        p.addTrigger = p.nextAdd;
        addsSubmitted++;
        out().println("ADD_SUBMITTED pos=" + p.id + " label=" + label
                + " unit=" + unit
                + " t=" + stamp.format(new Date(tick.getTime()))
                + " level=" + p.nextAdd
                + " price=" + price
                + " pLast=" + p.pLast
                + " units=" + fmtUnits(p.unitSize)
                + " openNotional=" + openNotional
                + " equity=" + equity);
    }

    @Override
    public void onMessage(IMessage message) throws JFException {
        if (halted || position == null) {
            return;
        }
        final IOrder order = message.getOrder();
        if (order == null || !position.owns(order)) {
            return;
        }

        switch (message.getType()) {
            case ORDER_FILL_OK:
                onUnitFilled(position, order);
                break;
            case ORDER_SUBMIT_REJECTED:
            case ORDER_FILL_REJECTED:
                onUnitRejected(position, order, message);
                break;
            case ORDER_CHANGED_OK:
                if (message.getReasons().contains(IMessage.Reason.ORDER_CHANGED_SL)) {
                    out().println("STOP_SET pos=" + position.id + " label=" + order.getLabel()
                            + " stop=" + order.getStopLossPrice());
                }
                break;
            case ORDER_CHANGED_REJECTED:
                stopSetRejected++;
                out().println("STOP_REJECTED pos=" + position.id + " label=" + order.getLabel()
                        + " requested=" + position.stop + " reason=" + message.getContent());
                break;
            case ORDER_CLOSE_OK:
                onUnitClosed(position, order, message);
                break;
            case ORDER_CLOSE_REJECTED:
                onCloseRejected(position, order, message);
                break;
            default:
                break;
        }
    }

    @Override
    public void onAccount(IAccount updatedAccount) throws JFException {
    }

    /**
     * The host signal (specs/squeeze-breakout-signal). Evaluated at the close
     * of bar t; returns ENTER_* only while flat, EXIT only while positioned,
     * and never both on one bar, so a same-bar reversal cannot arise.
     */
    private Signal signal(IBar bidBar) throws JFException {
        final long barTime = bidBar.getTime();

        /*
         * One fetch per evaluation, ending at bar t, then the t-1 shift is
         * applied here and nowhere else. All 20 bandwidth values come from
         * this one call: the platform's rolling standard deviation jitters at
         * ~1e-9 across calls, which could flip a tie (TSR-3 design.md).
         */
        final double[][] bands = normaliseBands(
                indicators.bbands(instrument, period, SIDE,
                        IIndicators.AppliedPrice.CLOSE, BB_PERIOD, BB_DEV, BB_DEV,
                        IIndicators.MaType.SMA, filter, WINDOW_BARS, barTime, 0));

        final double upper = bands[PREV][UPPER];
        final double middle = bands[PREV][MIDDLE];
        final double lower = bands[PREV][LOWER];

        if (isNotFinite(upper) || isNotFinite(middle) || isNotFinite(lower) || middle == 0.0d) {
            return Signal.NONE;
        }

        /* Bandwidth over bars t-20 .. t-1; the last element is bar t-1. */
        final double[] bandwidth = new double[SQUEEZE_WINDOW];
        for (int i = 0; i < SQUEEZE_WINDOW; i++) {
            final double m = bands[i][MIDDLE];
            if (isNotFinite(bands[i][UPPER]) || isNotFinite(bands[i][LOWER])
                    || isNotFinite(m) || m == 0.0d) {
                return Signal.NONE;
            }
            bandwidth[i] = (bands[i][UPPER] - bands[i][LOWER]) / m;
        }

        final boolean squeeze = isSqueeze(bandwidth);
        if (squeeze) {
            squeezeBars++;
        }

        final double open = bidBar.getOpen();
        final double close = bidBar.getClose();

        /* Band cross, tested against the bands at t-1. Both ends are strict. */
        final boolean longEntry = squeeze && open < upper && close > upper;
        final boolean shortEntry = squeeze && open > lower && close < lower;

        if (positionSide != 0) {
            final boolean longExit;
            final boolean shortExit;
            if (exitMode == ExitMode.FIRST_CLOSE_INSIDE) {
                /*
                 * The spec's crossover close[t-1] outside band[t-2] and close[t]
                 * on or inside band[t-1] reduces to the second half while a
                 * position is open, and the latch retries an exit whose close
                 * was abandoned (design.md D1).
                 */
                final boolean exit = TurtleMath.insideExit(positionSide, close,
                        positionSide > 0 ? upper : lower, position.insideExitSeen);
                if (exit) {
                    position.insideExitSeen = true;
                }
                longExit = positionSide > 0 && exit;
                shortExit = positionSide < 0 && exit;
            } else {
                longExit = positionSide > 0 && close < middle;
                shortExit = positionSide < 0 && close > middle;
            }
            /*
             * One position at a time, no reversal: an entry cross while
             * positioned is only logged, and an opposite cross on an EXIT
             * bar produces the exit alone (tasks.md 2.2).
             */
            if (longEntry || shortEntry) {
                out().println("ENTRY_IGNORED t=" + stamp.format(new Date(barTime))
                        + " side=" + (longEntry ? "LONG" : "SHORT")
                        + " positionSide=" + positionSide
                        + " exitThisBar=" + (longExit || shortExit));
            }
            if (longExit || shortExit) {
                log("EXIT", barTime, bidBar, upper, middle, lower, bandwidth, squeeze);
                return Signal.EXIT;
            }
            if (traceEveryBar) {
                log("BAR", barTime, bidBar, upper, middle, lower, bandwidth, squeeze);
            }
            return Signal.NONE;
        }

        if (longEntry) {
            longSignals++;
            log("LONG", barTime, bidBar, upper, middle, lower, bandwidth, squeeze);
            return Signal.ENTER_LONG;
        }
        if (shortEntry) {
            shortSignals++;
            log("SHORT", barTime, bidBar, upper, middle, lower, bandwidth, squeeze);
            return Signal.ENTER_SHORT;
        }
        if (traceEveryBar) {
            log("BAR", barTime, bidBar, upper, middle, lower, bandwidth, squeeze);
        }
        return Signal.NONE;
    }

    /**
     * Regime gate (specs/regime-filter; add-regime-filter-holdout design.md
     * D1-D4). Evaluated on every entry signal that cleared the host warm-up,
     * so only while flat. Logs one REGIME line in both modes and returns
     * whether onEntrySignal may run: always with regimeFilter=false, only on
     * pass with regimeFilter=true. Reads history only; changes no state but
     * the regime counters.
     */
    private boolean regimeGate(int dir, IBar bidBar) throws JFException {
        final long barTime = bidBar.getTime();
        final long signalClose = barTime + period.getInterval();
        final String t = stamp.format(new Date(barTime));
        final String side = dir > 0 ? "LONG" : "SHORT";
        regimeEvaluated++;
        boolean available = true;

        /* D1: rank of ATR14/close over the 500 host bars ending at t, t included. */
        double volPct = Double.NaN;
        final double[] atr = indicators.atr(instrument, period, SIDE, ATR_PERIOD, filter, VOL_WINDOW, barTime, 0);
        final List<IBar> bars = history.getBars(instrument, period, SIDE, filter, VOL_WINDOW, barTime, 0);
        final int barCount = bars == null ? 0 : bars.size();
        final int atrCount = atr == null ? 0 : atr.length;
        if (barCount != VOL_WINDOW || atrCount != VOL_WINDOW || bars.get(barCount - 1).getTime() != barTime) {
            available = regimeUnavailable(t, side, "volWindow", "bars=" + barCount + " atr=" + atrCount
                    + " newest=" + (barCount == 0 ? "n/a" : stamp.format(new Date(bars.get(barCount - 1).getTime()))));
        } else {
            final double[] a = new double[VOL_WINDOW];
            for (int k = 0; k < VOL_WINDOW; k++) {
                a[k] = atr[k] / bars.get(k).getClose();
            }
            boolean finite = true;
            for (double v : a) {
                finite &= !isNotFinite(v);
            }
            if (finite) {
                volPct = TurtleMath.volPct(a);
            } else {
                available = regimeUnavailable(t, side, "nonFinite", "measure=vol");
            }
        }

        /*
         * D2: SMA50 of Sunday-merged daily closes, ending at the last daily bar
         * completed at or before the close of t (not N's boundary, which is the
         * start of t).
         */
        long dailyBarTime = 0L;
        double dailyClose = Double.NaN;
        double dailySma = Double.NaN;
        int trendSign = 0;
        final long dayStart = history.getPreviousBarStart(N_DAILY, signalClose);
        final List<IBar> raw = history.getBars(instrument, N_DAILY, SIDE, filter, DAILY_RAW_BARS, dayStart, 0);
        final int rawCount = raw == null ? 0 : raw.size();
        final long[] rawTime = new long[rawCount];
        final double[] rawHigh = new double[rawCount];
        final double[] rawLow = new double[rawCount];
        final double[] rawClose = new double[rawCount];
        for (int i = 0; i < rawCount; i++) {
            final IBar b = raw.get(i);
            rawTime[i] = b.getTime();
            rawHigh[i] = b.getHigh();
            rawLow[i] = b.getLow();
            rawClose[i] = b.getClose();
        }
        final TurtleMath.DailySeries daily = (sevenDay ? TurtleMath.DailySeries.unmerged(rawTime, rawHigh, rawLow, rawClose)
                : TurtleMath.mergeSundays(rawTime, rawHigh, rawLow, rawClose))
                .last(DAILY_SMA);
        if (daily.size() < DAILY_SMA) {
            available = regimeUnavailable(t, side, "dailyWindow", "dailyBars=" + daily.size());
        } else {
            dailyBarTime = daily.time[daily.size() - 1];
            dailyClose = daily.close[daily.size() - 1];
            double sum = 0.0d;
            for (double c : daily.close) {
                sum += c;
            }
            dailySma = sum / daily.size();
            if (dailyBarTime + N_DAILY.getInterval() > signalClose) {
                available = regimeUnavailable(t, side, "dailyLookahead",
                        "dailyBar=" + stamp.format(new Date(dailyBarTime))
                                + " signalClose=" + stamp.format(new Date(signalClose)));
            } else if (isNotFinite(dailySma) || isNotFinite(dailyClose)) {
                available = regimeUnavailable(t, side, "nonFinite", "measure=trend");
            } else {
                trendSign = TurtleMath.trendSign(daily.close);
            }
        }

        if (!available) {
            regimeUnavailable++;
        }
        /* Each flag reflects its own measure; a missing measure fails only its own flag and pass. */
        final boolean volPass = !Double.isNaN(volPct) && TurtleMath.volPass(volPct);
        final boolean trendPass = trendSign == dir;
        final boolean pass = available && volPass && trendPass;
        final boolean accept = !regimeFilter || pass;
        if (!accept) {
            regimeRejected++;
        }
        out().println("REGIME t=" + t
                + " side=" + side
                + " volPct=" + volPct
                + " dailyBarTime=" + (dailyBarTime == 0L ? "n/a" : stamp.format(new Date(dailyBarTime)))
                + " dailyClose=" + dailyClose
                + " dailySma50=" + dailySma
                + " volPass=" + volPass
                + " trendPass=" + trendPass
                + " pass=" + pass
                + " action=" + (accept ? "ACCEPTED" : "REJECTED"));
        return accept;
    }

    /* Logs one missing regime measure (design.md D4) and returns false, for `available = ...`. */
    private boolean regimeUnavailable(String t, String side, String reason, String detail) {
        out().println("REGIME_UNAVAILABLE t=" + t + " side=" + side + " reason=" + reason + " " + detail);
        return false;
    }

    /**
     * Position management's response to an accepted entry signal. Stage 1
     * computes N, the conversion rate and the would-be size, and logs them;
     * no order is submitted.
     */
    private void onEntrySignal(int dir, IBar bidBar) throws JFException {
        final long barTime = bidBar.getTime();
        final long signalClose = barTime + period.getInterval();

        /*
         * N from the daily bars that end strictly before the host signal bar
         * (docs/turtle-position-sizing-spec.md - Section 4). The previous
         * daily bar start relative to the signal bar's own start is the last
         * daily bar that is certainly complete, whatever the host period.
         */
        final long prevDayStart = history.getPreviousBarStart(N_DAILY, barTime);
        final List<IBar> raw = history.getBars(instrument, N_DAILY, SIDE, filter,
                N_FETCH_DAYS, prevDayStart, 0);
        final int rawCount = raw == null ? 0 : raw.size();
        final long[] rawTime = new long[rawCount];
        final double[] rawHigh = new double[rawCount];
        final double[] rawLow = new double[rawCount];
        final double[] rawClose = new double[rawCount];
        for (int i = 0; i < rawCount; i++) {
            final IBar b = raw.get(i);
            rawTime[i] = b.getTime();
            rawHigh[i] = b.getHigh();
            rawLow[i] = b.getLow();
            rawClose[i] = b.getClose();
        }
        final TurtleMath.DailySeries daily = (sevenDay ? TurtleMath.DailySeries.unmerged(rawTime, rawHigh, rawLow, rawClose)
                : TurtleMath.mergeSundays(rawTime, rawHigh, rawLow, rawClose))
                .last(N_WINDOW_DAYS);

        if (daily.size() < N_WINDOW_DAYS) {
            skip(SkipReason.WARMUP_DAILY, barTime,
                    "dailyBars=" + daily.size() + " required=" + N_WINDOW_DAYS);
            return;
        }

        /*
         * Lookahead assertion (specs/run-diagnostics). Both timestamps are
         * logged on every entry so the platform's daily-candle offset is
         * visible from the first run.
         */
        /* A merged Monday keeps Monday's own start, so every kept bar ends 24h after it. */
        final long lastDailyTime = daily.time[daily.size() - 1];
        final long lastDailyEnd = lastDailyTime + N_DAILY.getInterval();
        final boolean lookaheadOk = lastDailyEnd < signalClose;
        if (!lookaheadOk) {
            lookaheadViolations++;
            out().println("LOOKAHEAD_VIOLATION t=" + stamp.format(new Date(barTime))
                    + " signalClose=" + stamp.format(new Date(signalClose))
                    + " lastDailyEnd=" + stamp.format(new Date(lastDailyEnd)));
        }

        final double n = TurtleMath.wilderN(daily.high, daily.low, daily.close, N_PERIOD);
        if (isNotFinite(n) || n <= 0.0d) {
            throw new JFException("invalid N=" + n + " from " + daily.size() + " daily bars for "
                    + instrument + " at " + stamp.format(new Date(barTime)));
        }

        final double rate = quoteToUsdRate();
        final double dv = n * rate;
        final double equity = equity();
        final int k = TurtleMath.drawdownSteps(equity, anchorEquity);
        final double sizingEquity = mode == Mode.FIXED
                ? equity
                : TurtleMath.sizingEquity(equity, anchorEquity);
        final double sizedUnits = mode == Mode.FIXED
                ? fixedUnits
                : TurtleMath.units(riskPerN, sizingEquity, dv, amountStep);
        final double units = sevenDay ? TurtleMath.capUnits(sizedUnits, SEVEN_DAY_MAX_UNITS) : sizedUnits;
        if (units < sizedUnits) {
            unitsCapped++;
        }

        if (units <= 0.0d) {
            skip(SkipReason.U_ZERO, barTime, "n=" + n + " dv=" + dv + " es=" + sizingEquity);
            return;
        }

        /*
         * Leverage cap (specs/turtle-position-management - Leverage cap): open
         * USD notional after the candidate may not exceed 20x equity. Flat at
         * entry, so the open notional is 0. Priced at the side the order will
         * fill on.
         */
        final ITick tick = history.getLastTick(instrument);
        final double entryPrice = tick == null ? Double.NaN : (dir > 0 ? tick.getAsk() : tick.getBid());
        final double notional = usdNotional(units, entryPrice);
        if (!TurtleMath.leverageOk(0.0d, notional, equity)) {
            skip(SkipReason.LEVERAGE, barTime, "units=" + fmtUnits(units) + " notional=" + notional
                    + " cap=" + MAX_LEVERAGE * equity);
            return;
        }

        out().println("ENTER"
                + " t=" + stamp.format(new Date(barTime))
                + " side=" + (dir > 0 ? "LONG" : "SHORT")
                + " idx=" + barsSeen
                + " signalClose=" + stamp.format(new Date(signalClose))
                + " firstDaily=" + stamp.format(new Date(daily.time[0]))
                + " lastDaily=" + stamp.format(new Date(lastDailyTime))
                + " lastDailyEnd=" + stamp.format(new Date(lastDailyEnd))
                + " dailyBars=" + daily.size()
                + " sundaysMerged=" + daily.sundaysMerged
                + " lookahead=" + (lookaheadOk ? "OK" : "VIOLATION")
                + " n=" + n
                + " rate=" + rate
                + " dv=" + dv
                + " equity=" + equity
                + " anchor=" + anchorEquity
                + " k=" + k
                + " es=" + sizingEquity
                + " units=" + fmtUnits(units)
                + " notional=" + notional
                + " addLevel=" + TurtleMath.addLevel(bidBar.getClose(), dir, n)
                + " stopAtClose=" + TurtleMath.stopPrice(bidBar.getClose(), dir, n, stopNTest)
                + (sevenDay ? " sizedUnits=" + fmtUnits(sizedUnits) + " capped=" + (units < sizedUnits) : ""));

        /*
         * One line per bar of the exact series N was computed from, oldest
         * first, so N can be recomputed by hand (task 1.7). merged marks a
         * Monday bar that carries the Sunday session.
         */
        if (dumpDailyWindow) {
            final String signalStamp = stamp.format(new Date(barTime));
            for (int i = 0; i < daily.size(); i++) {
                out().println("DAILY_WINDOW t=" + signalStamp
                        + " i=" + i
                        + " day=" + stamp.format(new Date(daily.time[i]))
                        + " high=" + daily.high[i]
                        + " low=" + daily.low[i]
                        + " close=" + daily.close[i]
                        + " merged=" + daily.merged[i]);
            }
        }

        submitEntry(dir, n, units, dv, barTime, signalClose, bidBar.getClose(), equity);
    }

    /**
     * Submits the first Unit as a market order at the close of the signal bar
     * (specs/turtle-position-management - Entry execution). It fills at the
     * next available price; the stop is attached in onUnitFilled, from the
     * actual fill. If the market is closed at the signal close, the order is
     * held and sent on the first tick after the reopen (onTick), which is the
     * next available price the rule asks for.
     */
    private void submitEntry(int dir, double n, double units, double dv, long barTime, long signalClose,
                             double signalPrice, double equity) throws JFException {
        final Position p = new Position(++positionSeq, dir, n, units, barTime, signalClose,
                signalPrice, equity);
        p.dv = dv;
        position = p;
        positionSide = dir;
        if (dataService.isOfflineTime(signalClose, instrument)) {
            ordersDeferred++;
            p.submitPending = true;
            out().println("ENTRY_DEFERRED pos=" + p.id + " reason=MARKET_CLOSED"
                    + " signalClose=" + stamp.format(new Date(signalClose)));
            return;
        }
        sendEntryOrder(p, signalClose);
    }

    /* Sends the entry order; a retry after a rejection carries an _rK suffix so the label stays unique. */
    private void sendEntryOrder(Position p, long time) throws JFException {
        final String label = p.unitLabel(1) + (p.entryRetries > 0 ? "_r" + p.entryRetries : "");
        final IEngine.OrderCommand command = p.dir > 0 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
        final ITick sendTick = history.getLastTick(instrument);
        final IOrder order;
        try {
            order = engine.submitOrder(label, instrument, command, p.unitSize / AMOUNT_UNIT);
        } catch (JFException e) {
            /* The platform refused the order outright; handled like a submit rejection. */
            entriesSubmitted++;
            ordersRejected++;
            out().println("ORDER_REJECTED pos=" + p.id + " label=" + label
                    + " type=SUBMIT_EXCEPTION reason=" + e.getMessage());
            onEntryRejected(p);
            return;
        }
        p.units.clear();
        p.units.add(order);
        p.unitIndex.put(label, 1);
        p.spreadAtSend[1] = sendTick == null ? 0.0d : sendTick.getAsk() - sendTick.getBid();
        entriesSubmitted++;
        out().println("ORDER_SUBMITTED pos=" + p.id + " label=" + label
                + " side=" + (p.dir > 0 ? "LONG" : "SHORT")
                + " units=" + fmtUnits(p.unitSize)
                + " t=" + stamp.format(new Date(p.signalTime))
                + " sent=" + stamp.format(new Date(time)));
    }

    /**
     * A Unit's fill: records the actual fill price and attaches the stop at
     * fill -/+ 2N, rounded to pipScale + 1 decimals (design.md - Units are
     * separate orders). The fill is expected in the bar after the signal bar;
     * fillBar says where it landed (LATER is normal across a weekend).
     */
    private void onUnitFilled(Position p, IOrder order) throws JFException {
        if (!p.isEntry(order)) {
            onAddFilled(p, order);
            return;
        }
        entriesFilled++;
        p.openUnits++;
        p.unitsFilled++;

        final double requested = order.getRequestedAmount();
        final double filled = order.getAmount();
        /* FX keeps its absolute tolerance; 7DAY amounts are tiny in millions, so relative (D2). */
        if (Math.abs(filled - requested) > (sevenDay ? 1e-6 * requested : 1e-9)) {
            fillMismatches++;
            out().println("ORDER_FILL_MISMATCH pos=" + p.id + " label=" + order.getLabel()
                    + " requested=" + requested + " filled=" + filled);
        }

        final double fill = order.getOpenPrice();
        final double stop = TurtleMath.roundPrice(TurtleMath.stopPrice(fill, p.dir, p.n, stopNTest),
                instrument.getPipScale() + 1);
        p.pLast = fill;
        p.stop = stop;
        p.fill1 = fill;
        p.nextAdd = TurtleMath.addLevel(fill, p.dir, p.n);
        order.setStopLossPrice(stop);
        spreadCostEst += p.spreadAtSend[1] * p.unitSize * quoteToUsdRate();
        matchedUnits.add(p.unitSize);
        matchedDv.add(p.dv);
        final double fillEquity = equity();
        final int fillK = TurtleMath.drawdownSteps(fillEquity, anchorEquity);
        final double fillEs = mode == Mode.FIXED ? fillEquity : TurtleMath.sizingEquity(fillEquity, anchorEquity);

        final long fillTime = order.getFillTime();
        final String fillBar = fillTime < p.signalClose ? "BEFORE"
                : fillTime < p.signalClose + period.getInterval() ? "NEXT" : "LATER";
        out().println("FILL pos=" + p.id + " label=" + order.getLabel()
                + " instrument=" + instrument
                + " unit=" + p.openUnits
                + " side=" + (p.dir > 0 ? "LONG" : "SHORT")
                + " t=" + stamp.format(new Date(fillTime))
                + " signalBar=" + stamp.format(new Date(p.signalTime))
                + " fillBar=" + fillBar
                + " units=" + fmtUnits(filledUnits(filled))
                + " signalPrice=" + p.signalPrice
                + " trigger=" + p.signalPrice
                + " fill=" + fill
                + " slippage=" + p.dir * (fill - p.signalPrice)
                + " n=" + p.n
                + " stop=" + stop
                + " stopDistance=" + Math.abs(fill - stop)
                + " nextAdd=" + (mode == Mode.FULL ? String.valueOf(p.nextAdd) : "n/a")
                + " u=" + fmtUnits(p.unitSize)
                + " stopAfter=" + stop
                + " es=" + fillEs
                + " k=" + fillK
                + " equity=" + fillEquity);

        /* A host EXIT that arrived before this fill closed only the filled Units; close this one too. */
        if (p.closing) {
            order.close();
        }
    }

    /**
     * An add's fill - the ratchet (specs/turtle-position-management - Common
     * ratcheting stop; design.md - Units are separate orders): the actual fill
     * becomes P_last, the next add level is P_last -/+ N/2, and the common stop
     * P_last -/+ 2N is set on every open Unit. The stop never moves away from
     * the position; a new level that would (an add filled on the wrong side of
     * P_last) keeps the old stop.
     */
    private void onAddFilled(Position p, IOrder order) throws JFException {
        p.addInFlight = false;
        p.openUnits++;
        p.unitsFilled++;
        p.addLatched = false;
        addsFilled++;

        final double fill = order.getOpenPrice();
        final double previousStop = p.stop;
        final double computed = TurtleMath.roundPrice(TurtleMath.stopPrice(fill, p.dir, p.n, stopNTest),
                instrument.getPipScale() + 1);
        final boolean away = p.dir > 0 ? computed < previousStop : computed > previousStop;
        final double stop = away ? previousStop : computed;
        final double previousPLast = p.pLast;
        p.pLast = fill;
        p.stop = stop;
        p.nextAdd = TurtleMath.addLevel(fill, p.dir, p.n);
        final Integer addIndex = p.unitIndex.get(order.getLabel());
        spreadCostEst += p.spreadAtSend[addIndex == null ? 0 : addIndex] * p.unitSize * quoteToUsdRate();
        final double addEquity = equity();
        final int addK = TurtleMath.drawdownSteps(addEquity, anchorEquity);
        final double addEs = TurtleMath.sizingEquity(addEquity, anchorEquity);

        out().println("ADD_FILL pos=" + p.id + " label=" + order.getLabel()
                + " instrument=" + instrument
                + " unit=" + p.unitsFilled
                + " side=" + (p.dir > 0 ? "LONG" : "SHORT")
                + " t=" + stamp.format(new Date(order.getFillTime()))
                + " trigger=" + p.addTrigger
                + " fill=" + fill
                + " slippage=" + p.dir * (fill - p.addTrigger)
                + " pLastBefore=" + previousPLast
                + " spacing=" + p.dir * (fill - previousPLast)
                + " n=" + p.n
                + " nextAdd=" + (TurtleMath.canAddUnit(p.unitsFilled) ? String.valueOf(p.nextAdd) : "none")
                + " u=" + fmtUnits(p.unitSize)
                + " stopAfter=" + (p.closing ? "n/a" : String.valueOf(stop))
                + " es=" + addEs
                + " k=" + addK
                + " equity=" + addEquity);

        /* A host EXIT or stop-out that arrived while this add was in flight: close it, do not ratchet. */
        if (p.closing) {
            order.close();
            return;
        }

        int moved = 0;
        for (IOrder unit : p.units) {
            if (unit.getState() == IOrder.State.FILLED) {
                unit.setStopLossPrice(stop);
                moved++;
            }
        }
        stopMoves++;
        if (!TurtleMath.canAddUnit(p.unitsFilled)) {
            fullPyramids++;
        }
        out().println("STOP_MOVED pos=" + p.id
                + " from=" + previousStop
                + " to=" + stop
                + " units=" + moved
                + (away ? " note=KEPT_PREVIOUS_WOULD_MOVE_AWAY computed=" + computed : ""));
    }

    /**
     * A submit or fill rejection. It is retried on the next tradable tick, up
     * to MAX_ORDER_RETRIES times - a rejection at the weekly close that the
     * offline check missed must not lose the signal. After that, with no Unit
     * filled, the position never existed.
     */
    private void onUnitRejected(Position p, IOrder order, IMessage message) {
        ordersRejected++;
        out().println("ORDER_REJECTED pos=" + p.id + " label=" + order.getLabel()
                + " type=" + message.getType() + " reason=" + message.getContent());
        if (!p.isEntry(order)) {
            /* A rejected add latches its level like a leverage skip; the position is unchanged. */
            p.addInFlight = false;
            p.addLatched = true;
            p.addRejects++;
            addsRejected++;
            finishIfFlat(p);
            return;
        }
        if (p.openUnits > 0) {
            return;
        }
        onEntryRejected(p);
    }

    /* A rejected entry: retried on the next tradable tick up to MAX_ORDER_RETRIES times, then abandoned. */
    private void onEntryRejected(Position p) {
        if (!p.closing && p.entryRetries < MAX_ORDER_RETRIES) {
            p.entryRetries++;
            orderRetries++;
            p.submitPending = true;
            out().println("ORDER_RETRY_QUEUED pos=" + p.id + " attempt=" + p.entryRetries);
            return;
        }
        entriesAbandoned++;
        out().println("ENTRY_ABANDONED pos=" + p.id + " attempts=" + (p.entryRetries + 1));
        position = null;
        positionSide = 0;
    }

    /**
     * A Unit's close. The position is flat once its last Unit has closed
     * (specs/turtle-position-management - Position state and host exit). The
     * position's cause is STOP if any Unit went by its stop, HOST_EXIT if the
     * close was ours, and OTHER for anything else (e.g. a margin call).
     */
    private void onUnitClosed(Position p, IOrder order, IMessage message) throws JFException {
        p.openUnits--;
        final double pnl = unitPnlUsd(p.dir, order);
        final double commission = order.getCommissionInUSD();
        p.realizedPnl += pnl;
        p.commission += commission;
        commissionTotal += commission;
        final Integer index = p.unitIndex.get(order.getLabel());
        final int unitIdx = index == null ? 0 : index;
        p.unitPnl[unitIdx] += pnl;
        p.unitCommission[unitIdx] += commission;
        if (unitIdx == 1) {
            p.exitPrice1 = order.getClosePrice();
        }
        final boolean bySl = message.getReasons().contains(IMessage.Reason.ORDER_CLOSED_BY_SL);
        if (bySl) {
            p.stoppedOut = true;
        }
        out().println("UNIT_CLOSED pos=" + p.id + " label=" + order.getLabel()
                + " cause=" + (bySl ? "STOP" : p.closing ? "HOST_EXIT" : "OTHER")
                + " t=" + stamp.format(new Date(order.getCloseTime()))
                + " open=" + order.getOpenPrice()
                + " close=" + order.getClosePrice()
                + " stop=" + order.getStopLossPrice()
                + " pnl=" + pnl
                + " commission=" + commission);

        if (p.openUnits == 0 && p.addInFlight) {
            /* The last open Unit is gone while an add is in flight: close the add when it fills. */
            p.closing = true;
        }
        finishIfFlat(p);
    }

    /* Marks the position flat once no Unit is open and no add is in flight. */
    private void finishIfFlat(Position p) {
        if (p.openUnits > 0 || p.addInFlight || position != p) {
            return;
        }
        final String cause = p.stoppedOut ? "STOP" : p.closing ? "HOST_EXIT" : "OTHER";
        if (p.stoppedOut) {
            stopExits++;
        } else if (p.closing) {
            hostExits++;
        } else {
            otherExits++;
        }
        positionsClosed++;
        /* z: the host trade's move in N, from Unit 1's fill to Unit 1's exit (design.md - z is the host trade's move). */
        final double z = p.unitsFilled > 0 ? p.dir * (p.exitPrice1 - p.fill1) / p.n : Double.NaN;
        final double net = p.realizedPnl - p.commission;
        final StringBuilder unitPnls = new StringBuilder();
        final double[] unitNet = new double[p.unitsFilled];
        for (int u = 1; u <= p.unitsFilled; u++) {
            unitNet[u - 1] = p.unitPnl[u] - p.unitCommission[u];
            unitPnls.append(u == 1 ? "" : ",").append(round2(unitNet[u - 1]));
        }
        if (p.unitsFilled > 0) {
            closedPositions.add(new ClosedPosition(p.unitsFilled, cause, net, unitNet, p.n, z));
        }
        out().println("POSITION_CLOSED pos=" + p.id
                + " side=" + (p.dir > 0 ? "LONG" : "SHORT")
                + " cause=" + cause
                + " units=" + p.unitsFilled
                + " n=" + p.n
                + " unitSize=" + fmtUnits(p.unitSize)
                + " pnl=" + p.realizedPnl
                + " commission=" + round2(p.commission)
                + " net=" + round2(net)
                + " unitNet=[" + unitPnls + "]"
                + " z=" + z
                + " equityAtEntry=" + p.entryEquity
                + " equity=" + equity());
        position = null;
        positionSide = 0;
        trackEquity();
    }

    /* Max drawdown of the module's mark-to-market equity, sampled on every counted host bar and every close. */
    private void trackEquity() {
        final double e = equity();
        if (isNotFinite(peakEquity) || e > peakEquity) {
            peakEquity = e;
        }
        final double dd = peakEquity - e;
        if (dd > maxDrawdown) {
            maxDrawdown = dd;
            maxDrawdownPct = peakEquity > 0.0d ? dd / peakEquity : 0.0d;
        }
    }

    private static double round2(double v) {
        return Math.round(v * 100.0d) / 100.0d;
    }

    /**
     * End-of-run diagnostics (specs/run-diagnostics - Aggregate diagnostics,
     * Matched size for R0, Run assertions). P&L figures are per closed
     * position, net of commission; costs are commission plus an estimate of
     * the spread paid (ask - bid at order submission x Unit size, in USD).
     */
    private void reportDiagnostics() {
        final int count = closedPositions.size();
        double net = 0.0d;
        double grossProfit = 0.0d;
        double grossLoss = 0.0d;
        double largestLoss = 0.0d;
        final List<Double> losses = new java.util.ArrayList<>();
        final double[] byUnitsTotal = new double[MAX_UNITS + 1];
        final int[] byUnitsCount = new int[MAX_UNITS + 1];
        double addedTotal = 0.0d;
        int addedCount = 0;
        int stops = 0;
        int hosts = 0;
        int others = 0;
        for (ClosedPosition c : closedPositions) {
            net += c.net;
            if (c.net > 0.0d) {
                grossProfit += c.net;
            } else if (c.net < 0.0d) {
                grossLoss -= c.net;
                losses.add(c.net);
                largestLoss = Math.min(largestLoss, c.net);
            }
            byUnitsTotal[c.units] += c.net;
            byUnitsCount[c.units]++;
            for (int u = 1; u < c.unitNet.length; u++) {
                addedTotal += c.unitNet[u];
                addedCount++;
            }
            if ("STOP".equals(c.cause)) {
                stops++;
            } else if ("HOST_EXIT".equals(c.cause)) {
                hosts++;
            } else {
                others++;
            }
        }
        for (int u = 1; u <= MAX_UNITS; u++) {
            out().println("PNL_BY_UNITS units=" + u
                    + " count=" + byUnitsCount[u]
                    + " total=" + round2(byUnitsTotal[u])
                    + " mean=" + (byUnitsCount[u] == 0 ? "n/a" : String.valueOf(round2(byUnitsTotal[u] / byUnitsCount[u]))));
        }
        out().println("ADDED_UNITS count=" + addedCount
                + " total=" + round2(addedTotal)
                + " meanPerAdd=" + (addedCount == 0 ? "n/a" : String.valueOf(round2(addedTotal / addedCount))));

        final StringBuilder reach = new StringBuilder();
        for (int u = 1; u <= MAX_UNITS; u++) {
            int reached = 0;
            for (int v = u; v <= MAX_UNITS; v++) {
                reached += byUnitsCount[v];
            }
            reach.append(" reach").append(u).append("=").append(pct(reached, count));
        }
        out().println("BINDING positions=" + count + reach
                + " exitStop=" + pct(stops, count)
                + " exitHost=" + pct(hosts, count)
                + " exitOther=" + pct(others, count));

        final double[] ns = new double[count];
        final double[] zs = new double[count];
        for (int i = 0; i < count; i++) {
            ns[i] = closedPositions.get(i).n;
            zs[i] = closedPositions.get(i).z;
        }
        final double costs = commissionTotal + spreadCostEst;
        out().println("RUN_DIAGNOSTICS positions=" + count
                + " netPnl=" + round2(net)
                + " grossProfit=" + round2(grossProfit)
                + " grossLoss=" + round2(grossLoss)
                + " profitFactor=" + (grossLoss > 0.0d ? String.valueOf(grossProfit / grossLoss) : "n/a")
                + " maxDrawdown=" + round2(maxDrawdown)
                + " maxDrawdownPct=" + maxDrawdownPct
                + " largestPositionLoss=" + round2(largestLoss)
                + " stdevLosses=" + (losses.size() < 2 ? "n/a" : String.valueOf(round2(sampleStdev(losses))))
                + " covNZ=" + (count < 2 ? "n/a" : String.valueOf(sampleCov(ns, zs)))
                + " fills=" + (entriesFilled + addsFilled)
                + " commission=" + round2(commissionTotal)
                + " spreadCostEst=" + round2(spreadCostEst)
                + " totalCosts=" + round2(costs)
                + " equityChange=" + round2(equity() - startingEquity)
                + (count < MIN_POSITIONS ? " flag=INSUFFICIENT_DATA" : ""));

        if (mode == Mode.UNITS_ONLY) {
            final long[] us = new long[matchedUnits.size()];
            final double[] dvs = new double[matchedDv.size()];
            for (int i = 0; i < us.length; i++) {
                us[i] = Math.round(matchedUnits.get(i));
                dvs[i] = matchedDv.get(i);
            }
            out().println("MATCHED_SIZE fixedUnits=" + (us.length == 0 ? "n/a" : String.valueOf(TurtleMath.matchedFixedUnits(us, dvs)))
                    + " positions=" + us.length);
        }

        final long uZero = skips[SkipReason.U_ZERO.ordinal()];
        final long notFilled = fillMismatches + entriesAbandoned + addsRejected;
        final boolean uZeroOk = uZero == 0;
        final boolean lookOk = lookaheadViolations == 0;
        final boolean fillOk = notFilled == 0;
        final boolean regimeOk = regimeUnavailable == 0;
        out().println("ASSERT U_ZERO " + (uZeroOk ? "PASS" : "FAIL") + " count=" + uZero);
        out().println("ASSERT LOOKAHEAD " + (lookOk ? "PASS" : "FAIL") + " violations=" + lookaheadViolations);
        out().println("ASSERT FULL_FILL " + (fillOk ? "PASS" : "FAIL")
                + " mismatches=" + fillMismatches + " entriesAbandoned=" + entriesAbandoned
                + " addsRejected=" + addsRejected);
        out().println("ASSERT REGIME_AVAILABLE " + (regimeOk ? "PASS" : "FAIL") + " count=" + regimeUnavailable);
        out().println("ASSERTIONS " + (uZeroOk && lookOk && fillOk && regimeOk ? "PASS" : "FAIL")
                + " skipLeverage=" + skips[SkipReason.LEVERAGE.ordinal()]
                + " skipWarmupHost=" + skips[SkipReason.WARMUP_HOST.ordinal()]
                + " skipWarmupDaily=" + skips[SkipReason.WARMUP_DAILY.ordinal()]);
    }

    private static String pct(int part, int whole) {
        return whole == 0 ? "n/a" : String.valueOf(round2(100.0d * part / whole));
    }

    private static double sampleStdev(List<Double> v) {
        double mean = 0.0d;
        for (double x : v) {
            mean += x;
        }
        mean /= v.size();
        double ss = 0.0d;
        for (double x : v) {
            ss += (x - mean) * (x - mean);
        }
        return Math.sqrt(ss / (v.size() - 1));
    }

    private static double sampleCov(double[] a, double[] b) {
        double ma = 0.0d;
        double mb = 0.0d;
        for (int i = 0; i < a.length; i++) {
            ma += a[i];
            mb += b[i];
        }
        ma /= a.length;
        mb /= b.length;
        double s = 0.0d;
        for (int i = 0; i < a.length; i++) {
            s += (a[i] - ma) * (b[i] - mb);
        }
        return s / (a.length - 1);
    }

    /** A closed position, as the end-of-run aggregates need it. */
    private static final class ClosedPosition {
        final int units;
        final String cause;
        final double net;
        final double[] unitNet;
        final double n;
        final double z;

        ClosedPosition(int units, String cause, double net, double[] unitNet, double n, double z) {
            this.units = units;
            this.cause = cause;
            this.net = net;
            this.unitNet = unitNet;
            this.n = n;
            this.z = z;
        }
    }

    /**
     * Host EXIT: closes every filled Unit at market. The position is marked
     * flat in onUnitClosed, once the last close is confirmed; the closing
     * flag stops a second EXIT from resubmitting the closes meanwhile.
     */
    private void closeOnHostExit(long barTime) throws JFException {
        final Position p = position;
        if (p == null || p.closing) {
            return;
        }
        p.closing = true;
        final long barClose = barTime + period.getInterval();

        /* An entry still held for the reopen is dropped: the position never traded. */
        if (p.submitPending && p.openUnits == 0) {
            out().println("ENTRY_CANCELLED pos=" + p.id + " t=" + stamp.format(new Date(barTime))
                    + " reason=EXIT_BEFORE_SUBMIT");
            position = null;
            positionSide = 0;
            return;
        }
        out().println("EXIT_SUBMITTED pos=" + p.id + " t=" + stamp.format(new Date(barTime))
                + " unitsOpen=" + p.openUnits);
        if (dataService.isOfflineTime(barClose, instrument)) {
            ordersDeferred++;
            p.closePending = true;
            out().println("EXIT_DEFERRED pos=" + p.id + " reason=MARKET_CLOSED"
                    + " barClose=" + stamp.format(new Date(barClose)));
            return;
        }
        sendCloses(p, barClose);
    }

    /* Closes every filled Unit at market. */
    private void sendCloses(Position p, long time) throws JFException {
        int sent = 0;
        for (IOrder unit : p.units) {
            if (unit.getState() == IOrder.State.FILLED) {
                unit.close();
                sent++;
            }
        }
        out().println("CLOSE_SENT pos=" + p.id + " units=" + sent
                + " sent=" + stamp.format(new Date(time)));
    }

    /**
     * A rejected close. The closing flag stays set, so the rejection is
     * retried on the next tradable tick, up to MAX_ORDER_RETRIES times; after
     * that the flag is cleared so the next host EXIT tries again, and the
     * server-side stop still protects the Unit meanwhile.
     */
    private void onCloseRejected(Position p, IOrder order, IMessage message) {
        out().println("CLOSE_REJECTED pos=" + p.id + " label=" + order.getLabel()
                + " reason=" + message.getContent());
        if (p.closeRetries < MAX_ORDER_RETRIES) {
            p.closeRetries++;
            orderRetries++;
            p.closePending = true;
            out().println("CLOSE_RETRY_QUEUED pos=" + p.id + " attempt=" + p.closeRetries);
            return;
        }
        out().println("CLOSE_ABANDONED pos=" + p.id + " attempts=" + (p.closeRetries + 1)
                + " note=next host EXIT retries");
        p.closing = false;
        p.closeRetries = 0;
    }

    /**
     * A closed Unit's P&L in USD, computed as the tester report does: amount x
     * (close - open), with the open price as the platform left it after
     * overnight interest, converted to USD at the close price for a USD-base
     * pair. getProfitLossInAccountCurrency differs from the report by up to
     * 0.33 per order (run F, 89 of 159 orders), so the report would not
     * reconcile.
     */
    private double unitPnlUsd(int dir, IOrder order) throws JFException {
        final double units = order.getAmount() * AMOUNT_UNIT;
        final double quotePnl = dir * units * (order.getClosePrice() - order.getOpenPrice());
        final String accountCode = account.getAccountCurrency().getCurrencyCode();
        if (instrument.getSecondaryJFCurrency().getCurrencyCode().equals(accountCode)) {
            return round2(quotePnl);
        }
        if (instrument.getPrimaryJFCurrency().getCurrencyCode().equals(accountCode)) {
            return round2(quotePnl / order.getClosePrice());
        }
        throw new JFException("no USD P&L for " + instrument + " - outside the directive's instrument set");
    }

    /**
     * USD notional of a candidate size (specs/turtle-position-management -
     * Leverage cap): the unit count when the base currency is USD, and the
     * unit count x price when the quote currency is USD.
     */
    private double usdNotional(double units, double price) throws JFException {
        final String accountCode = account.getAccountCurrency().getCurrencyCode();
        if (instrument.getPrimaryJFCurrency().getCurrencyCode().equals(accountCode)) {
            return units;
        }
        if (instrument.getSecondaryJFCurrency().getCurrencyCode().equals(accountCode)) {
            if (isNotFinite(price) || price <= 0.0d) {
                throw new JFException("no usable price for the notional of " + instrument);
            }
            return units * price;
        }
        throw new JFException("no USD notional for " + instrument
                + " - outside the directive's instrument set");
    }

    /** One position: its frozen N and Unit size, its Unit orders, and its stop. */
    private static final class Position {
        final long id;
        final int dir;
        final double n;
        final double unitSize;
        final long signalTime;
        final long signalClose;
        final double signalPrice;
        final double entryEquity;
        final List<IOrder> units = new java.util.ArrayList<>();
        int openUnits;
        double pLast = Double.NaN;
        double stop = Double.NaN;
        /* Pyramid state (FULL): the next add level, the level of the add in flight, and the skip latch. */
        double nextAdd = Double.NaN;
        double addTrigger = Double.NaN;
        int unitsFilled;
        /* Diagnostics: DV of 1 N at entry, Unit index per order label, Unit 1's fill and exit, per-Unit P&L and commission, spread at submission. */
        double dv = Double.NaN;
        final java.util.Map<String, Integer> unitIndex = new java.util.HashMap<>();
        double fill1 = Double.NaN;
        double exitPrice1 = Double.NaN;
        double commission;
        final double[] unitPnl = new double[MAX_UNITS + 1];
        final double[] unitCommission = new double[MAX_UNITS + 1];
        final double[] spreadAtSend = new double[MAX_UNITS + 1];
        boolean addInFlight;
        boolean addLatched;
        int addRejects;
        boolean closing;
        boolean stoppedOut;
        /* FIRST_CLOSE_INSIDE: the exit condition has held once; EXIT repeats until flat. */
        boolean insideExitSeen;
        /* Entry or close held for the next tradable tick (market closed, or a rejection being retried). */
        boolean submitPending;
        boolean closePending;
        int entryRetries;
        int closeRetries;
        double realizedPnl;

        Position(long id, int dir, double n, double unitSize, long signalTime, long signalClose,
                 double signalPrice, double entryEquity) {
            this.id = id;
            this.dir = dir;
            this.n = n;
            this.unitSize = unitSize;
            this.signalTime = signalTime;
            this.signalClose = signalClose;
            this.signalPrice = signalPrice;
            this.entryEquity = entryEquity;
        }

        /* Labels are unique per run: position id, then Unit index. */
        String unitLabel(int unit) {
            return "TB" + id + "_U" + unit;
        }

        /* The entry order is always the first in the list (sendEntryOrder replaces it on a retry). */
        boolean isEntry(IOrder order) {
            return !units.isEmpty() && units.get(0).getLabel().equals(order.getLabel());
        }

        boolean owns(IOrder order) {
            for (IOrder unit : units) {
                if (unit.getLabel().equals(order.getLabel())) {
                    return true;
                }
            }
            return false;
        }
    }

    /**
     * Rejects a parameter combination the spec forbids
     * (docs/turtle-position-sizing-spec.md - Section 9). Every rule is checked,
     * so one start reports all invalid parameters, joined by "; ". Returns
     * null when valid.
     */
    private String validateParameters() {
        final List<String> invalid = new java.util.ArrayList<>();
        if (isNotFinite(startingEquity) || startingEquity <= 0.0d) {
            invalid.add("startingEquity=" + startingEquity + " must be greater than 0");
        } else if (!accountPending && startingEquity > accountStartEquity) {
            invalid.add("startingEquity=" + startingEquity + " exceeds the tester deposit "
                    + accountStartEquity + "; the account could not carry the positions sized from it");
        }
        if (isNotFinite(stopNTest) || stopNTest <= 0.0d) {
            invalid.add("stopNTest=" + stopNTest + " must be greater than 0");
        }
        if (isNotFinite(riskPerN) || riskPerN <= 0.0d) {
            invalid.add("riskPerN=" + riskPerN + " must be greater than 0");
        }
        if (mode == Mode.FIXED && (fixedUnits <= 0L || fixedUnits % LOT_STEP_UNITS != 0L)) {
            invalid.add("fixedUnits=" + fixedUnits + " must be a positive multiple of "
                    + LOT_STEP_UNITS + " when mode=FIXED");
        }
        return invalid.isEmpty() ? null : String.join("; ", invalid);
    }

    /**
     * Drawdown anchor (specs/turtle-position-management - Drawdown scaling;
     * design.md - Drawdown anchor set on the first eligible host bar of each
     * year): E_anc is the mark-to-market equity at the first eligible host bar
     * of the run, and again at the first eligible host bar whose GMT calendar
     * year, by bar open time, differs from the anchor's. It runs before the
     * signal, so an entry on that bar is already sized from the new anchor.
     * FIXED keeps the anchor for the log but never sizes from it.
     */
    private void updateAnchor(long barTime) {
        final int year = TurtleMath.gmtYear(barTime);
        if (year == anchorYear) {
            return;
        }
        final double previous = anchorEquity;
        final boolean first = anchorYear == 0;
        anchorEquity = equity();
        anchorYear = year;
        if (!first) {
            anchorResets++;
        }
        out().println("ANCHOR_SET t=" + stamp.format(new Date(barTime))
                + " year=" + year
                + " reason=" + (first ? "RUN_START" : "NEW_YEAR")
                + " anchor=" + anchorEquity
                + " previous=" + previous);
    }

    /* " TEST_RUN ..." when any test-only parameter is active, so such a run cannot pass as a result. */
    private String testMarker() {
        return isTestStop() ? " TEST_RUN stopN=" + stopNTest : "";
    }

    /** True when the stop distance is overridden for testing; such a run is not a result. */
    private boolean isTestStop() {
        return stopNTest != STOP_N;
    }

    /**
     * The strategy's equity: the configured starting equity plus the account's
     * P&L since the start, so sizing does not depend on the tester deposit.
     */
    private double equity() {
        return startingEquity + (account.getEquity() - accountStartEquity);
    }

    /**
     * Captures the tester deposit once the account reports it (headless
     * tester only; see accountPending) and runs the deposit check that
     * validateParameters skipped. Returns false while the bar must be skipped:
     * the account is still empty, or the check failed and the run stopped.
     */
    private boolean resolveAccount(long barTime) {
        final double e = account.getEquity();
        if (!(e > 0.0d)) {
            out().println("ACCOUNT_PENDING t=" + stamp.format(new Date(barTime)) + " accountEquity=" + e);
            return false;
        }
        accountStartEquity = e;
        accountPending = false;
        out().println("ACCOUNT_READY t=" + stamp.format(new Date(barTime)) + " accountEquity=" + e);
        if (startingEquity > accountStartEquity) {
            abort("RUN_ABORT invalid parameter: startingEquity=" + startingEquity
                    + " exceeds the tester deposit " + accountStartEquity
                    + "; the account could not carry the positions sized from it");
            return false;
        }
        return true;
    }

    /**
     * Instrument profile (specs/instrument-profile - Instrument profile; design.md D1). FX
     * (5DAY) keeps the FX strategy's values exactly: weekend filter, 1,000-unit step. A
     * 7DAY instrument uses no weekend filter. Its step is the JForex tester's enforced
     * minimum, 1,000 units of one coin each (task 3.2: orders below 1,000 are rejected, and a
     * 1,000-unit BTC order's P&L is 1,000 x the price move), so crypto runs use a scaled
     * account (design D7). The platform's reported minimum (0.01) and increment (1) do not
     * apply in the tester; they are logged as minAmount and platformIncrement.
     * Returns null, or a description of the missing value.
     */
    private String resolveProfile() {
        sevenDay = SEVEN_DAY.contains(instrument);
        filter = sevenDay ? Filter.NO_FILTER : Filter.WEEKENDS;
        if (!sevenDay) {
            amountStep = LOT_STEP_UNITS;
            minAmount = LOT_STEP_UNITS;
            return null;
        }
        final double perContract = instrument.getAmountPerContract();
        final double min = instrument.getMinTradeAmount() * perContract;
        final double increment = instrument.getTradeAmountIncrement() * perContract;
        if (isNotFinite(min) || !(min > 0.0d) || isNotFinite(increment) || !(increment > 0.0d)) {
            return "instrument=" + instrument + " minTradeAmount=" + instrument.getMinTradeAmount()
                    + " tradeAmountIncrement=" + instrument.getTradeAmountIncrement()
                    + " amountPerContract=" + perContract;
        }
        minAmount = min;
        amountStep = LOT_STEP_UNITS;
        platformIncrement = instrument.getTradeAmountIncrement();
        return null;
    }

    /** A size in base-currency units: whole numbers as before (FX logs unchanged), else plain decimals. */
    static String fmtUnits(double units) {
        if (units == Math.rint(units) && Math.abs(units) < 9.0e15) {
            return Long.toString((long) units);
        }
        return java.math.BigDecimal.valueOf(units).stripTrailingZeros().toPlainString();
    }

    /** A filled amount (millions) in base units: rounded to whole units for FX, exact decimal for 7DAY. */
    private double filledUnits(double filledAmount) {
        return sevenDay
                ? java.math.BigDecimal.valueOf(filledAmount).multiply(java.math.BigDecimal.valueOf(AMOUNT_UNIT)).doubleValue()
                : Math.round(filledAmount * AMOUNT_UNIT);
    }

    private void abort(String message) {
        halted = true;
        out().println(message);
        context.stop();
    }

    private void skip(SkipReason reason, long barTime, String detail) {
        skips[reason.ordinal()]++;
        out().println("SKIP reason=" + reason + " t=" + stamp.format(new Date(barTime)) + " " + detail);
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

    /**
     * Returns the band values indexed as [bar][output], oldest bar first.
     *
     * The array layout of the multi-output bbands overload is not stated in the
     * API javadoc, so it is resolved from the shape of the response rather than
     * assumed: the window is deliberately larger than three bars, so the
     * output dimension of length three is unambiguous. TSR-3 confirmed
     * output-major against a live run; both branches are kept since nothing
     * prevents a different API version from returning the other layout.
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
     * Account). Derived from the instrument's own currencies rather than
     * hard-coded per instrument:
     *
     * - quote currency == account currency: rate is 1 (EURUSD, GBPUSD).
     * - base currency == account currency: 1 quote unit = 1/price account
     *   units (USDJPY, USDCHF).
     *
     * The directive's four instruments always fall in one of the two cases;
     * any other pairing is rejected rather than guessed at.
     */
    private double quoteToUsdRate() throws JFException {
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
                + accountCode + " for " + instrument + " - outside the directive's instrument set");
    }

    private void log(String event, long barTime, IBar bar,
                     double upper, double middle, double lower,
                     double[] bandwidth, boolean squeeze) throws JFException {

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
                .append(" squeeze=").append(squeeze)
                .append(" warm=").append(barsSeen >= WARMUP_BARS)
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
     * getBar's shift 1 is the last formed bar (bar t), so bar t-1 is shift 2.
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

    /**
     * The Turtle arithmetic (docs/turtle-position-sizing-spec.md - Sections 3
     * and 9), pure and free of platform calls, so selfCheck() can verify it
     * against the spec's own numbers before a run touches the market.
     */
    static final class TurtleMath {

        static final String SELF_CHECK_NAMES =
                "nRecursion,unitSize,ladder,lossByUnits,gapRebase,stopMonotonic,unitLimit,leverageCap,"
                        + "drawdownBoundary,matchedSize,sundayMerge,entryStop,anchorYear,exitInside,"
                        + "volPct,trendSign,unitStep,sevenDayDaily,unitCap";

        /* Absorbs representation error in drawdown / DD_STEP, e.g. 0.3 / 0.1 = 2.9999999999999996. */
        private static final double DD_EPSILON = 1e-9;

        /* Ladder prices are sums of 5-decimal quotes; this only absorbs double rounding. */
        private static final double PRICE_TOLERANCE = 1e-9;

        private TurtleMath() {
        }

        /**
         * FIRST_CLOSE_INSIDE host exit (specs/squeeze-breakout-signal - Exit
         * signals): true once a long closes on or below its upper band (a
         * short on or above its lower band) at t-1, and on every bar after.
         */
        static boolean insideExit(int dir, double close, double band, boolean latched) {
            return latched || (dir > 0 ? close <= band : close >= band);
        }

        /**
         * Volatility rank (specs/regime-filter - Volatility regime): the share
         * of the window, newest value included, that is less than or equal to
         * the newest value.
         */
        static double volPct(double[] a) {
            final double last = a[a.length - 1];
            int count = 0;
            for (double v : a) {
                count += v <= last ? 1 : 0;
            }
            return (double) count / a.length;
        }

        /* Strict: a rank of exactly 2/3 does not pass. */
        static boolean volPass(double volPct) {
            return volPct > VOL_THRESHOLD;
        }

        /**
         * Daily trend (specs/regime-filter - Daily trend regime): the sign of
         * the newest close minus the simple mean of all the closes given.
         */
        static int trendSign(double[] close) {
            double sum = 0.0d;
            for (double v : close) {
                sum += v;
            }
            final double diff = close[close.length - 1] - sum / close.length;
            return diff > 0.0d ? 1 : diff < 0.0d ? -1 : 0;
        }

        private static final long DAY_MILLIS = 24L * 60L * 60L * 1000L;
        /* 1970-01-01 was a Thursday, so GMT epoch day mod 7 is 3 on Sundays and 4 on Mondays. */
        private static final int EPOCH_DAY_SUNDAY = 3;
        private static final int EPOCH_DAY_MONDAY = 4;

        /** Daily high/low/close, oldest first, as used for N. */
        static final class DailySeries {
            final long[] time;
            final double[] high;
            final double[] low;
            final double[] close;
            /* Sunday bars folded into a kept bar within this series. */
            final int sundaysMerged;
            private final boolean[] merged;

            /** A 7DAY instrument's daily bars as fetched: every calendar day, nothing merged (D3). */
            static DailySeries unmerged(long[] time, double[] high, double[] low, double[] close) {
                return new DailySeries(time.clone(), high.clone(), low.clone(), close.clone(), new boolean[time.length]);
            }

            DailySeries(long[] time, double[] high, double[] low, double[] close, boolean[] merged) {
                this.time = time;
                this.high = high;
                this.low = low;
                this.close = close;
                this.merged = merged;
                int count = 0;
                for (boolean m : merged) {
                    count += m ? 1 : 0;
                }
                this.sundaysMerged = count;
            }

            int size() {
                return time.length;
            }

            /** The newest {@code count} bars, or all of them if there are fewer. */
            DailySeries last(int count) {
                final int from = Math.max(0, size() - count);
                return new DailySeries(
                        java.util.Arrays.copyOfRange(time, from, size()),
                        java.util.Arrays.copyOfRange(high, from, size()),
                        java.util.Arrays.copyOfRange(low, from, size()),
                        java.util.Arrays.copyOfRange(close, from, size()),
                        java.util.Arrays.copyOfRange(merged, from, size()));
            }
        }

        static int gmtYear(long time) {
            return java.time.Instant.ofEpochMilli(time).atZone(java.time.ZoneOffset.UTC).getYear();
        }

        static boolean isGmtDay(long time, int epochDayMod7) {
            return Math.floorMod(Math.floorDiv(time, DAY_MILLIS), 7L) == epochDayMod7;
        }

        /**
         * Folds each Sunday bar into the bar after it: high and low widen to
         * cover both, and the close and start time stay the next bar's. A
         * trailing Sunday is dropped, because the bar it belongs to has not
         * closed. A leading Monday is dropped, because its Sunday lies before
         * the fetched range and the bar would be incomplete.
         */
        static DailySeries mergeSundays(long[] time, double[] high, double[] low, double[] close) {
            final int len = time.length;
            final long[] t = new long[len];
            final double[] h = new double[len];
            final double[] l = new double[len];
            final double[] c = new double[len];
            final boolean[] m = new boolean[len];
            int out = 0;
            int i = 0;
            if (len > 0 && isGmtDay(time[0], EPOCH_DAY_MONDAY)) {
                i = 1;
            }
            for (; i < len; i++) {
                if (isGmtDay(time[i], EPOCH_DAY_SUNDAY)) {
                    if (i + 1 >= len) {
                        break;
                    }
                    t[out] = time[i + 1];
                    h[out] = Math.max(high[i], high[i + 1]);
                    l[out] = Math.min(low[i], low[i + 1]);
                    c[out] = close[i + 1];
                    m[out] = true;
                    out++;
                    i++;
                } else {
                    t[out] = time[i];
                    h[out] = high[i];
                    l[out] = low[i];
                    c[out] = close[i];
                    out++;
                }
            }
            return new DailySeries(java.util.Arrays.copyOf(t, out), java.util.Arrays.copyOf(h, out),
                    java.util.Arrays.copyOf(l, out), java.util.Arrays.copyOf(c, out),
                    java.util.Arrays.copyOf(m, out));
        }

        static double trueRange(double high, double low, double prevClose) {
            return Math.max(high - low, Math.max(Math.abs(high - prevClose), Math.abs(low - prevClose)));
        }

        /**
         * Wilder N at every bar, oldest first. TR starts at bar 1 (it needs the
         * previous close); N is seeded at bar p with the mean of TR[1..p] and
         * recursed as ((p-1) N + TR) / p afterwards. Bars before p are NaN.
         */
        static double[] wilderSeries(double[] high, double[] low, double[] close, int p) {
            final double[] n = new double[close.length];
            java.util.Arrays.fill(n, Double.NaN);
            if (close.length <= p) {
                return n;
            }
            double sum = 0.0d;
            for (int i = 1; i <= p; i++) {
                sum += trueRange(high[i], low[i], close[i - 1]);
            }
            n[p] = sum / p;
            for (int i = p + 1; i < close.length; i++) {
                n[i] = ((p - 1) * n[i - 1] + trueRange(high[i], low[i], close[i - 1])) / p;
            }
            return n;
        }

        static double wilderN(double[] high, double[] low, double[] close, int p) {
            final double[] n = wilderSeries(high, low, close, p);
            return n[n.length - 1];
        }

        /**
         * U = S floor(rho E_s / (S DV)); 0 when the size floors away (specs/turtle-position-
         * management - Unit size). With S = 1000 this is the FX strategy's arithmetic, bit for
         * bit. With a fractional step, a count within STEP_EPSILON of the next integer is that
         * integer (0.01 x 30,250 / (0.1 x 1.1) evaluates to 2749.9999999999995, not 2750), and the
         * size is formed in decimal so it prints as the step's multiple (0.4, not 0.4000000002).
         */
        static double units(double rho, double sizingEquity, double dollarValueOfN, double step) {
            if (!(dollarValueOfN > 0.0d) || !(sizingEquity > 0.0d) || !(step > 0.0d)) {
                return 0.0d;
            }
            final double raw = rho * sizingEquity / (step * dollarValueOfN);
            double count = Math.floor(raw);
            if (step < 1.0d) {
                if (raw - count > 1.0d - STEP_EPSILON) {
                    count += 1.0d;
                }
                return java.math.BigDecimal.valueOf(step).multiply(java.math.BigDecimal.valueOf(count)).doubleValue();
            }
            return count * step;
        }

        /** A 7DAY Unit capped at the tester's largest order (design D2); unchanged below it. */
        static double capUnits(double units, double max) {
            return Math.min(units, max);
        }

        /** k = floor(max(0, (E_anc - E) / E_anc) / ddStep). */
        static int drawdownSteps(double equity, double anchor) {
            if (!(anchor > 0.0d)) {
                return 0;
            }
            final double drawdown = Math.max(0.0d, (anchor - equity) / anchor);
            return (int) Math.floor(drawdown / DD_STEP + DD_EPSILON);
        }

        /** E_s = min(E, E_anc (1 - ddCut)^k). */
        static double sizingEquity(double equity, double anchor) {
            final int k = drawdownSteps(equity, anchor);
            return Math.min(equity, anchor * Math.pow(1.0d - DD_CUT, k));
        }

        static double addLevel(double lastFill, int dir, double n) {
            return lastFill + dir * ADD_STEP_N * n;
        }

        static double stopPrice(double lastFill, int dir, double n) {
            return stopPrice(lastFill, dir, n, STOP_N);
        }

        static double stopPrice(double lastFill, int dir, double n, double stopN) {
            return lastFill - dir * stopN * n;
        }

        /** Rounds a price half-up to the given number of decimals (a stop sent to the platform). */
        static double roundPrice(double price, int decimals) {
            return java.math.BigDecimal.valueOf(price)
                    .setScale(decimals, java.math.RoundingMode.HALF_UP).doubleValue();
        }

        /** L(k) = (2k - k(k-1)/4) rho: equity lost when k Units are stopped out together. */
        static double lossFraction(int k, double rho) {
            return (2.0d * k - k * (k - 1) / 4.0d) * rho;
        }

        static boolean canAddUnit(int unitsOpen) {
            return unitsOpen < MAX_UNITS;
        }

        /** Open notional after the candidate may not exceed maxLeverage x equity. */
        static boolean leverageOk(double openNotional, double candidateNotional, double equity) {
            return openNotional + candidateNotional <= MAX_LEVERAGE * equity;
        }

        /** R0's matched size: 1000 floor(mean(U DV) / (1000 mean(DV))). */
        static long matchedFixedUnits(long[] units, double[] dollarValueOfN) {
            if (units.length == 0 || units.length != dollarValueOfN.length) {
                return 0L;
            }
            double sumUdv = 0.0d;
            double sumDv = 0.0d;
            for (int i = 0; i < units.length; i++) {
                sumUdv += units[i] * dollarValueOfN[i];
                sumDv += dollarValueOfN[i];
            }
            final double meanUdv = sumUdv / units.length;
            final double meanDv = sumDv / units.length;
            return (long) Math.floor(meanUdv / (LOT_STEP_UNITS * meanDv)) * LOT_STEP_UNITS;
        }

        /**
         * Verifies the arithmetic against the spec's acceptance tests 1-7 and
         * 12 (docs/turtle-position-sizing-spec.md - Section 11). Returns null
         * when every check passes, otherwise a description of the first
         * failure naming the check, the expected value and the actual value.
         *
         * The N fixture and its expected values were computed independently
         * with exact rational arithmetic. The series exercises all three true
         * range branches: a plain range, a gap up (day 3, 8, 13) and a gap
         * down (day 15).
         */
        static String selfCheck() {
            String f;

            /* Test 1: N recursion on a 25-day toy series, N_21..N_25 to 1e-12. */
            final double[] h = {1.09060, 1.09065, 1.09130, 1.09105, 1.09205, 1.09210, 1.09120, 1.09175,
                    1.09105, 1.09215, 1.09220, 1.09160, 1.09185, 1.09215, 1.09000, 1.09170, 1.09165,
                    1.09170, 1.09285, 1.09250, 1.09205, 1.09250, 1.09255, 1.09405, 1.09345};
            final double[] l = {1.08980, 1.08949, 1.09090, 1.08980, 1.09036, 1.09000, 1.08994, 1.09070,
                    1.08942, 1.08936, 1.09130, 1.08980, 1.09130, 1.09097, 1.08936, 1.08970, 1.09044,
                    1.09058, 1.09052, 1.09030, 1.09110, 1.09124, 1.09143, 1.09165, 1.09176};
            final double[] c = {1.09035, 1.08975, 1.09095, 1.09080, 1.09160, 1.09020, 1.09065, 1.09075,
                    1.08980, 1.09180, 1.09150, 1.09080, 1.09135, 1.09160, 1.08980, 1.09070, 1.09130,
                    1.09090, 1.09240, 1.09130, 1.09150, 1.09225, 1.09175, 1.09305, 1.09220};
            final double[] expectedN = {0.0015755, 0.001559725, 0.00153773875, 0.0015808518125,
                    0.001586309221875};
            final double[] n = wilderSeries(h, l, c, N_PERIOD);
            for (int d = 0; d < expectedN.length; d++) {
                if ((f = near("nRecursion N_" + (21 + d), expectedN[d], n[20 + d], 1e-12)) != null) {
                    return f;
                }
            }
            if (!Double.isNaN(n[19])) {
                return "check=nRecursion expected N_20=NaN (not yet seeded) actual=" + n[19];
            }

            /* Test 2: Unit size from the Section 5.1 example and the drawdown case. */
            final double exN = 0.0065;
            if ((f = near("unitSize E=100000", 153000.0d, units(0.01, sizingEquity(100000, 100000), exN, LOT_STEP_UNITS), 0.0d)) != null) {
                return f;
            }
            if ((f = near("unitSize E_s at E=88000", 80000.0d, sizingEquity(88000, 100000), 1e-6)) != null) {
                return f;
            }
            if ((f = near("unitSize E=88000", 123000.0d, units(0.01, sizingEquity(88000, 100000), exN, LOT_STEP_UNITS), 0.0d)) != null) {
                return f;
            }

            /*
             * Crypto step (specs/turtle-position-management - Crypto size in the instrument's
             * step): E_s 50,000, 1% risk, BTC N 1,250 USD, step 0.001 BTC gives 0.400 BTC; N 1,248
             * floors 400.64 to 0.400. The epsilon case: 0.01 x 30,250 / (0.1 x 1.1) is exactly
             * 2,750 steps but evaluates to 2749.9999999999995, so a plain floor would give 274.9.
             */
            if ((f = near("unitStep exact", 0.4d, units(0.01, 50000.0d, 1250.0d, 0.001d), 0.0d)) != null
                    || (f = near("unitStep epsilon", 275.0d, units(0.01, 30250.0d, 1.1d, 0.1d), 0.0d)) != null
                    || (f = near("unitStep floor", 0.4d, units(0.01, 50000.0d, 1248.0d, 0.001d), 0.0d)) != null
                    || (f = near("unitStep zero", 0.0d, units(0.01, 50000.0d, 600000.0d, 0.001d), 0.0d)) != null) {
                return f;
            }
            if (!"0.4".equals(fmtUnits(units(0.01, 50000.0d, 1250.0d, 0.001d))) || !"153000".equals(fmtUnits(153000.0d))) {
                return "check=unitStep format expected 0.4 and 153000 actual=" + fmtUnits(units(0.01, 50000.0d, 1250.0d, 0.001d))
                        + " and " + fmtUnits(153000.0d);
            }

            /* 7DAY cap: the first scaled BTC entry (1,069,000 coins) becomes 100,000; 5,000 is kept. */
            if ((f = near("unitCap above", 100000.0d, capUnits(1069000.0d, SEVEN_DAY_MAX_UNITS), 0.0d)) != null
                    || (f = near("unitCap below", 5000.0d, capUnits(5000.0d, SEVEN_DAY_MAX_UNITS), 0.0d)) != null) {
                return f;
            }

            /* Test 3: add and stop ladder from a 1.09000 long, fills at the triggers. */
            final double[] expectedFills = {1.09000, 1.09325, 1.09650, 1.09975};
            final double[] expectedStops = {1.07700, 1.08025, 1.08350, 1.08675};
            double fill = 1.09000;
            for (int u = 0; u < MAX_UNITS; u++) {
                if ((f = near("ladder fill " + (u + 1), expectedFills[u], fill, PRICE_TOLERANCE)) != null) {
                    return f;
                }
                if ((f = near("ladder stop " + (u + 1), expectedStops[u], stopPrice(fill, 1, exN),
                        PRICE_TOLERANCE)) != null) {
                    return f;
                }
                fill = addLevel(fill, 1, exN);
            }

            /* L(k) from the formula, cross-checked against the ladder itself. */
            final double[] expectedL = {0.020, 0.035, 0.045, 0.050};
            for (int k = 1; k <= MAX_UNITS; k++) {
                if ((f = near("lossByUnits L(" + k + ")", expectedL[k - 1], lossFraction(k, 0.01), 1e-12)) != null) {
                    return f;
                }
                double lossInN = 0.0d;
                for (int u = 0; u < k; u++) {
                    lossInN += (expectedFills[u] - expectedStops[k - 1]) / exN;
                }
                if ((f = near("lossByUnits ladder L(" + k + ")", expectedL[k - 1], lossInN * 0.01, 1e-9)) != null) {
                    return f;
                }
            }

            /* Test 4: a gapped add re-bases the stop and the next trigger. */
            if ((f = near("gapRebase stop", 1.08045, stopPrice(1.09345, 1, exN), PRICE_TOLERANCE)) != null) {
                return f;
            }
            if ((f = near("gapRebase next trigger", 1.09670, addLevel(1.09345, 1, exN), PRICE_TOLERANCE)) != null) {
                return f;
            }

            /* Test 5: a long's stop never decreases, a short's never increases. */
            for (int dir = -1; dir <= 1; dir += 2) {
                double last = 1.09000;
                double prevStop = stopPrice(last, dir, exN);
                for (int u = 1; u < MAX_UNITS; u++) {
                    last = addLevel(last, dir, exN);
                    final double stop = stopPrice(last, dir, exN);
                    if (dir * (stop - prevStop) < 0.0d) {
                        return "check=stopMonotonic dir=" + dir + " unit=" + (u + 1)
                                + " previousStop=" + prevStop + " newStop=" + stop;
                    }
                    prevStop = stop;
                }
            }

            /* Test 6: no fifth Unit; the cap admits exactly 20x and rejects anything above. */
            if (!canAddUnit(MAX_UNITS - 1) || canAddUnit(MAX_UNITS)) {
                return "check=unitLimit expected add allowed at 3 Units and refused at 4, actual "
                        + canAddUnit(MAX_UNITS - 1) + "/" + canAddUnit(MAX_UNITS);
            }
            if (!leverageOk(1847000.0d, 153000.0d, 100000.0d) || leverageOk(1847001.0d, 153000.0d, 100000.0d)) {
                return "check=leverageCap expected 2,000,000 at 100,000 equity allowed and 2,000,001 refused";
            }

            /* Test 7: drawdown boundary, plus a step where 0.3 / 0.1 is not exact in doubles. */
            if ((f = equal("drawdownBoundary 10.00%", 1L, drawdownSteps(90000, 100000))) != null) {
                return f;
            }
            if ((f = equal("drawdownBoundary 9.99%", 0L, drawdownSteps(90010, 100000))) != null) {
                return f;
            }
            if ((f = equal("drawdownBoundary 30.00%", 3L, drawdownSteps(70000, 100000))) != null) {
                return f;
            }

            /* Test 12: matched size for R0 on a 3-trade record. */
            if ((f = equal("matchedSize", 151000L, matchedFixedUnits(new long[] {153000L, 120000L, 200000L},
                    new double[] {0.0065, 0.0080, 0.0050}))) != null) {
                return f;
            }

            /*
             * Entry stop from the spec's Entry execution scenario: a long filled at
             * 1.09000 with N = 0.0065 has its stop at 1.07700, and the mirror short
             * at 1.10300, both after rounding to 5 decimals (EURUSD pipScale + 1).
             */
            if ((f = near("entryStop long", 1.07700d, roundPrice(stopPrice(1.09000d, 1, 0.0065d), 5), 0.0d)) != null
                    || (f = near("entryStop short", 1.10300d, roundPrice(stopPrice(1.09000d, -1, 0.0065d), 5), 0.0d)) != null) {
                return f;
            }

            /*
             * Sunday merge on GMT days Mon 08-10 (leading, dropped), Tue 08-11,
             * Fri 08-14, Sun 08-16 + Mon 08-17 (merged), Tue 08-18, Sun 08-23
             * (trailing, dropped).
             */
            final DailySeries ds = mergeSundays(
                    new long[] {1786320000000L, 1786406400000L, 1786665600000L, 1786838400000L,
                            1786924800000L, 1787011200000L, 1787443200000L},
                    new double[] {1.1010, 1.1020, 1.1030, 1.1060, 1.1050, 1.1040, 1.1070},
                    new double[] {1.0990, 1.1000, 1.1010, 1.1020, 1.1030, 1.1020, 1.1060},
                    new double[] {1.1000, 1.1010, 1.1020, 1.1040, 1.1045, 1.1030, 1.1065});
            if ((f = equal("sundayMerge bars", 4L, ds.size())) != null
                    || (f = equal("sundayMerge merged", 1L, ds.sundaysMerged)) != null
                    || (f = equal("sundayMerge first", 1786406400000L, ds.time[0])) != null
                    || (f = equal("sundayMerge monday time", 1786924800000L, ds.time[2])) != null
                    || (f = equal("sundayMerge last", 1787011200000L, ds.time[3])) != null
                    || (f = near("sundayMerge monday high", 1.1060, ds.high[2], PRICE_TOLERANCE)) != null
                    || (f = near("sundayMerge monday low", 1.1020, ds.low[2], PRICE_TOLERANCE)) != null
                    || (f = near("sundayMerge monday close", 1.1045, ds.close[2], PRICE_TOLERANCE)) != null) {
                return f;
            }

            /* 7DAY daily series: the same bars, Sundays included, pass through unmerged (D3). */
            final long[] dayTimes = {1786320000000L, 1786406400000L, 1786665600000L, 1786838400000L,
                    1786924800000L, 1787011200000L, 1787443200000L};
            final DailySeries seven = DailySeries.unmerged(dayTimes,
                    new double[] {1.1010, 1.1020, 1.1030, 1.1060, 1.1050, 1.1040, 1.1070},
                    new double[] {1.0990, 1.1000, 1.1010, 1.1020, 1.1030, 1.1020, 1.1060},
                    new double[] {1.1000, 1.1010, 1.1020, 1.1040, 1.1045, 1.1030, 1.1065});
            if ((f = equal("sevenDayDaily bars", 7L, seven.size())) != null
                    || (f = equal("sevenDayDaily merged", 0L, seven.sundaysMerged)) != null
                    || (f = equal("sevenDayDaily sunday kept", 1786838400000L, seven.time[3])) != null
                    || (f = near("sevenDayDaily sunday close", 1.1040, seven.close[3], PRICE_TOLERANCE)) != null) {
                return f;
            }

            /* Anchor year boundary: the last hour of 2025 and the first of 2026, GMT. */
            if ((f = equal("anchorYear 2025-12-31 23:00", 2025L, gmtYear(1767222000000L))) != null
                    || (f = equal("anchorYear 2026-01-01 00:00", 2026L, gmtYear(1767225600000L))) != null) {
                return f;
            }

            /*
             * FIRST_CLOSE_INSIDE exit on a long entered at bar 0 (close 1.1010
             * over upper[-1] 1.1000). Bar 1 stays outside; bar 2 closes inside
             * a band that widened past close[1]; bar 3 is back outside and
             * must still exit through the latch. The literal crossover of the
             * spec must agree with the state test on bars 1 and 2.
             */
            final double[] xClose = {1.1010, 1.1020, 1.1025, 1.1100};
            final double[] xUpperPrev = {1.1000, 1.1005, 1.1030, 1.1040};
            final boolean[] xExpected = {false, false, true, true};
            boolean latch = false;
            for (int t = 1; t < xClose.length; t++) {
                final boolean exit = insideExit(1, xClose[t], xUpperPrev[t], latch);
                if (exit != xExpected[t]) {
                    return "check=exitInside bar=" + t + " expected=" + xExpected[t] + " actual=" + exit;
                }
                if (!latch) {
                    final boolean crossover = xClose[t - 1] > xUpperPrev[t - 1] && xClose[t] <= xUpperPrev[t];
                    if (crossover != exit) {
                        return "check=exitInside crossover bar=" + t + " expected=" + exit + " actual=" + crossover;
                    }
                }
                latch = exit;
            }
            if (!insideExit(1, 1.1000, 1.1000, false) || !insideExit(-1, 1.1000, 1.1000, false)) {
                return "check=exitInside close on the band expected exit for long and short";
            }
            if (insideExit(-1, 1.0990, 1.1000, false) || !insideExit(-1, 1.1005, 1.1000, false)) {
                return "check=exitInside short expected hold below the lower band and exit above it";
            }

            /*
             * Volatility rank: a tie with the newest value counts as <=, and a
             * rank of exactly 2/3 (4 of 6) does not pass.
             */
            final double twoThirds = volPct(new double[] {1, 2, 3, 4, 5, 3});
            if ((f = near("volPct tie", 4.0d / 6.0d, twoThirds, 0.0d)) != null) {
                return f;
            }
            if (volPass(twoThirds)) {
                return "check=volPct exactly 2/3 expected volPass=false actual=true";
            }
            final double top = volPct(new double[] {1, 2, 3, 4, 5, 5});
            if ((f = near("volPct top", 1.0d, top, 0.0d)) != null) {
                return f;
            }
            if (!volPass(top) || volPass(volPct(new double[] {5, 4, 3, 2, 1, 1}))) {
                return "check=volPct expected pass at the top and fail at the bottom";
            }

            /* Trend sign: above, below and equal to the mean. */
            if ((f = equal("trendSign above", 1L, trendSign(new double[] {1.0, 1.0, 1.0, 1.0, 2.0}))) != null
                    || (f = equal("trendSign below", -1L, trendSign(new double[] {2.0, 2.0, 2.0, 2.0, 1.0}))) != null
                    || (f = equal("trendSign equal", 0L, trendSign(new double[] {1.25, 1.25, 1.25}))) != null) {
                return f;
            }

            return null;
        }

        private static String near(String name, double expected, double actual, double tolerance) {
            return Math.abs(expected - actual) <= tolerance
                    ? null
                    : "check=" + name + " expected=" + expected + " actual=" + actual;
        }

        private static String equal(String name, long expected, long actual) {
            return expected == actual ? null : "check=" + name + " expected=" + expected + " actual=" + actual;
        }
    }
}
