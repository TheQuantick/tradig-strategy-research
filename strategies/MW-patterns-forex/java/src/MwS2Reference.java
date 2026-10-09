import java.io.IOException;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import com.dukascopy.api.IAccount;
import com.dukascopy.api.IBar;
import com.dukascopy.api.IConsole;
import com.dukascopy.api.IContext;
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IOrder;
import com.dukascopy.api.IStrategy;
import com.dukascopy.api.ITick;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.Period;
import com.dukascopy.api.RequiresFullAccess;

/**
 * Java reference implementation of "S2, trend with pattern filter (directive-s2 v1)" (spec s2-reference-validation),
 * written from the S2 specs (s2-pattern-signals, s2-trade-execution) and tests/vectors/s2/README.md, independently of
 * the Python S2 code.
 *
 * Bars, θ and the pattern detector are the frozen classes of MwS1Reference (design D6), called and never edited. The
 * S2 rules are new here: integer SMA comparison, counted crossovers, Wilder's ATR, the three filters, and a bar-by-bar
 * ledger per version with pending exits and entries (not the one-trade-per-crossover decomposition of the Python engine).
 *
 * Command line (no tester needed for BARS mode):
 *   selfcheck <vectorDir>
 *   run <csvDir> <pair> <15m|1h|4h|1d> <swapsCsv|-> <studyStartNY yyyy-MM-ddTHH:mm> <endNY yyyy-MM-ddTHH:mm, exclusive> <out.jsonl>
 * In the tester (HeadlessRunner strategy=MwS2Reference), BARS mode runs the self-check and the same run in onStart and
 * sends no orders; TICKS mode replays one version's BARS trades (parameter version) with real tester orders.
 */
@RequiresFullAccess
public class MwS2Reference implements IStrategy {

    static final String[] VERSIONS = {"S2-0", "S2-A", "S2-B"};

    // ------------------------------------------------------------------ tester parameters
    public enum FillMode { BARS, TICKS }

    public Instrument instrument = Instrument.USDJPY;
    public FillMode fillMode = FillMode.BARS;
    public String timeframe = "4h";
    public String version = "S2-A";
    public String csvDir = "/media/mchiuminatto/sdisk/dukascopy";
    public String swapsCsv = "data/swaps/USDJPY_swaps.csv";
    public String vectorDir = "tests/vectors/s2";
    public String studyStartNy = "2014-01-01T00:00";
    public String endNy = "2026-09-30T17:00";
    public String out = "outputs/s2/validation/java_bars.jsonl";
    public double notionalUsd = 100_000;

    private IContext context;

    @Override
    public void onStart(IContext context) {
        this.context = context;
        IConsole console = context.getConsole();
        try {
            int failed = SelfCheck.run(Paths.get(vectorDir), console.getOut());
            if (failed > 0) {
                console.getErr().println("SELFCHECK_FAILED vectors=" + failed);
                context.stop();
                return;
            }
            String pair = instrument.name().replace("/", "");
            if (fillMode == FillMode.BARS) {
                Run r = runFromCsv(csvDir, pair, timeframe, swapsCsv, studyStartNy, endNy, out);
                console.getOut().println("RUN_SUMMARY strategy=MwS2Reference mode=BARS pair=" + pair + " tf=" + timeframe
                        + " " + r.summary() + " out=" + out);
                context.stop();
            } else {
                startTicks(console, pair);
            }
        } catch (Exception e) {
            console.getErr().println("REFERENCE_FAILED " + e);
            e.printStackTrace(console.getErr());
            context.stop();
        }
    }

    // ------------------------------------------------------------------ TICKS mode
    /*
     * Entries depend only on bid closes, never on fills, so TICKS mode replays one version's BARS-mode trades with real
     * tester orders: a market order at the first tick at or after the entry bar's open, carrying a stop-loss order at
     * the stop level; a crossover exit closes the order at the first tick at or after its exit bar's open, before any
     * entry at the same time; a stop is left to the tester, and the order is closed after the BARS stop bar if the
     * tester has not stopped it. A trade closed at the end of data in BARS mode is closed in the window's last minute.
     */
    private final List<long[]> schedule = new ArrayList<>(); // {time, kind (0 entry, 1 exit), trade index}
    private List<Map<String, Object>> barsTrades;
    private final Map<Integer, IOrder> orders = new LinkedHashMap<>();
    private final Map<Integer, Double> fills = new LinkedHashMap<>();
    private final List<Map<String, Object>> tickLog = new ArrayList<>();
    private int nextEvent;

    private void startTicks(IConsole console, String pair) throws IOException {
        Run r = runFromCsv(csvDir, pair, timeframe, swapsCsv, studyStartNy, endNy, out.replace(".jsonl", "_bars.jsonl"));
        barsTrades = r.trades.get(version);
        long barMs = MwS1Reference.Bars.barMs(timeframe);
        for (int k = 0; k < barsTrades.size(); k++) {
            Map<String, Object> tr = barsTrades.get(k);
            schedule.add(new long[] {((Number) tr.get("entry_t")).longValue(), 0, k});
            String reason = (String) tr.get("exit_reason");
            long exitT = ((Number) tr.get("exit_t")).longValue();
            if ("stop".equals(reason)) {
                schedule.add(new long[] {exitT + barMs, 1, k});
            } else if ("crossover".equals(reason)) {
                schedule.add(new long[] {exitT, 1, k});
            } else {
                // end of data: close in the window's last minute, so the tester reports the close price
                schedule.add(new long[] {MwS1Reference.nyMillis(endNy) - 60_000, 1, k});
            }
        }
        schedule.sort((a, b) -> a[0] != b[0] ? Long.compare(a[0], b[0]) : Long.compare(b[1], a[1]));
        console.getOut().println("TICKS_SCHEDULE version=" + version + " trades=" + barsTrades.size() + " events=" + schedule.size());
    }

    /** The tester accepts stop-loss prices in 0.1-pip steps only: the order's stop is the BARS stop rounded to the
     *  nearest 0.1 pip (at most 0.05 pip away). BARS-mode stops stay exact. */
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
    public void onTick(Instrument instrument, ITick tick) throws com.dukascopy.api.JFException {
        if (fillMode != FillMode.TICKS || instrument != this.instrument || barsTrades == null) {
            return;
        }
        while (nextEvent < schedule.size() && schedule.get(nextEvent)[0] <= tick.getTime()) {
            long[] ev = schedule.get(nextEvent++);
            int k = (int) ev[2];
            Map<String, Object> tr = barsTrades.get(k);
            if (ev[1] == 0) {
                int dir = ((Number) tr.get("dir")).intValue();
                double stop = orderStop(((Number) tr.get("stop")).doubleValue());
                double amount = units(dir == 1 ? tick.getAsk() : tick.getBid()) / 1_000_000.0;
                com.dukascopy.api.IEngine.OrderCommand cmd = dir == 1 ? com.dukascopy.api.IEngine.OrderCommand.BUY
                        : com.dukascopy.api.IEngine.OrderCommand.SELL;
                String label = "s2" + version.substring(3).toLowerCase() + "t" + (k + 1);
                orders.put(k, context.getEngine().submitOrder(label, instrument, cmd, amount, 0, 5, stop, 0));
            } else {
                IOrder o = orders.get(k);
                if (o != null && o.getState() == IOrder.State.FILLED) {
                    o.close();
                }
            }
        }
    }

    @Override public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) { }

    @Override
    public void onMessage(IMessage message) {
        if (fillMode != FillMode.TICKS || message.getOrder() == null) {
            return;
        }
        IOrder o = message.getOrder();
        Integer k = null;
        for (Map.Entry<Integer, IOrder> e : orders.entrySet()) {
            if (e.getValue() == o) {
                k = e.getKey();
            }
        }
        if (k == null) {
            return;
        }
        if (message.getType() == IMessage.Type.ORDER_FILL_OK) {
            fills.put(k, o.getOpenPrice());
        } else if (message.getType() == IMessage.Type.ORDER_CLOSE_OK) {
            logOrder(k, o, message.getReasons().contains(IMessage.Reason.ORDER_CLOSED_BY_SL) ? "stop" : "closed");
        }
    }

    private void logOrder(int k, IOrder o, String how) {
        Map<String, Object> tr = barsTrades.get(k);
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("ev", "tick_trade");
        e.put("version", version);
        e.put("id", k + 1);
        e.put("dir", tr.get("dir"));
        e.put("bars_entry_fill", tr.get("entry_fill"));
        e.put("bars_exit_fill", tr.get("exit_fill"));
        e.put("bars_exit_reason", tr.get("exit_reason"));
        e.put("bars_ret", tr.get("ret"));
        e.put("bars_swap", tr.get("swap"));
        e.put("bars_stop", tr.get("stop"));
        e.put("order_stop", orderStop(((Number) tr.get("stop")).doubleValue()));
        e.put("units", o.getAmount() * 1_000_000.0);
        e.put("fill_time", o.getFillTime());
        double fill = fills.getOrDefault(k, o.getOpenPrice());
        e.put("entry_fill", fill);
        e.put("close_time", o.getCloseTime());
        e.put("exit_fill", o.getClosePrice());
        e.put("closed_by", how);
        e.put("commission_usd", o.getCommissionInUSD());
        e.put("pnl_usd", o.getProfitLossInUSD());
        int dir = ((Number) tr.get("dir")).intValue();
        double gross = dir * Math.log(o.getClosePrice() / fill);
        e.put("gross", gross);
        e.put("ret_without_swap", gross - MwS1Reference.COMMISSION);
        tickLog.add(e);
    }

    @Override public void onAccount(IAccount account) { }

    @Override
    public void onStop() {
        if (fillMode != FillMode.TICKS || context == null) {
            return;
        }
        try {
            for (Map.Entry<Integer, IOrder> e : orders.entrySet()) {
                if (e.getValue().getState() == IOrder.State.FILLED) {
                    e.getValue().close();
                    logOrder(e.getKey(), e.getValue(), "end_of_window");
                }
            }
            try (PrintWriter w = MwS1Reference.writer(out)) {
                for (Map<String, Object> e : tickLog) {
                    w.println(MwS1Reference.Json.write(e));
                }
            }
            int filled = 0;
            for (IOrder o : orders.values()) {
                if (o.getFillTime() > 0) filled++;
            }
            context.getConsole().getOut().println("RUN_SUMMARY strategy=MwS2Reference mode=TICKS version=" + version
                    + " tf=" + timeframe + " bars_trades=" + barsTrades.size() + " orders=" + orders.size()
                    + " filled=" + filled + " logged=" + tickLog.size() + " out=" + out);
        } catch (Exception ex) {
            context.getConsole().getErr().println("TICKS_STOP_FAILED " + ex);
        }
    }

    // ------------------------------------------------------------------ command line
    public static void main(String[] args) throws Exception {
        if (args.length >= 2 && args[0].equals("selfcheck")) {
            int failed = SelfCheck.run(Paths.get(args[1]), System.out);
            System.exit(failed == 0 ? 0 : 1);
        } else if (args.length == 8 && args[0].equals("run")) {
            Run r = runFromCsv(args[1], args[2], args[3], args[4], args[5], args[6], args[7]);
            System.out.println("RUN_SUMMARY pair=" + args[2] + " tf=" + args[3] + " " + r.summary());
        } else {
            System.err.println("usage: selfcheck <vectorDir> | run <csvDir> <pair> <tf> <swapsCsv|-> <studyStartNY> <endNY> <out.jsonl>");
            System.exit(2);
        }
    }

    static Run runFromCsv(String csvDir, String pair, String tf, String swapsCsv, String studyStartNy, String endNy,
                          String outPath) throws IOException {
        MwS1Reference.Bars all = MwS1Reference.Bars.aggregate(MwS1Reference.Bars.filter(MwS1Reference.Bars.loadCsv(csvDir, pair)), tf);
        MwS1Reference.Bars b = all.before(MwS1Reference.nyMillis(endNy));
        double pip = pair.endsWith("JPY") ? 0.01 : 0.0001;
        MwS1Reference.Swaps swaps = swapsCsv.equals("-") ? MwS1Reference.Swaps.empty()
                : MwS1Reference.Swaps.fromCsv(Paths.get(swapsCsv), pip);
        long barMs = MwS1Reference.Bars.barMs(tf);
        long startMs = MwS1Reference.nyMillis(studyStartNy);
        int[] brk = Breakouts.fromS1(b, barMs, startMs, pair + " " + tf);
        Params p = new Params(20, 50, pair.endsWith("JPY") ? 1000 : 100_000, 20, 14, 3.0, startMs);
        Run r = S2.run(b, brk, p, swaps, barMs);
        try (PrintWriter w = MwS1Reference.writer(outPath)) {
            for (Map<String, Object> e : r.log()) {
                w.println(MwS1Reference.Json.write(e));
            }
        }
        return r;
    }

    // ------------------------------------------------------------------ breakouts
    static final class Breakouts {
        /** Per bar +1/-1/0 from the frozen S1 engine's "signal" events, with the two guard assertions. */
        static int[] fromS1(MwS1Reference.Bars b, long barMs, long studyStartMs, String label) {
            double[] theta = MwS1Reference.Theta.fromSigma(b.closes(), 100, 5.0);
            MwS1Reference.Result r = MwS1Reference.Engine.run(b, theta, MwS1Reference.Swaps.empty(), barMs, 60, 60, studyStartMs);
            return fromEvents(r.events, b.n, label);
        }

        static int[] fromEvents(List<Map<String, Object>> events, int n, String label) {
            int[] out = new int[n];
            for (Map<String, Object> e : events) {
                if (!"setup".equals(e.get("ev"))) {
                    continue;
                }
                int bar = ((Number) e.get("bar")).intValue();
                if ("discard".equals(e.get("kind")) && "position_open".equals(e.get("cause"))) {
                    throw new IllegalStateException(label + ": setup discarded because a position was open (bar " + bar + ")");
                }
                if (!"signal".equals(e.get("kind"))) {
                    continue;
                }
                String s = (String) e.get("setup");
                int d = s.equals("DB") || s.equals("IHS") ? 1 : -1;
                if (out[bar] == -d) {
                    throw new IllegalStateException(label + ": breakouts in both directions on bar " + bar);
                }
                out[bar] = d;
            }
            return out;
        }
    }

    // ------------------------------------------------------------------ S2 rules
    static final class Params {
        final int fast, slow, window, atrPeriod;
        final long scale;
        final double mult;
        final long studyStartMs;

        Params(int fast, int slow, long scale, int window, int atrPeriod, double mult, long studyStartMs) {
            this.fast = fast;
            this.slow = slow;
            this.scale = scale;
            this.window = window;
            this.atrPeriod = atrPeriod;
            this.mult = mult;
            this.studyStartMs = studyStartMs;
        }
    }

    static final class Run {
        final MwS1Reference.Bars b;
        final int[] brk;
        final double[] atr;
        final List<Map<String, Object>> cross = new ArrayList<>();
        final Map<String, List<Map<String, Object>>> trades = new LinkedHashMap<>();

        Run(MwS1Reference.Bars b, int[] brk, double[] atr) {
            this.b = b;
            this.brk = brk;
            this.atr = atr;
            for (String v : VERSIONS) {
                trades.put(v, new ArrayList<>());
            }
        }

        String summary() {
            int nb = 0;
            for (int x : brk) if (x != 0) nb++;
            int counted = 0;
            for (Map<String, Object> c : cross) if (Boolean.TRUE.equals(c.get("counted"))) counted++;
            return "breakouts=" + nb + " crossovers=" + cross.size() + " counted=" + counted + " trades_S2-0=" + trades.get("S2-0").size()
                    + " trades_S2-A=" + trades.get("S2-A").size() + " trades_S2-B=" + trades.get("S2-B").size();
        }

        /** Breakouts, crossovers and trades sorted by bar, then breakout, cross, trade; trades by version and id. */
        List<Map<String, Object>> log() {
            List<Object[]> rows = new ArrayList<>();
            for (int i = 0; i < brk.length; i++) {
                if (brk[i] != 0) {
                    Map<String, Object> e = new LinkedHashMap<>();
                    e.put("ev", "breakout");
                    e.put("bar", i);
                    e.put("dir", brk[i]);
                    e.put("t", b.t[i]);
                    rows.add(new Object[] {i, 0, "", 0, e});
                }
            }
            for (Map<String, Object> c : cross) {
                rows.add(new Object[] {c.get("bar"), 1, "", 0, c});
            }
            for (String v : VERSIONS) {
                for (Map<String, Object> tr : trades.get(v)) {
                    rows.add(new Object[] {tr.get("exit_bar"), 2, v, tr.get("id"), tr});
                }
            }
            rows.sort((x, y) -> {
                int c = Integer.compare((Integer) x[0], (Integer) y[0]);
                if (c == 0) c = Integer.compare((Integer) x[1], (Integer) y[1]);
                if (c == 0) c = ((String) x[2]).compareTo((String) y[2]);
                if (c == 0) c = Integer.compare((Integer) x[3], (Integer) y[3]);
                return c;
            });
            List<Map<String, Object>> out = new ArrayList<>();
            for (Object[] r : rows) {
                @SuppressWarnings("unchecked") Map<String, Object> e = (Map<String, Object>) r[4];
                out.add(e);
            }
            return out;
        }
    }

    static final class S2 {
        /** +1 if SMA fast is above SMA slow at bar t, -1 below, 0 equal; Integer.MIN_VALUE where undefined. */
        static int[] smaSign(double[] close, Params p) {
            int n = close.length;
            long[] prefix = new long[n + 1];
            for (int i = 0; i < n; i++) {
                prefix[i + 1] = prefix[i] + Math.round(close[i] * p.scale);
            }
            int[] sign = new int[n];
            Arrays.fill(sign, Integer.MIN_VALUE);
            for (int t = p.slow - 1; t < n; t++) {
                long sf = prefix[t + 1] - prefix[t + 1 - p.fast];
                long ss = prefix[t + 1] - prefix[t + 1 - p.slow];
                sign[t] = Long.signum(p.slow * sf - p.fast * ss);
            }
            return sign;
        }

        /** Wilder's ATR on bid bars: TR from bar 1; first value on bar `period`, the mean of TR 1..period. */
        static double[] atr(MwS1Reference.Bars b, int period) {
            double[] out = new double[b.n];
            Arrays.fill(out, Double.NaN);
            if (b.n <= period) {
                return out;
            }
            double[] tr = new double[b.n];
            for (int i = 1; i < b.n; i++) {
                double h = b.bid[i][1], l = b.bid[i][2], pc = b.bid[i - 1][3];
                tr[i] = Math.max(h - l, Math.max(Math.abs(h - pc), Math.abs(l - pc)));
            }
            double s = 0;
            for (int i = 1; i <= period; i++) {
                s += tr[i];
            }
            double a = s / period;
            out[period] = a;
            for (int i = period + 1; i < b.n; i++) {
                a = ((period - 1) * a + tr[i]) / period;
                out[i] = a;
            }
            return out;
        }

        static boolean accept(String version, int[] brk, int t, int dir, int window) {
            if (version.equals("S2-0")) {
                return true;
            }
            int latest = 0;
            boolean same = false;
            for (int i = Math.max(0, t - window + 1); i <= t; i++) {
                if (brk[i] != 0) {
                    latest = brk[i];
                    if (brk[i] == dir) same = true;
                }
            }
            return version.equals("S2-A") ? same : latest != -dir;
        }

        /** One version's ledger state. */
        static final class Ledger {
            final String version;
            Map<String, Object> pos;
            boolean pendingExit;
            int pendingDir;
            int pendingCross = -1;
            int nextId = 1;

            Ledger(String version) {
                this.version = version;
            }
        }

        static Run run(MwS1Reference.Bars b, int[] brk, Params p, MwS1Reference.Swaps swaps, long barMs) {
            int[] sign = smaSign(b.closes(), p);
            double[] atr = atr(b, p.atrPeriod);
            Run run = new Run(b, brk, atr);
            Ledger[] ledgers = new Ledger[VERSIONS.length];
            for (int k = 0; k < VERSIONS.length; k++) {
                ledgers[k] = new Ledger(VERSIONS[k]);
            }
            int lastCounted = 0;
            int n = b.n;
            for (int i = 0; i < n; i++) {
                for (Ledger lg : ledgers) {
                    // 1. fills at the open: the exit first, then the entry
                    if (lg.pendingExit) {
                        int d = (Integer) lg.pos.get("dir");
                        close(run, lg, i, d == 1 ? b.bid[i][0] : b.ask[i][0], "crossover", b.t[i], swaps);
                        lg.pendingExit = false;
                    }
                    if (lg.pendingCross >= 0) {
                        int d = lg.pendingDir, cb = lg.pendingCross;
                        double fill = d == 1 ? b.ask[i][0] : b.bid[i][0];
                        if (Double.isNaN(atr[cb])) {
                            throw new IllegalStateException("no ATR on crossover bar " + cb);
                        }
                        Map<String, Object> pos = new LinkedHashMap<>();
                        pos.put("dir", d);
                        pos.put("cross_bar", cb);
                        pos.put("entry_bar", i);
                        pos.put("entry_t", b.t[i]);
                        pos.put("entry_fill", fill);
                        pos.put("stop", fill - d * p.mult * atr[cb]);
                        lg.pos = pos;
                        lg.pendingCross = -1;
                    }
                    // 2. the stop, inside the bar
                    if (lg.pos != null) {
                        int d = (Integer) lg.pos.get("dir");
                        double stop = (Double) lg.pos.get("stop");
                        if (d == 1 && b.bid[i][2] < stop) {
                            close(run, lg, i, Math.min(stop, b.bid[i][0]), "stop", b.t[i], swaps);
                        } else if (d == -1 && b.ask[i][1] > stop) {
                            close(run, lg, i, Math.max(stop, b.ask[i][0]), "stop", b.t[i], swaps);
                        }
                    }
                }
                // 3. a crossover at the close
                if (i >= p.slow && sign[i - 1] != Integer.MIN_VALUE) {
                    int a = sign[i - 1], c = sign[i];
                    int d = c > 0 && a <= 0 ? 1 : (c < 0 && a >= 0 ? -1 : 0);
                    if (d != 0) {
                        Map<String, Object> e = new LinkedHashMap<>();
                        e.put("ev", "cross");
                        e.put("bar", i);
                        e.put("t", b.t[i]);
                        e.put("dir", d);
                        boolean counted = d != lastCounted;
                        e.put("counted", counted);
                        if (counted) {
                            lastCounted = d;
                            for (Ledger lg : ledgers) {
                                boolean ok = accept(lg.version, brk, i, d, p.window);
                                e.put(lg.version, ok);
                                if (lg.pos != null) {
                                    lg.pendingExit = true;
                                }
                                if (ok && b.t[i] >= p.studyStartMs && i + 1 < n) {
                                    lg.pendingDir = d;
                                    lg.pendingCross = i;
                                }
                            }
                        }
                        run.cross.add(e);
                    }
                }
            }
            for (Ledger lg : ledgers) {
                if (lg.pos != null) {
                    int last = n - 1;
                    int d = (Integer) lg.pos.get("dir");
                    close(run, lg, last, d == 1 ? b.bid[last][3] : b.ask[last][3], "end_of_data", b.t[last] + barMs, swaps);
                }
            }
            return run;
        }

        static void close(Run run, Ledger lg, int bar, double fill, String reason, long exitT, MwS1Reference.Swaps swaps) {
            Map<String, Object> pos = lg.pos;
            int d = (Integer) pos.get("dir");
            double entry = (Double) pos.get("entry_fill");
            double swap = swaps.held(d, (Long) pos.get("entry_t"), exitT);
            double gross = d * Math.log(fill / entry);
            Map<String, Object> tr = new LinkedHashMap<>();
            tr.put("ev", "trade");
            tr.put("version", lg.version);
            tr.put("id", lg.nextId++);
            tr.putAll(pos);
            tr.put("exit_bar", bar);
            tr.put("exit_t", exitT);
            tr.put("exit_fill", fill);
            tr.put("exit_reason", reason);
            tr.put("gross", gross);
            tr.put("swap", swap);
            tr.put("ret", gross - MwS1Reference.COMMISSION + swap);
            run.trades.get(lg.version).add(tr);
            lg.pos = null;
        }
    }

    // ------------------------------------------------------------------ self-check on the shared S2 vectors
    static final class SelfCheck {
        static int run(Path dir, java.io.PrintStream out) throws IOException {
            List<Path> files = new ArrayList<>();
            try (java.util.stream.Stream<Path> s = Files.list(dir)) {
                s.filter(f -> f.toString().endsWith(".json")).sorted().forEach(files::add);
            }
            int failed = 0;
            for (Path f : files) {
                @SuppressWarnings("unchecked")
                Map<String, Object> v = (Map<String, Object>) MwS1Reference.Json.parse(new String(Files.readAllBytes(f), StandardCharsets.UTF_8));
                String problem;
                try {
                    problem = check(v);
                } catch (RuntimeException e) {
                    problem = e.toString();
                }
                out.println("SELFCHECK " + v.get("name") + " " + (problem == null ? "pass" : "FAIL " + problem));
                if (problem != null) {
                    failed++;
                }
            }
            out.println("SELFCHECK_DONE vectors=" + files.size() + " failed=" + failed);
            return failed;
        }

        @SuppressWarnings("unchecked")
        static String check(Map<String, Object> v) {
            List<Object> rows = (List<Object>) v.get("bars");
            int n = rows.size();
            long[] t = new long[n];
            double[][] bid = new double[n][4];
            double[][] ask = new double[n][4];
            for (int i = 0; i < n; i++) {
                Map<String, Object> r = (Map<String, Object>) rows.get(i);
                t[i] = Instant.parse((String) r.get("t")).toEpochMilli();
                List<Object> bb = (List<Object>) r.get("bid");
                List<Object> aa = (List<Object>) r.get("ask");
                for (int k = 0; k < 4; k++) {
                    bid[i][k] = MwS1Reference.num(bb.get(k));
                    ask[i][k] = MwS1Reference.num(aa.get(k));
                }
            }
            double[] ones = new double[n];
            Arrays.fill(ones, 1.0);
            MwS1Reference.Bars b = new MwS1Reference.Bars(t, bid, ask, ones, ones.clone());
            int[] brk = new int[n];
            for (Object o : (List<Object>) v.get("breakouts")) {
                Map<String, Object> e = (Map<String, Object>) o;
                brk[(int) MwS1Reference.num(e.get("bar"))] = (int) MwS1Reference.num(e.get("dir"));
            }
            Map<String, Object> pm = (Map<String, Object>) v.get("params");
            Params p = new Params((int) MwS1Reference.num(pm.get("sma_fast")), (int) MwS1Reference.num(pm.get("sma_slow")),
                    (long) MwS1Reference.num(pm.get("price_scale")), (int) MwS1Reference.num(pm.get("window")),
                    (int) MwS1Reference.num(pm.get("atr_period")), MwS1Reference.num(pm.get("stop_atr_mult")),
                    MwS1Reference.nyMillis((String) pm.get("study_start_ny")));
            Run r = S2.run(b, brk, p, MwS1Reference.Swaps.empty(), 4 * 3_600_000L);
            Map<String, Object> exp = (Map<String, Object>) v.get("expected");

            List<Object> wantCross = (List<Object>) exp.get("crossovers");
            if (wantCross.size() != r.cross.size()) {
                return "crossovers: " + r.cross.size() + " != " + wantCross.size();
            }
            for (int k = 0; k < wantCross.size(); k++) {
                Map<String, Object> w = (Map<String, Object>) wantCross.get(k);
                Map<String, Object> g = r.cross.get(k);
                for (String key : new String[] {"bar", "dir"}) {
                    if (MwS1Reference.num(w.get(key)) != ((Number) g.get(key)).doubleValue()) return "crossover " + k + " " + key;
                }
                if (!w.get("counted").equals(g.get("counted"))) return "crossover " + k + " counted";
            }
            List<Object> wantDec = (List<Object>) exp.get("decisions");
            int k = 0;
            for (Map<String, Object> g : r.cross) {
                if (!Boolean.TRUE.equals(g.get("counted"))) continue;
                if (k >= wantDec.size()) return "extra decision at bar " + g.get("bar");
                Map<String, Object> w = (Map<String, Object>) wantDec.get(k++);
                if (MwS1Reference.num(w.get("bar")) != ((Number) g.get("bar")).doubleValue()) return "decision bar " + g.get("bar");
                for (String ver : VERSIONS) {
                    if (!w.get(ver).equals(g.get(ver))) return "decision " + ver + " at bar " + g.get("bar");
                }
            }
            if (k != wantDec.size()) return "decisions: " + k + " != " + wantDec.size();

            Map<String, Object> wantAtr = (Map<String, Object>) exp.get("atr");
            if (wantAtr != null) {
                for (Map.Entry<String, Object> e : wantAtr.entrySet()) {
                    double got = r.atr[Integer.parseInt(e.getKey())];
                    if (e.getValue() == null ? !Double.isNaN(got) : Math.abs(got - MwS1Reference.num(e.getValue())) > 1e-12) {
                        return "atr at bar " + e.getKey() + ": " + got;
                    }
                }
            }

            Map<String, Object> wantTrades = (Map<String, Object>) exp.get("trades");
            for (String ver : VERSIONS) {
                List<Object> w = (List<Object>) wantTrades.get(ver);
                List<Map<String, Object>> g = r.trades.get(ver);
                if (w.size() != g.size()) return ver + " trades: " + g.size() + " != " + w.size();
                for (int j = 0; j < w.size(); j++) {
                    Map<String, Object> wt = (Map<String, Object>) w.get(j);
                    Map<String, Object> gt = g.get(j);
                    for (String key : new String[] {"dir", "cross_bar", "entry_bar", "exit_bar"}) {
                        if (MwS1Reference.num(wt.get(key)) != ((Number) gt.get(key)).doubleValue()) return ver + " trade " + j + " " + key;
                    }
                    if (!wt.get("exit_reason").equals(gt.get("exit_reason"))) return ver + " trade " + j + " exit_reason";
                    for (String key : new String[] {"entry_fill", "stop", "exit_fill"}) {
                        if (Math.abs(MwS1Reference.num(wt.get(key)) - ((Number) gt.get(key)).doubleValue()) > 1e-9) return ver + " trade " + j + " " + key;
                    }
                    if (Math.abs(MwS1Reference.num(wt.get("ret")) - ((Number) gt.get("ret")).doubleValue()) > 1e-12) return ver + " trade " + j + " ret";
                }
            }
            return null;
        }
    }
}
