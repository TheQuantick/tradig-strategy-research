import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.List;
import java.util.TimeZone;

import com.dukascopy.api.Filter;
import com.dukascopy.api.IAccount;
import com.dukascopy.api.IBar;
import com.dukascopy.api.IConsole;
import com.dukascopy.api.IContext;
import com.dukascopy.api.IHistory;
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IStrategy;
import com.dukascopy.api.ITick;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;
import com.dukascopy.api.RequiresFullAccess;

/**
 * Exports 15-minute bid and ask candles from JForex history (design D3).
 *
 * In onStart it reads the candles of [exportFrom, exportTo) month by month,
 * with no filter, and writes one CSV per side and calendar year (UTC):
 * {outDir}/{PAIR}_{BID|ASK}_{YYYY}.csv (never overwritten) with columns
 * time_ms,time_utc,open,high,low,close,volume. Nothing is filtered here:
 * weekend and zero-volume bars are kept and removed later by the shared rule
 * of spec market-data.
 *
 * The tester only serves history that closed before its simulated clock, so
 * the tester window (runner from=) must start at or after exportTo.
 *
 * A chunk must hold one candle per 15-minute slot or it is retried; see
 * fetchComplete.
 *
 * Times are GMT, "yyyy-MM-dd HH:mm"; exportTo is exclusive.
 */
@RequiresFullAccess
public class BarExporter implements IStrategy {
    public Instrument instrument = Instrument.USDJPY;
    public String exportFrom = "2019-03-01 00:00";
    public String exportTo = "2019-04-01 00:00";
    public String outDir = "data/export/csv";
    public int maxRetries = 8;
    public int retryPauseSeconds = 30;

    private static final Period PERIOD = Period.FIFTEEN_MINS;

    private IConsole console;

    @Override
    public void onStart(IContext context) {
        console = context.getConsole();
        IHistory history = context.getHistory();
        try {
            SimpleDateFormat gmt = new SimpleDateFormat("yyyy-MM-dd HH:mm");
            gmt.setTimeZone(TimeZone.getTimeZone("GMT"));
            long from = gmt.parse(exportFrom).getTime();
            long to = gmt.parse(exportTo).getTime();
            new File(outDir).mkdirs();
            long[] counts = new long[2];
            OfferSide[] sides = {OfferSide.BID, OfferSide.ASK};
            for (int s = 0; s < 2; s++) {
                counts[s] = export(history, sides[s], from, to);
            }
            console.getOut().println("RUN_SUMMARY strategy=BarExporter instrument=" + instrument.name()
                    + " from=" + exportFrom + " to=" + exportTo + " bidBars=" + counts[0] + " askBars=" + counts[1]
                    + " outDir=" + outDir);
        } catch (Exception e) {
            console.getErr().println("EXPORT_FAILED " + e);
            e.printStackTrace(console.getErr());
        }
        context.stop();
    }

    /** Writes the side's candles of [from, to), returns the number of bars written. */
    private long export(IHistory history, OfferSide side, long from, long to) throws Exception {
        String pair = instrument.name();
        SimpleDateFormat iso = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'");
        iso.setTimeZone(TimeZone.getTimeZone("GMT"));
        Calendar cal = Calendar.getInstance(TimeZone.getTimeZone("GMT"));
        PrintWriter out = null;
        int outYear = -1;
        long n = 0;
        long chunkStart = from;
        while (chunkStart < to) {
            cal.setTimeInMillis(chunkStart);
            cal.set(Calendar.DAY_OF_MONTH, 1);
            cal.set(Calendar.HOUR_OF_DAY, 0);
            cal.set(Calendar.MINUTE, 0);
            cal.set(Calendar.SECOND, 0);
            cal.set(Calendar.MILLISECOND, 0);
            cal.add(Calendar.MONTH, 1);
            long chunkEnd = Math.min(cal.getTimeInMillis(), to);
            List<IBar> bars = fetchComplete(history, side, chunkStart, chunkEnd);
            for (IBar b : bars) {
                long t = b.getTime();
                if (t < chunkStart || t >= chunkEnd) {
                    continue;
                }
                cal.setTimeInMillis(t);
                int year = cal.get(Calendar.YEAR);
                if (year != outYear) {
                    if (out != null) {
                        out.close();
                    }
                    File f = new File(outDir, pair + "_" + side.name() + "_" + year + ".csv");
                    if (f.exists()) {
                        throw new IllegalStateException("refusing to overwrite " + f + "; export into an empty outDir");
                    }
                    out = new PrintWriter(new OutputStreamWriter(new FileOutputStream(f), StandardCharsets.UTF_8));
                    out.println("time_ms,time_utc,open,high,low,close,volume");
                    outYear = year;
                }
                out.println(t + "," + iso.format(new java.util.Date(t)) + "," + b.getOpen() + "," + b.getHigh() + ","
                        + b.getLow() + "," + b.getClose() + "," + b.getVolume());
                n++;
            }
            console.getOut().println("EXPORT_CHUNK pair=" + pair + " side=" + side + " from=" + iso.format(new java.util.Date(chunkStart))
                    + " bars=" + bars.size());
            chunkStart = chunkEnd;
        }
        if (out != null) {
            out.close();
        }
        return n;
    }

    /**
     * Reads the side's candles of [start, end). With no filter, history has one
     * candle per 15-minute slot, weekends included, so a complete chunk has
     * exactly (end - start) / 15 min candles. A short answer (the data server
     * throttles uncached days) is retried after a growing pause; after the last
     * retry the export fails rather than write a partial file.
     */
    private List<IBar> fetchComplete(IHistory history, OfferSide side, long start, long end) throws Exception {
        long expected = (end - start) / PERIOD.getInterval();
        long pause = retryPauseSeconds * 1000L;
        for (int attempt = 1; ; attempt++) {
            // getBars takes bar start times, both inclusive
            List<IBar> bars = history.getBars(instrument, PERIOD, side, Filter.NO_FILTER, start, end - PERIOD.getInterval());
            if (bars.size() == expected) {
                return bars;
            }
            if (attempt > maxRetries) {
                throw new IllegalStateException("incomplete chunk " + instrument + " " + side + " from " + start
                        + ": " + bars.size() + " of " + expected + " bars after " + maxRetries + " retries");
            }
            console.getOut().println("EXPORT_RETRY pair=" + instrument.name() + " side=" + side + " from=" + start
                    + " bars=" + bars.size() + " expected=" + expected + " attempt=" + attempt + " pauseSec=" + pause / 1000);
            Thread.sleep(pause);
            pause = Math.min(pause * 2, 15 * 60_000L);
        }
    }

    @Override public void onTick(Instrument instrument, ITick tick) { }
    @Override public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) { }
    @Override public void onMessage(IMessage message) { }
    @Override public void onAccount(IAccount account) { }
    @Override public void onStop() { }
}
