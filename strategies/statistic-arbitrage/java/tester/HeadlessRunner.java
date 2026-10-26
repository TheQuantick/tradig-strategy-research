import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.lang.reflect.Field;
import java.text.SimpleDateFormat;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.TimeZone;
import java.util.concurrent.CountDownLatch;

import com.dukascopy.api.IStrategy;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.LoadingProgressListener;
import com.dukascopy.api.Period;
import com.dukascopy.api.system.ISystemListener;
import com.dukascopy.api.system.ITesterClient;
import com.dukascopy.api.system.TesterFactory;

/**
 * Runs one strategy of this study (StatArbKalman) in the JForex Historical
 * Tester engine without the GUI.
 *
 * Copied unchanged from strategies/bb-mean-reversion/java/tester/HeadlessRunner.java
 * (tag bb-mr-freeze), with one addition: instruments= subscribes further
 * instruments before the run (a spread needs both legs' candles in onBar).
 * Itself from bb-breakout-turtles-jforex, generalised there: the strategy class is chosen with strategy=, its public
 * fields are set with p.<field>=value, and the tick-loading method with
 * loading=. The strategy's fields `instrument` and `period`, if present, are
 * set from instrument= and period=.
 *
 * Backtesting only: it uses ITesterClient, whose orders are simulated, and it
 * refuses any JNLP that is not a Dukascopy demo platform URL.
 *
 * Arguments are key=value; see usage(). Credentials come from the environment
 * (JFOREX_USER, JFOREX_PASS), never from arguments.
 *
 * A run counts as complete when the strategy has printed RUN_SUMMARY.
 */
public class HeadlessRunner {

    public static void main(String[] args) throws Exception {
        Map<String, String> a = new LinkedHashMap<>();
        Map<String, String> params = new LinkedHashMap<>();
        a.put("strategy", "SmokeStrategy");
        a.put("instrument", "USDJPY");
        a.put("instruments", "");
        a.put("period", "FIFTEEN_MINS");
        a.put("from", "2023-01-02 00:00");
        a.put("to", "2023-01-02 23:59");
        a.put("loading", "ALL_TICKS");
        a.put("tickInterval", "60000");
        a.put("deposit", "100000");
        a.put("leverage", "30");
        a.put("cache", System.getProperty("user.home") + "/JForex4/.cache-headless");
        a.put("out", "outputs/headless");
        a.put("tag", "");
        for (String arg : args) {
            int eq = arg.indexOf('=');
            if (eq > 2 && arg.startsWith("p.")) {
                params.put(arg.substring(2, eq), arg.substring(eq + 1));
                continue;
            }
            if (eq < 1 || !a.containsKey(arg.substring(0, eq))) {
                usage("unknown argument: " + arg);
            }
            a.put(arg.substring(0, eq), arg.substring(eq + 1));
        }

        String jnlp = env("JFOREX_JNLP", "https://platform.dukascopy.com/demo/jforex.jnlp");
        if (!jnlp.startsWith("https://platform.dukascopy.com/demo") && !jnlp.startsWith("http://platform.dukascopy.com/demo")) {
            usage("refusing non-demo JNLP: " + jnlp);
        }
        String user = System.getenv("JFOREX_USER");
        String pass = System.getenv("JFOREX_PASS");
        if (user == null || pass == null) {
            usage("JFOREX_USER and JFOREX_PASS must be set (demo account)");
        }

        SimpleDateFormat gmt = new SimpleDateFormat("yyyy-MM-dd HH:mm");
        gmt.setTimeZone(TimeZone.getTimeZone("GMT"));
        long from = gmt.parse(a.get("from")).getTime();
        long to = gmt.parse(a.get("to")).getTime() + 59_999L;

        Instrument instrument = Instrument.valueOf(a.get("instrument"));
        Period period = Period.valueOf(a.get("period"));

        IStrategy strategy = (IStrategy) Class.forName(a.get("strategy")).getDeclaredConstructor().newInstance();
        setIfPresent(strategy, "instrument", instrument);
        setIfPresent(strategy, "period", period);
        for (Map.Entry<String, String> p : params.entrySet()) {
            setParam(strategy, p.getKey(), p.getValue());
        }

        String name = a.get("strategy") + "_" + instrument.name() + "_" + period.name()
                + (a.get("tag").isEmpty() ? "" : "_" + a.get("tag"))
                + "_" + new SimpleDateFormat("yyyyMMdd_HHmmss").format(new java.util.Date());
        File outDir = new File(a.get("out"));
        outDir.mkdirs();
        File logFile = new File(outDir, name + ".log");
        File reportFile = new File(outDir, name + ".html");

        PrintStream log = new PrintStream(new FileOutputStream(logFile), true, "UTF-8");
        PrintStream tee = new PrintStream(new Tee(System.out, log), true, "UTF-8");

        ITesterClient client = TesterFactory.getDefaultInstance();
        CountDownLatch done = new CountDownLatch(1);
        /*
         * After the strategy's onStop, the tester thread builds GUI state and
         * dies on a missing theme manager, so ISystemListener.onStop never
         * fires. Treat that thread's death as the end of the run; whether the
         * run is complete is judged from the log (RUN_SUMMARY) below.
         */
        final boolean[] testerCrashed = {false};
        Thread.setDefaultUncaughtExceptionHandler((t, e) -> {
            System.err.println("TESTER_THREAD_DIED thread=" + t.getName() + " error=" + e);
            if ("StrategyRunner Thread".equals(t.getName())) {
                testerCrashed[0] = true;
                done.countDown();
            }
        });
        client.setSystemListener(new ISystemListener() {
            @Override public void onStart(long processId) { }
            @Override public void onStop(long processId) {
                try {
                    client.createReport(processId, reportFile);
                } catch (Exception e) {
                    e.printStackTrace();
                }
                done.countDown();
            }
            @Override public void onConnect() { }
            @Override public void onDisconnect() { }
        });
        client.setOut(tee);
        client.setErr(tee);
        client.setCacheDirectory(new File(a.get("cache")));

        /*
         * A failed login (for example an expired demo account) used to leave
         * an empty run log: the exception only reached stderr and JForex's own
         * log. Write it into the run log, then stop.
         */
        try {
            client.connect(jnlp, user, pass);
        } catch (Exception e) {
            connectFailed(tee, log, jnlp, e.toString());
        }
        for (int i = 0; i < 20 && !client.isConnected(); i++) {
            Thread.sleep(1000);
        }
        if (!client.isConnected()) {
            connectFailed(tee, log, jnlp, "not connected after 20 s");
        }

        // The tester calls onBar only for instruments subscribed before the start.
        java.util.Set<Instrument> subscribed = new java.util.LinkedHashSet<>(Collections.singleton(instrument));
        for (String extra : a.get("instruments").split(",")) {
            if (!extra.trim().isEmpty()) {
                subscribed.add(Instrument.valueOf(extra.trim()));
            }
        }
        client.setSubscribedInstruments(subscribed);
        client.setInitialDeposit(java.util.Currency.getInstance("USD"), Double.parseDouble(a.get("deposit")));
        client.setLeverage(Integer.parseInt(a.get("leverage")));
        ITesterClient.DataLoadingMethod loading = ITesterClient.DataLoadingMethod.valueOf(a.get("loading"));
        if (loading == ITesterClient.DataLoadingMethod.TICKS_WITH_TIME_INTERVAL) {
            loading.setTimeIntervalBetweenTicks(Long.parseLong(a.get("tickInterval")));
        }
        client.setDataInterval(loading, from, to);

        System.err.println("HEADLESS_RUN name=" + name + " args=" + a + " params=" + params);
        client.startStrategy(strategy, new LoadingProgressListener() {
            private int lastPct = -1;
            @Override public void dataLoaded(long start, long end, long current, String information) {
                int pct = end > start ? (int) (100 * (current - start) / (end - start)) : 0;
                if (pct / 10 != lastPct / 10) {
                    lastPct = pct;
                    System.err.println("PROGRESS " + pct + "% " + information);
                }
            }
            @Override public void loadingFinished(boolean allDataLoaded, long start, long end, long current) { }
            @Override public boolean stopJob() { return false; }
        });
        done.await();
        client.disconnect();
        log.close();
        boolean complete = new String(java.nio.file.Files.readAllBytes(logFile.toPath()), "UTF-8")
                .contains("RUN_SUMMARY");
        System.err.println("HEADLESS_DONE complete=" + complete + " testerThreadDied=" + testerCrashed[0]
                + " log=" + logFile + (reportFile.exists() ? " report=" + reportFile : " report=none"));
        System.exit(complete ? 0 : 1);
    }

    private static void setIfPresent(Object target, String field, Object value) throws IllegalAccessException {
        try {
            target.getClass().getField(field).set(target, value);
        } catch (NoSuchFieldException e) {
            // the strategy does not use this setting
        }
    }

    /** Sets a public field from its text form: numbers, booleans, strings, enums, Instrument, Period. */
    @SuppressWarnings({"unchecked", "rawtypes"})
    private static void setParam(Object target, String field, String text) throws IllegalAccessException {
        Field f;
        try {
            f = target.getClass().getField(field);
        } catch (NoSuchFieldException e) {
            usage("strategy " + target.getClass().getName() + " has no public field " + field);
            return;
        }
        Class<?> t = f.getType();
        Object v;
        if (t == int.class) v = Integer.parseInt(text);
        else if (t == long.class) v = Long.parseLong(text);
        else if (t == double.class) v = Double.parseDouble(text);
        else if (t == boolean.class) v = Boolean.parseBoolean(text);
        else if (t == String.class) v = text;
        else if (t == Instrument.class) v = Instrument.valueOf(text);
        else if (t == Period.class) v = Period.valueOf(text);
        else if (t.isEnum()) v = Enum.valueOf((Class<Enum>) t, text);
        else { usage("unsupported type " + t.getName() + " for field " + field); return; }
        f.set(target, v);
    }

    private static String env(String key, String dflt) {
        String v = System.getenv(key);
        return v == null || v.isEmpty() ? dflt : v;
    }

    private static void usage(String problem) {
        System.err.println(problem);
        System.err.println("usage: HeadlessRunner [strategy=SmokeStrategy] [instrument=USDJPY] [period=FIFTEEN_MINS]"
                + " [from='yyyy-MM-dd HH:mm'] [to='yyyy-MM-dd HH:mm'] (GMT, 'to' minute inclusive)"
                + " [instruments=EURJPY,GBPJPY,...] [loading=ALL_TICKS|DIFFERENT_PRICE_TICKS|PIVOT_TICKS|TICKS_WITH_TIME_INTERVAL] [tickInterval=60000]"
                + " [deposit=100000] [leverage=30] [cache=dir] [out=dir] [tag=text] [p.<field>=value ...]");
        System.exit(2);
    }

    /** Writes every byte to two streams: the terminal and the run log. */
    private static void connectFailed(PrintStream tee, PrintStream log, String jnlp, String error) {
        tee.println("CONNECT_FAILED jnlp=" + jnlp + " error=" + error
                + " (check the demo account in the credentials file)");
        log.close();
        System.exit(2);
    }

    private static final class Tee extends OutputStream {
        private final OutputStream a;
        private final OutputStream b;
        Tee(OutputStream a, OutputStream b) { this.a = a; this.b = b; }
        @Override public void write(int x) throws java.io.IOException { a.write(x); b.write(x); }
        @Override public void write(byte[] buf, int off, int len) throws java.io.IOException { a.write(buf, off, len); b.write(buf, off, len); }
        @Override public void flush() throws java.io.IOException { a.flush(); b.flush(); }
    }
}
