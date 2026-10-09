import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import com.dukascopy.api.IAccount;
import com.dukascopy.api.IBar;
import com.dukascopy.api.IConsole;
import com.dukascopy.api.IContext;
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IStrategy;
import com.dukascopy.api.ITick;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.Period;
import com.dukascopy.api.RequiresFullAccess;

/**
 * Java reference implementation of "S1, modified (directive v1)" (spec reference-validation),
 * written from the specs (market-data, swing-pattern-detection, trade-execution) and the readings
 * in tests/vectors/README.md, independently of the Python engine.
 *
 * Bars: JForex's own 15-minute bid/ask candles, exported to CSV (the study's bar source), filtered
 * and aggregated here. Fill mode BARS (default) keeps its own ledger with the bars-only fill model
 * and sends no orders. Every turning point, setup event and trade is logged as one JSON object per
 * line, in the shared format.
 *
 * Command line (no tester needed for BARS mode):
 *   selfcheck <vectorDir>
 *   run <csvDir> <pair> <15m|1h|4h|1d> <swapsCsv|-> <studyStartNY yyyy-MM-ddTHH:mm> <endNY yyyy-MM-ddTHH:mm, exclusive> <out.jsonl>
 *   dumpbars <csvDir> <pair> <15m|1h|4h|1d> <out.csv>
 * In the tester (HeadlessRunner strategy=MwS1Reference), BARS mode runs the self-check and then the
 * same run in onStart, and sends no orders.
 */
@RequiresFullAccess
public class MwS1Reference implements IStrategy {

    // ------------------------------------------------------------------ tester parameters
    public enum FillMode { BARS, TICKS }

    public Instrument instrument = Instrument.USDJPY;
    public FillMode fillMode = FillMode.BARS;
    public String timeframe = "4h";
    public String csvDir = "/media/mchiuminatto/sdisk/dukascopy";
    public String swapsCsv = "data/swaps/USDJPY_swaps.csv";
    public String vectorDir = "tests/vectors";
    public String studyStartNy = "2014-01-01T00:00";
    public String endNy = "2026-09-30T17:00";
    public String out = "outputs/validation/java_bars.jsonl";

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
            if (fillMode == FillMode.BARS) {
                Result r = runFromCsv(csvDir, instrument.name().replace("/", ""), timeframe, swapsCsv, studyStartNy, endNy, out);
                console.getOut().println("RUN_SUMMARY strategy=MwS1Reference mode=BARS pair=" + instrument.name()
                        + " tf=" + timeframe + " trades=" + r.trades.size() + " tps=" + r.tps.size() + " out=" + out);
                context.stop();
            } else {
                startTicks(console);
            }
        } catch (Exception e) {
            console.getErr().println("REFERENCE_FAILED " + e);
            e.printStackTrace(console.getErr());
            context.stop();
        }
    }

    // ------------------------------------------------------------------ TICKS mode
    /*
     * Entries depend only on bid closes, never on fills, so TICKS mode replays the BARS-mode trades of the
     * window with real tester orders: a market order at the first tick at or after the entry bar's open,
     * carrying a stop-loss order at the stop level (JForex checks a buy's stop against the bid and a sell's
     * against the ask); an opposite-turning-point or time exit closes the order at the first tick at or after
     * its exit bar's open; a stop is left to the tester. If a BARS stop has not triggered in the tester by the
     * end of the BARS stop bar, the order is closed at the first tick after it. Fill prices are captured
     * when the fill is confirmed, because the tester later shifts an order's open price to apply swaps. Orders still open at the end of the
     * window are closed on the last tick. Each order is logged with its fills, commission and USD P&L.
     */
    public double notionalUsd = 100_000;

    private final List<long[]> schedule = new ArrayList<>(); // {time, kind (0 entry, 1 exit), trade index}
    private List<Map<String, Object>> barsTrades;
    private final Map<Integer, com.dukascopy.api.IOrder> orders = new LinkedHashMap<>();
    private final List<Map<String, Object>> tickLog = new ArrayList<>();
    private final Map<Integer, Double> fills = new LinkedHashMap<>();
    private int nextEvent;
    private long lastTick;

    private void startTicks(IConsole console) throws IOException {
        String pair = instrument.name().replace("/", "");
        Result r = runFromCsv(csvDir, pair, timeframe, swapsCsv, studyStartNy, endNy, out.replace(".jsonl", "_bars.jsonl"));
        barsTrades = r.trades;
        for (int k = 0; k < barsTrades.size(); k++) {
            Map<String, Object> tr = barsTrades.get(k);
            schedule.add(new long[] {((Number) tr.get("entry_t")).longValue(), 0, k});
            String reason = (String) tr.get("exit_reason");
            long exitT = ((Number) tr.get("exit_t")).longValue();
            if ("stop".equals(reason)) {
                // the tester's own stop acts inside the bar; close only if it has not by the bar's end
                schedule.add(new long[] {exitT + Bars.barMs(timeframe), 1, k});
            } else if (!"end_of_data".equals(reason)) {
                schedule.add(new long[] {exitT, 1, k});
            }
        }
        // at the same time an exit goes before an entry
        schedule.sort((a, b) -> a[0] != b[0] ? Long.compare(a[0], b[0]) : Long.compare(b[1], a[1]));
        console.getOut().println("TICKS_SCHEDULE trades=" + barsTrades.size() + " events=" + schedule.size());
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
        lastTick = tick.getTime();
        while (nextEvent < schedule.size() && schedule.get(nextEvent)[0] <= tick.getTime()) {
            long[] ev = schedule.get(nextEvent++);
            int k = (int) ev[2];
            Map<String, Object> tr = barsTrades.get(k);
            if (ev[1] == 0) {
                int dir = ((Number) tr.get("dir")).intValue();
                double stop = ((Number) tr.get("stop")).doubleValue();
                double amount = units(dir == 1 ? tick.getAsk() : tick.getBid()) / 1_000_000.0;
                com.dukascopy.api.IEngine.OrderCommand cmd = dir == 1 ? com.dukascopy.api.IEngine.OrderCommand.BUY
                        : com.dukascopy.api.IEngine.OrderCommand.SELL;
                orders.put(k, context.getEngine().submitOrder("s1t" + (k + 1), instrument, cmd, amount, 0, 5, stop, 0));
            } else {
                com.dukascopy.api.IOrder o = orders.get(k);
                if (o != null && o.getState() == com.dukascopy.api.IOrder.State.FILLED) {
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
        com.dukascopy.api.IOrder o = message.getOrder();
        Integer k = null;
        for (Map.Entry<Integer, com.dukascopy.api.IOrder> e : orders.entrySet()) {
            if (e.getValue() == o) {
                k = e.getKey();
            }
        }
        if (k == null) {
            return;
        }
        if (message.getType() == IMessage.Type.ORDER_FILL_OK) {
            fills.put(k, o.getOpenPrice());
            return;
        }
        if (message.getType() != IMessage.Type.ORDER_CLOSE_OK) {
            return;
        }
        logOrder(k, o, message.getReasons().contains(IMessage.Reason.ORDER_CLOSED_BY_SL) ? "stop" : "closed");
    }

    private void logOrder(int k, com.dukascopy.api.IOrder o, String how) {
        Map<String, Object> tr = barsTrades.get(k);
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("ev", "tick_trade");
        e.put("id", k + 1);
        e.put("dir", tr.get("dir"));
        e.put("bars_entry_fill", tr.get("entry_fill"));
        e.put("bars_exit_fill", tr.get("exit_fill"));
        e.put("bars_exit_reason", tr.get("exit_reason"));
        e.put("bars_ret", tr.get("ret"));
        e.put("bars_swap", tr.get("swap"));
        e.put("units", o.getAmount() * 1_000_000.0);
        e.put("fill_time", o.getFillTime());
        double fill = fills.getOrDefault(k, o.getOpenPrice());
        e.put("entry_fill", fill);
        e.put("open_price_after_swaps", o.getOpenPrice());
        e.put("close_time", o.getCloseTime());
        e.put("exit_fill", o.getClosePrice());
        e.put("closed_by", how);
        e.put("commission_usd", o.getCommissionInUSD());
        e.put("pnl_usd", o.getProfitLossInUSD());
        int dir = ((Number) tr.get("dir")).intValue();
        double gross = dir * Math.log(o.getClosePrice() / fill);
        e.put("gross", gross);
        e.put("ret_without_swap", gross - COMMISSION);
        tickLog.add(e);
    }

    @Override public void onAccount(IAccount account) { }

    @Override
    public void onStop() {
        if (fillMode != FillMode.TICKS || context == null) {
            return;
        }
        try {
            for (Map.Entry<Integer, com.dukascopy.api.IOrder> e : orders.entrySet()) {
                com.dukascopy.api.IOrder o = e.getValue();
                if (o.getState() == com.dukascopy.api.IOrder.State.FILLED) {
                    o.close();
                    logOrder(e.getKey(), o, "end_of_window");
                }
            }
            try (PrintWriter w = writer(out)) {
                for (Map<String, Object> e : tickLog) {
                    w.println(Json.write(e));
                }
            }
            int opened = 0;
            for (com.dukascopy.api.IOrder o : orders.values()) {
                if (o.getFillTime() > 0) opened++;
            }
            context.getConsole().getOut().println("RUN_SUMMARY strategy=MwS1Reference mode=TICKS pair=" + instrument.name()
                    + " tf=" + timeframe + " bars_trades=" + barsTrades.size() + " orders=" + orders.size()
                    + " filled=" + opened + " logged=" + tickLog.size() + " out=" + out);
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
            Result r = runFromCsv(args[1], args[2], args[3], args[4], args[5], args[6], args[7]);
            System.out.println("RUN_SUMMARY pair=" + args[2] + " tf=" + args[3] + " trades=" + r.trades.size() + " tps=" + r.tps.size());
        } else if (args.length == 5 && args[0].equals("dumpbars")) {
            Bars b = Bars.aggregate(Bars.filter(Bars.loadCsv(args[1], args[2])), args[3]);
            try (PrintWriter w = writer(args[4])) {
                w.println("time_ms,bid_open,bid_high,bid_low,bid_close,ask_open,ask_high,ask_low,ask_close");
                for (int i = 0; i < b.n; i++) {
                    w.println(b.t[i] + "," + b.bid[i][0] + "," + b.bid[i][1] + "," + b.bid[i][2] + "," + b.bid[i][3] + ","
                            + b.ask[i][0] + "," + b.ask[i][1] + "," + b.ask[i][2] + "," + b.ask[i][3]);
                }
            }
            System.out.println("DUMPED bars=" + b.n + " out=" + args[4]);
        } else {
            System.err.println("usage: selfcheck <vectorDir> | run <csvDir> <pair> <tf> <swapsCsv|-> <studyStartNY> <endNY> <out.jsonl> | dumpbars <csvDir> <pair> <tf> <out.csv>");
            System.exit(2);
        }
    }

    static Result runFromCsv(String csvDir, String pair, String tf, String swapsCsv, String studyStartNy, String endNy,
                             String outPath) throws IOException {
        Bars all = Bars.aggregate(Bars.filter(Bars.loadCsv(csvDir, pair)), tf);
        Bars b = all.before(nyMillis(endNy));
        double pip = pair.endsWith("JPY") ? 0.01 : 0.0001;
        Swaps swaps = swapsCsv.equals("-") ? Swaps.empty() : Swaps.fromCsv(Paths.get(swapsCsv), pip);
        double[] theta = Theta.fromSigma(b.closes(), 100, 5.0);
        Result r = Engine.run(b, theta, swaps, Bars.barMs(tf), 60, 60, nyMillis(studyStartNy));
        try (PrintWriter w = writer(outPath)) {
            for (Map<String, Object> e : r.events) {
                w.println(Json.write(e));
            }
        }
        return r;
    }

    static PrintWriter writer(String path) throws IOException {
        File f = new File(path);
        if (f.getParentFile() != null) {
            f.getParentFile().mkdirs();
        }
        return new PrintWriter(new OutputStreamWriter(new FileOutputStream(f), StandardCharsets.UTF_8));
    }

    static final ZoneId NY = ZoneId.of("America/New_York");

    static long nyMillis(String localNy) {
        return ZonedDateTime.of(LocalDateTime.parse(localNy), NY).toInstant().toEpochMilli();
    }

    // ------------------------------------------------------------------ bars
    /** Bars of one pair and timeframe: open time (UTC ms), bid and ask open/high/low/close, volumes. */
    static final class Bars {
        final int n;
        final long[] t;
        final double[][] bid;
        final double[][] ask;
        final double[] bidVol;
        final double[] askVol;

        Bars(long[] t, double[][] bid, double[][] ask, double[] bidVol, double[] askVol) {
            this.n = t.length;
            this.t = t;
            this.bid = bid;
            this.ask = ask;
            this.bidVol = bidVol;
            this.askVol = askVol;
        }

        double[] closes() {
            double[] c = new double[n];
            for (int i = 0; i < n; i++) {
                c[i] = bid[i][3];
            }
            return c;
        }

        /** Bars opening before endExclusive. */
        Bars before(long endExclusive) {
            int k = 0;
            while (k < n && t[k] < endExclusive) {
                k++;
            }
            return new Bars(Arrays.copyOf(t, k), Arrays.copyOf(bid, k), Arrays.copyOf(ask, k),
                    Arrays.copyOf(bidVol, k), Arrays.copyOf(askVol, k));
        }

        static long barMs(String tf) {
            switch (tf) {
                case "15m": return 15 * 60_000L;
                case "1h": return 3_600_000L;
                case "4h": return 4 * 3_600_000L;
                case "1d": return 86_400_000L;
                default: throw new IllegalArgumentException("timeframe " + tf);
            }
        }

        private static final DateTimeFormatter CSV_TIME = DateTimeFormatter.ofPattern("yyyy.MM.dd HH:mm:ss", Locale.ROOT);

        /** The JForex 15-minute export of one pair: {PAIR}_15 Mins_{Bid|Ask}_*.csv in csvDir. */
        static Bars loadCsv(String csvDir, String pair) throws IOException {
            List<double[]> b = readSide(find(csvDir, pair, "Bid"));
            List<double[]> a = readSide(find(csvDir, pair, "Ask"));
            if (b.size() != a.size()) {
                throw new IllegalStateException(pair + ": bid and ask have different bar counts");
            }
            int n = b.size();
            long[] t = new long[n];
            double[][] bid = new double[n][4];
            double[][] ask = new double[n][4];
            double[] bv = new double[n];
            double[] av = new double[n];
            for (int i = 0; i < n; i++) {
                double[] x = b.get(i);
                double[] y = a.get(i);
                if (x[0] != y[0]) {
                    throw new IllegalStateException(pair + ": bid and ask bar times differ at row " + i);
                }
                t[i] = (long) x[0];
                bid[i] = new double[] {x[1], x[2], x[3], x[4]};
                ask[i] = new double[] {y[1], y[2], y[3], y[4]};
                bv[i] = x[5];
                av[i] = y[5];
            }
            return new Bars(t, bid, ask, bv, av);
        }

        private static Path find(String dir, String pair, String side) throws IOException {
            String prefix = pair + "_15 Mins_" + side + "_";
            try (java.util.stream.Stream<Path> s = Files.list(Paths.get(dir))) {
                List<Path> hits = new ArrayList<>();
                s.filter(p -> p.getFileName().toString().startsWith(prefix) && p.toString().endsWith(".csv")).forEach(hits::add);
                if (hits.size() != 1) {
                    throw new IllegalStateException("expected one " + prefix + "*.csv in " + dir + ", found " + hits.size());
                }
                return hits.get(0);
            }
        }

        private static List<double[]> readSide(Path p) throws IOException {
            List<double[]> rows = new ArrayList<>();
            try (BufferedReader r = Files.newBufferedReader(p, StandardCharsets.UTF_8)) {
                String header = r.readLine();
                if (header == null || !header.startsWith("Time (UTC),Open,High,Low,Close,Volume")) {
                    throw new IllegalStateException(p + ": unexpected header " + header);
                }
                String line;
                long prev = Long.MIN_VALUE;
                while ((line = r.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    String[] f = line.split(",");
                    long ms = LocalDateTime.parse(f[0], CSV_TIME).toInstant(ZoneOffset.UTC).toEpochMilli();
                    if (ms <= prev) {
                        throw new IllegalStateException(p + ": times not increasing at " + f[0]);
                    }
                    prev = ms;
                    rows.add(new double[] {ms, Double.parseDouble(f[1]), Double.parseDouble(f[2]), Double.parseDouble(f[3]),
                            Double.parseDouble(f[4]), Double.parseDouble(f[5].trim())});
                }
            }
            return rows;
        }

        /** Weekend: open time from Friday 17:00 to Sunday 17:00 New York. */
        static boolean weekend(long ms) {
            ZonedDateTime z = Instant.ofEpochMilli(ms).atZone(NY);
            int dow = z.getDayOfWeek().getValue(); // 1 = Monday .. 7 = Sunday
            int h = z.getHour();
            return (dow == 5 && h >= 17) || dow == 6 || (dow == 7 && h < 17);
        }

        /** Drop weekend bars and bars with zero volume on either side. */
        static Bars filter(Bars in) {
            List<Integer> keep = new ArrayList<>();
            for (int i = 0; i < in.n; i++) {
                if (!weekend(in.t[i]) && in.bidVol[i] > 0 && in.askVol[i] > 0) {
                    keep.add(i);
                }
            }
            int n = keep.size();
            long[] t = new long[n];
            double[][] bid = new double[n][];
            double[][] ask = new double[n][];
            double[] bv = new double[n];
            double[] av = new double[n];
            for (int k = 0; k < n; k++) {
                int i = keep.get(k);
                t[k] = in.t[i];
                bid[k] = in.bid[i];
                ask[k] = in.ask[i];
                bv[k] = in.bidVol[i];
                av[k] = in.askVol[i];
            }
            return new Bars(t, bid, ask, bv, av);
        }

        /** UTC start of the timeframe bar containing a 15-minute bar opening at ms. */
        static long bucket(long ms, String tf) {
            switch (tf) {
                case "15m":
                    return ms;
                case "1h":
                    return ms - Math.floorMod(ms, 3_600_000L);
                case "4h": {
                    LocalDateTime local = Instant.ofEpochMilli(ms).atZone(NY).toLocalDateTime().withMinute(0).withSecond(0).withNano(0);
                    int back = Math.floorMod(local.getHour() - 17, 4);
                    return ZonedDateTime.of(local.minusHours(back), NY).toInstant().toEpochMilli(); // overlap: earlier offset
                }
                case "1d": {
                    LocalDateTime local = Instant.ofEpochMilli(ms).atZone(NY).toLocalDateTime();
                    LocalDate day = local.minusHours(17).toLocalDate();
                    return ZonedDateTime.of(day.atTime(17, 0), NY).toInstant().toEpochMilli();
                }
                default:
                    throw new IllegalArgumentException("timeframe " + tf);
            }
        }

        /** First open, max high, min low, last close per side, per timeframe bar (filtered 15-minute input). */
        static Bars aggregate(Bars in, String tf) {
            if (tf.equals("15m")) {
                return in;
            }
            List<long[]> keys = new ArrayList<>();
            List<double[][]> rows = new ArrayList<>();
            long cur = Long.MIN_VALUE;
            double[] b = null;
            double[] a = null;
            double bv = 0;
            double av = 0;
            List<Double> bvs = new ArrayList<>();
            List<Double> avs = new ArrayList<>();
            for (int i = 0; i < in.n; i++) {
                long k = bucket(in.t[i], tf);
                if (k != cur) {
                    if (b != null) {
                        keys.add(new long[] {cur});
                        rows.add(new double[][] {b, a});
                        bvs.add(bv);
                        avs.add(av);
                    }
                    if (k < cur) {
                        throw new IllegalStateException("bars out of order at " + in.t[i]);
                    }
                    cur = k;
                    b = in.bid[i].clone();
                    a = in.ask[i].clone();
                    bv = 0;
                    av = 0;
                } else {
                    b[1] = Math.max(b[1], in.bid[i][1]);
                    b[2] = Math.min(b[2], in.bid[i][2]);
                    b[3] = in.bid[i][3];
                    a[1] = Math.max(a[1], in.ask[i][1]);
                    a[2] = Math.min(a[2], in.ask[i][2]);
                    a[3] = in.ask[i][3];
                }
                bv += in.bidVol[i];
                av += in.askVol[i];
            }
            if (b != null) {
                keys.add(new long[] {cur});
                rows.add(new double[][] {b, a});
                bvs.add(bv);
                avs.add(av);
            }
            int n = keys.size();
            long[] t = new long[n];
            double[][] bid = new double[n][];
            double[][] ask = new double[n][];
            double[] bvol = new double[n];
            double[] avol = new double[n];
            for (int i = 0; i < n; i++) {
                t[i] = keys.get(i)[0];
                bid[i] = rows.get(i)[0];
                ask[i] = rows.get(i)[1];
                bvol[i] = bvs.get(i);
                avol[i] = avs.get(i);
            }
            return new Bars(t, bid, ask, bvol, avol);
        }
    }

    // ------------------------------------------------------------------ θ
    static final class Theta {
        /** θ_t = mult x sample sd of the `window` log returns ending at bar t (NaN before bar `window`).
         *  Sums run oldest to newest: first the mean, then the squared deviations. */
        static double[] fromSigma(double[] close, int window, double mult) {
            int n = close.length;
            double[] out = new double[n];
            Arrays.fill(out, Double.NaN);
            if (n <= window) {
                return out;
            }
            double[] r = new double[n];
            for (int i = 1; i < n; i++) {
                r[i] = Math.log(close[i]) - Math.log(close[i - 1]);
            }
            for (int t = window; t < n; t++) {
                double sum = 0;
                for (int j = t - window + 1; j <= t; j++) {
                    sum += r[j];
                }
                double mean = sum / window;
                double ss = 0;
                for (int j = t - window + 1; j <= t; j++) {
                    double d = r[j] - mean;
                    ss += d * d;
                }
                out[t] = mult * Math.sqrt(ss / (window - 1));
            }
            return out;
        }
    }

    // ------------------------------------------------------------------ turning points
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

    static final class Detector {
        /** Confirmed turning points on bid highs/lows/closes with θ read at the extreme bar. */
        static List<Tp> detect(Bars b, double[] theta) {
            List<Tp> tps = new ArrayList<>();
            int start = -1;
            for (int i = 0; i < b.n; i++) {
                if (!Double.isNaN(theta[i])) {
                    start = i;
                    break;
                }
            }
            if (start < 0) {
                return tps;
            }
            // two-sided search first
            double hi = b.bid[start][1];
            int hiBar = start;
            double lo = b.bid[start][2];
            int loBar = start;
            char seek = 'B';
            double run = Double.NaN;
            int runBar = -1;
            for (int i = start; i < b.n; i++) {
                double logC = Math.log(b.bid[i][3]);
                if (seek == 'B') {
                    if (i > start) {
                        if (b.bid[i][1] > hi) { hi = b.bid[i][1]; hiBar = i; }
                        if (b.bid[i][2] < lo) { lo = b.bid[i][2]; loBar = i; }
                    }
                    boolean high = Math.log(hi) - logC >= theta[hiBar];
                    boolean low = logC - Math.log(lo) >= theta[loBar];
                    if (high && low) {
                        if (hiBar <= loBar) { low = false; } else { high = false; }
                    }
                    if (high) {
                        tps.add(new Tp('H', hi, hiBar, i));
                        seek = 'L';
                        runBar = argExtreme(b, hiBar + 1, i, false);
                        run = runBar < 0 ? Double.NaN : b.bid[runBar][2];
                    } else if (low) {
                        tps.add(new Tp('L', lo, loBar, i));
                        seek = 'H';
                        runBar = argExtreme(b, loBar + 1, i, true);
                        run = runBar < 0 ? Double.NaN : b.bid[runBar][1];
                    }
                    continue;
                }
                if (seek == 'H') {
                    if (runBar < 0 || b.bid[i][1] > run) { run = b.bid[i][1]; runBar = i; }
                    if (Math.log(run) - logC >= theta[runBar]) {
                        tps.add(new Tp('H', run, runBar, i));
                        seek = 'L';
                        int from = runBar + 1;
                        runBar = argExtreme(b, from, i, false);
                        run = runBar < 0 ? Double.NaN : b.bid[runBar][2];
                    }
                } else {
                    if (runBar < 0 || b.bid[i][2] < run) { run = b.bid[i][2]; runBar = i; }
                    if (logC - Math.log(run) >= theta[runBar]) {
                        tps.add(new Tp('L', run, runBar, i));
                        seek = 'H';
                        int from = runBar + 1;
                        runBar = argExtreme(b, from, i, true);
                        run = runBar < 0 ? Double.NaN : b.bid[runBar][1];
                    }
                }
            }
            return tps;
        }

        /** First bar in [from, to] with the highest bid high (high=true) or lowest bid low; -1 if empty. */
        private static int argExtreme(Bars b, int from, int to, boolean high) {
            int best = -1;
            for (int i = from; i <= to; i++) {
                if (best < 0 || (high ? b.bid[i][1] > b.bid[best][1] : b.bid[i][2] < b.bid[best][2])) {
                    best = i;
                }
            }
            return best;
        }
    }

    // ------------------------------------------------------------------ swaps
    static final class Swaps {
        final long[] t;
        final double[] lng;
        final double[] sht;

        Swaps(long[] t, double[] lng, double[] sht) {
            this.t = t;
            this.lng = lng;
            this.sht = sht;
        }

        static Swaps empty() {
            return new Swaps(new long[0], new double[0], new double[0]);
        }

        /** Swap table CSV (time_ms, ..., long_pips, short_pips, ref_bid): return per rollover = pips x pip / ref_bid. */
        static Swaps fromCsv(Path p, double pip) throws IOException {
            List<String> lines = Files.readAllLines(p, StandardCharsets.UTF_8);
            String[] h = lines.get(0).split(",");
            int it = idx(h, "time_ms"), il = idx(h, "long_pips"), is = idx(h, "short_pips"), ir = idx(h, "ref_bid");
            int n = lines.size() - 1;
            long[] t = new long[n];
            double[] l = new double[n];
            double[] s = new double[n];
            for (int i = 0; i < n; i++) {
                String[] f = lines.get(i + 1).split(",");
                t[i] = Long.parseLong(f[it]);
                double ref = Double.parseDouble(f[ir]);
                l[i] = Double.parseDouble(f[il]) * pip / ref;
                s[i] = Double.parseDouble(f[is]) * pip / ref;
            }
            return new Swaps(t, l, s);
        }

        static Swaps fromVector(List<Object> rows, double pip) {
            int n = rows.size();
            long[] t = new long[n];
            double[] l = new double[n];
            double[] s = new double[n];
            for (int i = 0; i < n; i++) {
                @SuppressWarnings("unchecked") Map<String, Object> r = (Map<String, Object>) rows.get(i);
                t[i] = Instant.parse((String) r.get("t")).toEpochMilli();
                double ref = num(r.get("ref_bid"));
                l[i] = num(r.get("long_pips")) * pip / ref;
                s[i] = num(r.get("short_pips")) * pip / ref;
            }
            return new Swaps(t, l, s);
        }

        private static int idx(String[] h, String name) {
            for (int i = 0; i < h.length; i++) {
                if (h[i].equals(name)) {
                    return i;
                }
            }
            throw new IllegalStateException("swap table lacks column " + name);
        }

        /** Sum over rollovers R with entryT < R <= exitT. */
        double held(int dir, long entryT, long exitT) {
            double sum = 0;
            for (int i = 0; i < t.length; i++) {
                if (t[i] > entryT && t[i] <= exitT) {
                    sum += dir == 1 ? lng[i] : sht[i];
                }
            }
            return sum;
        }
    }

    // ------------------------------------------------------------------ setups and ledger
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

    static final class Result {
        final List<Tp> tps;
        final List<Map<String, Object>> events = new ArrayList<>();
        final List<Map<String, Object>> trades = new ArrayList<>();

        Result(List<Tp> tps) {
            this.tps = tps;
        }
    }

    static final double COMMISSION = 2 * 18 / 1_000_000.0;

    static final class Engine {
        static Result run(Bars b, double[] theta, Swaps swaps, long barMs, int expiryBars, int timeStopBars, long studyStartMs) {
            List<Tp> tps = Detector.detect(b, theta);
            Tp[] tpAt = new Tp[b.n];
            int[] tpIdx = new int[b.n];
            for (int k = 0; k < tps.size(); k++) {
                tpAt[tps.get(k).confirmBar] = tps.get(k);
                tpIdx[tps.get(k).confirmBar] = k;
            }
            Result res = new Result(tps);
            Ledger led = new Ledger(b, swaps, res);
            List<Setup> active = new ArrayList<>();
            int nextId = 1;
            String pendingExit = null;
            Setup pendingEntry = null;
            int pendingSignalBar = -1;

            for (int i = 0; i < b.n; i++) {
                // fills at the open: exit first, then entry
                if (pendingExit != null) {
                    led.close(i, led.dir == 1 ? b.bid[i][0] : b.ask[i][0], pendingExit, b.t[i]);
                    pendingExit = null;
                }
                if (pendingEntry != null) {
                    led.open(pendingEntry, pendingSignalBar, i, pendingEntry.dir == 1 ? b.ask[i][0] : b.bid[i][0]);
                    pendingEntry = null;
                }
                // stop inside the bar
                boolean exitTriggered = false;
                if (led.open) {
                    if (led.dir == 1 && b.bid[i][2] < led.stop) {
                        led.close(i, Math.min(led.stop, b.bid[i][0]), "stop", b.t[i]);
                        exitTriggered = true;
                    } else if (led.dir == -1 && b.ask[i][1] > led.stop) {
                        led.close(i, Math.max(led.stop, b.ask[i][0]), "stop", b.t[i]);
                        exitTriggered = true;
                    }
                }
                // turning point at the close
                Tp tp = tpAt[i];
                if (tp != null) {
                    Map<String, Object> e = new LinkedHashMap<>();
                    e.put("ev", "tp");
                    e.put("type", String.valueOf(tp.type));
                    e.put("price", tp.price);
                    e.put("extreme_bar", tp.extremeBar);
                    e.put("confirm_bar", tp.confirmBar);
                    e.put("extreme_t", b.t[tp.extremeBar]);
                    e.put("confirm_t", b.t[i]);
                    res.events.add(e);
                }
                // exits decided at the close
                if (led.open) {
                    char opposite = led.dir == 1 ? 'H' : 'L';
                    if (tp != null && tp.type == opposite) {
                        pendingExit = "opposite_tp";
                    } else if (i == led.entryBar + timeStopBars - 1) {
                        pendingExit = "time";
                    }
                    if (pendingExit != null) {
                        exitTriggered = true;
                    }
                }
                boolean positionOpen = led.open && !exitTriggered;
                double close = b.bid[i][3];
                // cancellations of earlier setups
                List<Setup> kept = new ArrayList<>();
                for (Setup s : active) {
                    boolean beyondStop = s.dir == 1 ? close < s.stop : close > s.stop;
                    if (beyondStop) {
                        setupEvent(res, b, i, "cancel", s, "stop_close");
                    } else if (tp != null) {
                        setupEvent(res, b, i, "cancel", s, "new_tp");
                    } else {
                        kept.add(s);
                    }
                }
                active = kept;
                // activations: doubles before head-and-shoulders
                if (tp != null) {
                    List<Setup> fresh = shapes(tps, tpIdx[i], theta[tp.extremeBar], i);
                    for (Setup proto : fresh) {
                        Setup s = new Setup(nextId++, proto.kind, proto.dir, proto.neckline, proto.stop, i);
                        if (positionOpen) {
                            setupEvent(res, b, i, "discard", s, "position_open");
                        } else {
                            setupEvent(res, b, i, "activate", s, null);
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
                        setupEvent(res, b, i, "discard", sig.get(k), "not_taken");
                    }
                    if (i + 1 >= b.n) {
                        setupEvent(res, b, i, "signal", taken, "end_of_data");
                    } else if (b.t[i + 1] < studyStartMs) {
                        setupEvent(res, b, i, "signal", taken, "before_study");
                    } else {
                        setupEvent(res, b, i, "signal", taken, null);
                        pendingEntry = taken;
                        pendingSignalBar = i;
                    }
                    active.removeAll(sig);
                }
                kept = new ArrayList<>();
                for (Setup s : active) {
                    if (i - s.activationBar + 1 >= expiryBars) {
                        setupEvent(res, b, i, "cancel", s, "expiry");
                    } else {
                        kept.add(s);
                    }
                }
                active = kept;
            }
            if (led.open) {
                int last = b.n - 1;
                led.close(last, led.dir == 1 ? b.bid[last][3] : b.ask[last][3], "end_of_data", b.t[last] + barMs);
            }
            return res;
        }

        /** Setups completed by turning point k (the just-confirmed one), θ at its extreme bar. */
        static List<Setup> shapes(List<Tp> tps, int k, double theta, int bar) {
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

        static void setupEvent(Result res, Bars b, int bar, String kind, Setup s, String cause) {
            Map<String, Object> e = new LinkedHashMap<>();
            e.put("ev", "setup");
            e.put("kind", kind);
            e.put("setup", s.kind);
            e.put("id", s.id);
            e.put("bar", bar);
            e.put("t", b.t[bar]);
            e.put("neckline", s.neckline);
            e.put("stop", s.stop);
            if (cause != null) {
                e.put("cause", cause);
            }
            res.events.add(e);
        }
    }

    /** The single position of the BARS-mode ledger. */
    static final class Ledger {
        final Bars b;
        final Swaps swaps;
        final Result res;
        boolean open;
        String setup;
        int dir;
        int signalBar;
        int entryBar;
        double entryFill;
        double stop;

        Ledger(Bars b, Swaps swaps, Result res) {
            this.b = b;
            this.swaps = swaps;
            this.res = res;
        }

        void open(Setup s, int signalBar, int bar, double fill) {
            open = true;
            setup = s.kind;
            dir = s.dir;
            this.signalBar = signalBar;
            entryBar = bar;
            entryFill = fill;
            stop = s.stop;
        }

        void close(int exitBar, double fill, String reason, long exitT) {
            double swap = swaps.held(dir, b.t[entryBar], exitT);
            double gross = dir * Math.log(fill / entryFill);
            Map<String, Object> tr = new LinkedHashMap<>();
            tr.put("ev", "trade");
            tr.put("id", res.trades.size() + 1);
            tr.put("setup", setup);
            tr.put("dir", dir);
            tr.put("signal_bar", signalBar);
            tr.put("entry_bar", entryBar);
            tr.put("entry_t", b.t[entryBar]);
            tr.put("entry_fill", entryFill);
            tr.put("stop", stop);
            tr.put("exit_bar", exitBar);
            tr.put("exit_t", exitT);
            tr.put("exit_fill", fill);
            tr.put("exit_reason", reason);
            tr.put("gross", gross);
            tr.put("swap", swap);
            tr.put("ret", gross - COMMISSION + swap);
            res.trades.add(tr);
            res.events.add(tr);
            open = false;
        }
    }

    // ------------------------------------------------------------------ self-check on the shared vectors
    static final class SelfCheck {
        static int run(Path dir, java.io.PrintStream out) throws IOException {
            List<Path> files = new ArrayList<>();
            try (java.util.stream.Stream<Path> s = Files.list(dir)) {
                s.filter(p -> p.toString().endsWith(".json")).sorted().forEach(files::add);
            }
            int failed = 0;
            for (Path f : files) {
                @SuppressWarnings("unchecked")
                Map<String, Object> v = (Map<String, Object>) Json.parse(new String(Files.readAllBytes(f), StandardCharsets.UTF_8));
                String problem = check(v);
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
                    bid[i][k] = num(bb.get(k));
                    ask[i][k] = num(aa.get(k));
                }
            }
            double[] ones = new double[n];
            Arrays.fill(ones, 1.0);
            Bars b = new Bars(t, bid, ask, ones, ones.clone());
            Map<String, Object> p = (Map<String, Object>) v.get("params");
            double[] theta;
            if (p.get("theta_series") != null) {
                List<Object> ts = (List<Object>) p.get("theta_series");
                theta = new double[n];
                for (int i = 0; i < n; i++) {
                    theta[i] = ts.get(i) == null ? Double.NaN : num(ts.get(i));
                }
            } else if (p.get("theta") != null) {
                theta = new double[n];
                Arrays.fill(theta, num(p.get("theta")));
            } else {
                theta = Theta.fromSigma(b.closes(), (int) num(p.get("sigma_window")), num(p.get("theta_mult")));
            }
            double pip = num(v.get("pip"));
            Swaps swaps = Swaps.fromVector((List<Object>) v.get("swaps"), pip);
            Result r = Engine.run(b, theta, swaps, 4 * 3_600_000L, (int) num(p.get("setup_expiry_bars")),
                    (int) num(p.get("time_stop_bars")), nyMillis((String) p.get("study_start_ny")));
            Map<String, Object> exp = (Map<String, Object>) v.get("expected");

            Map<String, Object> thetas = (Map<String, Object>) exp.get("theta");
            if (thetas != null) {
                for (Map.Entry<String, Object> e : thetas.entrySet()) {
                    double want = num(e.getValue());
                    double got = theta[Integer.parseInt(e.getKey())];
                    if (Math.abs(got - want) > 1e-12 * Math.abs(want)) {
                        return "theta at " + e.getKey() + ": " + got + " != " + want;
                    }
                }
            }
            List<Object> wantTps = (List<Object>) exp.get("turning_points");
            if (wantTps.size() != r.tps.size()) {
                return "turning points: " + r.tps.size() + " != " + wantTps.size();
            }
            for (int k = 0; k < wantTps.size(); k++) {
                Map<String, Object> w = (Map<String, Object>) wantTps.get(k);
                Tp g = r.tps.get(k);
                if (!w.get("type").equals(String.valueOf(g.type)) || num(w.get("price")) != g.price
                        || (int) num(w.get("extreme_bar")) != g.extremeBar || (int) num(w.get("confirm_bar")) != g.confirmBar) {
                    return "turning point " + k;
                }
            }
            List<Map<String, Object>> gotSetups = new ArrayList<>();
            for (Map<String, Object> e : r.events) {
                if ("setup".equals(e.get("ev"))) {
                    gotSetups.add(e);
                }
            }
            List<Object> wantSetups = (List<Object>) exp.get("setup_events");
            if (wantSetups.size() != gotSetups.size()) {
                return "setup events: " + gotSetups.size() + " != " + wantSetups.size();
            }
            for (int k = 0; k < wantSetups.size(); k++) {
                Map<String, Object> w = (Map<String, Object>) wantSetups.get(k);
                Map<String, Object> g = gotSetups.get(k);
                for (String key : new String[] {"bar", "kind", "setup", "id", "neckline", "stop", "cause"}) {
                    if (!same(w.get(key), g.get(key))) {
                        return "setup event " + k + " " + key + ": " + g.get(key) + " != " + w.get(key);
                    }
                }
            }
            List<Object> wantTrades = (List<Object>) exp.get("trades");
            if (wantTrades.size() != r.trades.size()) {
                return "trades: " + r.trades.size() + " != " + wantTrades.size();
            }
            for (int k = 0; k < wantTrades.size(); k++) {
                Map<String, Object> w = (Map<String, Object>) wantTrades.get(k);
                Map<String, Object> g = r.trades.get(k);
                for (String key : new String[] {"setup", "dir", "signal_bar", "entry_bar", "entry_fill", "stop", "exit_bar", "exit_fill", "exit_reason"}) {
                    if (!same(w.get(key), g.get(key))) {
                        return "trade " + k + " " + key + ": " + g.get(key) + " != " + w.get(key);
                    }
                }
                if (Math.abs(num(w.get("swap")) - num(g.get("swap"))) > 1e-15) {
                    return "trade " + k + " swap";
                }
                if (Math.abs(num(w.get("ret")) - num(g.get("ret"))) > 1e-12) {
                    return "trade " + k + " ret: " + g.get("ret") + " != " + w.get("ret");
                }
            }
            return null;
        }

        private static boolean same(Object want, Object got) {
            if (want == null || got == null) {
                return want == got;
            }
            if (want instanceof Number || got instanceof Number) {
                return num(want) == num(got);
            }
            return want.equals(got);
        }
    }

    static double num(Object o) {
        return ((Number) o).doubleValue();
    }

    // ------------------------------------------------------------------ minimal JSON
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
                if (v == null) b.append("null");
                else if (v instanceof String) b.append('"').append(v).append('"');
                else b.append(v);
            }
            return b.append('}').toString();
        }
    }
}
