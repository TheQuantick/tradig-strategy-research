import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.TimeZone;

import com.dukascopy.api.IAccount;
import com.dukascopy.api.IBar;
import com.dukascopy.api.IContext;
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IStrategy;
import com.dukascopy.api.ITick;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.Period;
import com.dukascopy.api.RequiresFullAccess;

/**
 * Bar spike (task 2.2): logs the 15-minute bid and ask bars the tester delivers
 * to onBar, in the BarExporter CSV format, so they can be compared with the
 * history candles. Writes {outDir}/{PAIR}_{BID|ASK}_tester.csv.
 */
@RequiresFullAccess
public class TesterBarLogger implements IStrategy {
    public Instrument instrument = Instrument.USDJPY;
    public String outDir = "data/spike/tester";

    private static final Period PERIOD = Period.FIFTEEN_MINS;

    private IContext context;
    private PrintWriter bid;
    private PrintWriter ask;
    private final SimpleDateFormat iso = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'");
    private long bars;

    @Override
    public void onStart(IContext context) {
        this.context = context;
        iso.setTimeZone(TimeZone.getTimeZone("GMT"));
        new File(outDir).mkdirs();
        bid = open("BID");
        ask = open("ASK");
    }

    private PrintWriter open(String side) {
        File f = new File(outDir, instrument.name() + "_" + side + "_tester.csv");
        if (f.exists()) {
            throw new IllegalStateException("refusing to overwrite " + f);
        }
        try {
            PrintWriter w = new PrintWriter(new OutputStreamWriter(new FileOutputStream(f), StandardCharsets.UTF_8));
            w.println("time_ms,time_utc,open,high,low,close,volume");
            return w;
        } catch (java.io.IOException e) {
            throw new IllegalStateException(e);
        }
    }

    @Override
    public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) {
        if (instrument != this.instrument || period != PERIOD) {
            return;
        }
        write(bid, bidBar);
        write(ask, askBar);
        bars++;
    }

    private void write(PrintWriter w, IBar b) {
        long t = b.getTime();
        w.println(t + "," + iso.format(new java.util.Date(t)) + "," + b.getOpen() + "," + b.getHigh() + ","
                + b.getLow() + "," + b.getClose() + "," + b.getVolume());
    }

    @Override public void onTick(Instrument instrument, ITick tick) { }
    @Override public void onMessage(IMessage message) { }
    @Override public void onAccount(IAccount account) { }

    @Override
    public void onStop() {
        bid.close();
        ask.close();
        context.getConsole().getOut().println("RUN_SUMMARY strategy=TesterBarLogger instrument=" + instrument.name()
                + " bars=" + bars + " outDir=" + outDir);
    }
}
