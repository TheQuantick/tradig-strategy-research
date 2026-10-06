import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.text.SimpleDateFormat;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.TimeZone;
import java.util.concurrent.CountDownLatch;

import com.dukascopy.api.Instrument;
import com.dukascopy.api.LoadingProgressListener;
import com.dukascopy.api.Period;
import com.dukascopy.api.system.ISystemListener;
import com.dukascopy.api.system.ITesterClient;
import com.dukascopy.api.system.TesterFactory;

/**
 * Runs one BbTurtleBreakoutCrypto backtest in the JForex Historical Tester engine
 * without the GUI.
 *
 * Backtesting only: it uses ITesterClient, whose orders are simulated, and it
 * refuses any JNLP that is not a Dukascopy demo platform URL.
 *
 * Arguments are key=value; see usage(). Credentials come from the environment
 * (JFOREX_USER, JFOREX_PASS), never from arguments.
 */
public class HeadlessRunner {

    public static void main(String[] args) throws Exception {
        Map<String, String> a = new LinkedHashMap<>();
        a.put("instrument", "EURUSD");
        a.put("period", "ONE_HOUR");
        a.put("mode", "FULL");
        a.put("exitMode", "MIDDLE_BAND");
        a.put("regimeFilter", "false");
        a.put("riskPerN", "0.01");
        a.put("fixedUnits", "0");
        a.put("startingEquity", "50000");
        a.put("stopNTest", "2.0");
        a.put("from", "2025-09-01 00:00");
        a.put("to", "2026-09-28 23:59");
        a.put("deposit", "50000");
        a.put("leverage", "30");
        a.put("cache", System.getProperty("user.home") + "/JForex4/.cache-headless");
        a.put("out", "outputs/headless");
        a.put("tag", "");
        for (String arg : args) {
            int eq = arg.indexOf('=');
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

        BbTurtleBreakoutCrypto strategy = new BbTurtleBreakoutCrypto();
        strategy.instrument = instrument;
        strategy.period = period;
        strategy.mode = BbTurtleBreakoutCrypto.Mode.valueOf(a.get("mode"));
        strategy.exitMode = BbTurtleBreakoutCrypto.ExitMode.valueOf(a.get("exitMode"));
        strategy.regimeFilter = Boolean.parseBoolean(a.get("regimeFilter"));
        strategy.riskPerN = Double.parseDouble(a.get("riskPerN"));
        strategy.fixedUnits = Long.parseLong(a.get("fixedUnits"));
        strategy.startingEquity = Double.parseDouble(a.get("startingEquity"));
        strategy.stopNTest = Double.parseDouble(a.get("stopNTest"));
        strategy.traceEveryBar = false;
        strategy.dumpSqueezeWindow = false;
        strategy.dumpDailyWindow = false;

        String name = instrument.name() + "_" + period.name() + "_" + a.get("mode")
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
        final long[] pid = {0L};
        client.setSystemListener(new ISystemListener() {
            @Override public void onStart(long processId) { pid[0] = processId; }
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

        client.connect(jnlp, user, pass);
        for (int i = 0; i < 20 && !client.isConnected(); i++) {
            Thread.sleep(1000);
        }
        if (!client.isConnected()) {
            throw new IllegalStateException("could not connect to " + jnlp);
        }

        client.setSubscribedInstruments(Collections.singleton(instrument));
        client.setInitialDeposit(java.util.Currency.getInstance("USD"), Double.parseDouble(a.get("deposit")));
        client.setLeverage(Integer.parseInt(a.get("leverage")));
        client.setDataInterval(ITesterClient.DataLoadingMethod.ALL_TICKS, from, to);

        System.err.println("HEADLESS_RUN name=" + name + " args=" + a);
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

    private static String env(String key, String dflt) {
        String v = System.getenv(key);
        return v == null || v.isEmpty() ? dflt : v;
    }

    private static void usage(String problem) {
        System.err.println(problem);
        System.err.println("usage: HeadlessRunner [instrument=EURUSD] [period=ONE_HOUR] [mode=FULL|UNITS_ONLY|FIXED] [exitMode=MIDDLE_BAND|FIRST_CLOSE_INSIDE]"
                + " [regimeFilter=false|true]"
                + " [riskPerN=0.01] [fixedUnits=0] [startingEquity=50000] [stopNTest=2.0]"
                + " [from='yyyy-MM-dd HH:mm'] [to='yyyy-MM-dd HH:mm'] (GMT, 'to' minute inclusive)"
                + " [deposit=50000] [leverage=30] [cache=dir] [out=dir] [tag=text]");
        System.exit(2);
    }

    /** Writes every byte to two streams: the terminal and the run log. */
    private static final class Tee extends OutputStream {
        private final OutputStream a;
        private final OutputStream b;
        Tee(OutputStream a, OutputStream b) { this.a = a; this.b = b; }
        @Override public void write(int x) throws java.io.IOException { a.write(x); b.write(x); }
        @Override public void write(byte[] buf, int off, int len) throws java.io.IOException { a.write(buf, off, len); b.write(buf, off, len); }
        @Override public void flush() throws java.io.IOException { a.flush(); b.flush(); }
    }
}
