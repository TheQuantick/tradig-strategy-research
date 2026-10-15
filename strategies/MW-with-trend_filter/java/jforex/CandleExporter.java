import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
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
 * Exports JForex's own 1h and 4h bid and ask candles of [exportFrom, exportTo) from the platform history, with no
 * filter, for the aggregation check of spec market-data (task 2.7; engine/check_aggregation.py).
 *
 * One CSV per period: {outDir}/{PAIR}_{1h|4h}.csv with columns time_ms and {bid,ask}_{open,high,low,close,volume}.
 * The tester only serves history that closed before its simulated clock, so the tester window must start after
 * exportTo. Times are GMT, "yyyy-MM-dd HH:mm".
 */
@RequiresFullAccess
public class CandleExporter implements IStrategy {
    public Instrument instrument = Instrument.USDJPY;
    public String exportFrom = "2016-02-01 00:00";
    public String exportTo = "2016-04-01 00:00";
    public String outDir = "outputs/aggregation-check";

    @Override
    public void onStart(IContext context) {
        IConsole console = context.getConsole();
        StringBuilder summary = new StringBuilder("RUN_SUMMARY strategy=CandleExporter instrument=" + instrument.name());
        try {
            SimpleDateFormat gmt = new SimpleDateFormat("yyyy-MM-dd HH:mm");
            gmt.setTimeZone(TimeZone.getTimeZone("GMT"));
            long from = gmt.parse(exportFrom).getTime(), to = gmt.parse(exportTo).getTime();
            IHistory h = context.getHistory();
            new java.io.File(outDir).mkdirs();
            Period[] periods = {Period.ONE_HOUR, Period.FOUR_HOURS};
            String[] names = {"1h", "4h"};
            for (int k = 0; k < periods.length; k++) {
                Period p = periods[k];
                long a = h.getBarStart(p, from), b = h.getBarStart(p, to - 1);
                List<IBar> bid = h.getBars(instrument, p, OfferSide.BID, Filter.NO_FILTER, a, b);
                List<IBar> ask = h.getBars(instrument, p, OfferSide.ASK, Filter.NO_FILTER, a, b);
                String file = outDir + "/" + instrument.name() + "_" + names[k] + ".csv";
                try (PrintWriter out = new PrintWriter(new OutputStreamWriter(new FileOutputStream(file), StandardCharsets.UTF_8))) {
                    out.println("time_ms,bid_open,bid_high,bid_low,bid_close,bid_volume,ask_open,ask_high,ask_low,ask_close,ask_volume");
                    for (int i = 0; i < Math.min(bid.size(), ask.size()); i++) {
                        IBar x = bid.get(i), y = ask.get(i);
                        if (x.getTime() != y.getTime()) throw new IllegalStateException("bid/ask times differ at " + x.getTime());
                        out.println(x.getTime() + "," + x.getOpen() + "," + x.getHigh() + "," + x.getLow() + "," + x.getClose() + ","
                                + x.getVolume() + "," + y.getOpen() + "," + y.getHigh() + "," + y.getLow() + "," + y.getClose() + "," + y.getVolume());
                    }
                }
                summary.append(" ").append(names[k]).append("=").append(bid.size());
            }
        } catch (Exception e) {
            console.getErr().println("EXPORT_FAILED " + e);
            summary.append(" failed");
        }
        console.getOut().println(summary);
        context.stop();
    }

    @Override public void onTick(Instrument instrument, ITick tick) { }
    @Override public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) { }
    @Override public void onMessage(IMessage message) { }
    @Override public void onAccount(IAccount account) { }
    @Override public void onStop() { }
}
