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
import com.dukascopy.api.IEngine;
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IOrder;
import com.dukascopy.api.IStrategy;
import com.dukascopy.api.ITick;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFException;
import com.dukascopy.api.Period;
import com.dukascopy.api.RequiresFullAccess;

/**
 * Swap probe (design D4): holds one position (amountUnits, long or short) for
 * the whole tester window and records every rollover adjustment the tester
 * applies.
 *
 * The tester applies overnight interest by shifting the order's open price.
 * On every 1-minute bar the probe compares the open price with the last one
 * seen and logs each change to {outDir}/{PAIR}_{LONG|SHORT}_swaps.csv:
 * time_ms,time_utc,open_before,open_after,adj_pips, where adj_pips is signed
 * for the side: positive is a credit, negative a debit. A rollover that
 * applies several days of swap shows as one larger change.
 */
@RequiresFullAccess
public class SwapProbe implements IStrategy {
    public enum Side { LONG, SHORT }

    public Instrument instrument = Instrument.USDJPY;
    public Side side = Side.LONG;
    public long amountUnits = 1_000;
    public String outDir = "data/spike/swaps";

    private IContext context;
    private IOrder order;
    private double lastOpen = Double.NaN;
    private PrintWriter out;
    private long changes;
    private final SimpleDateFormat iso = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'");

    @Override
    public void onStart(IContext context) {
        this.context = context;
        iso.setTimeZone(TimeZone.getTimeZone("GMT"));
        new File(outDir).mkdirs();
        File f = new File(outDir, instrument.name() + "_" + side + "_swaps.csv");
        if (f.exists()) {
            throw new IllegalStateException("refusing to overwrite " + f);
        }
        try {
            out = new PrintWriter(new OutputStreamWriter(new FileOutputStream(f), StandardCharsets.UTF_8));
        } catch (java.io.IOException e) {
            throw new IllegalStateException(e);
        }
        out.println("time_ms,time_utc,open_before,open_after,adj_pips");
    }

    @Override
    public void onTick(Instrument instrument, ITick tick) throws JFException {
        if (instrument != this.instrument || order != null) {
            return;
        }
        IEngine.OrderCommand cmd = side == Side.LONG ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
        order = context.getEngine().submitOrder("swapprobe", instrument, cmd, amountUnits / 1_000_000.0d);
    }

    @Override
    public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) {
        if (instrument != this.instrument || period != Period.ONE_MIN || order == null
                || order.getState() != IOrder.State.FILLED) {
            return;
        }
        double open = order.getOpenPrice();
        if (Double.isNaN(lastOpen)) {
            lastOpen = open;
            context.getConsole().getOut().println("PROBE_FILLED side=" + side + " open=" + open
                    + " time=" + iso.format(new java.util.Date(order.getFillTime())));
            return;
        }
        if (open != lastOpen) {
            long t = bidBar.getTime() + Period.ONE_MIN.getInterval();
            int dir = side == Side.LONG ? 1 : -1;
            double adjPips = dir * (lastOpen - open) / instrument.getPipValue();
            out.println(t + "," + iso.format(new java.util.Date(t)) + "," + lastOpen + "," + open + "," + adjPips);
            out.flush();
            changes++;
            lastOpen = open;
        }
    }

    @Override public void onMessage(IMessage message) { }
    @Override public void onAccount(IAccount account) { }

    @Override
    public void onStop() {
        out.close();
        context.getConsole().getOut().println("RUN_SUMMARY strategy=SwapProbe instrument=" + instrument.name()
                + " side=" + side + " units=" + amountUnits + " adjustments=" + changes + " outDir=" + outDir);
    }
}
