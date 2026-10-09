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

/**
 * Commission spike (task 2.4): opens one market order of amountUnits on the
 * first tick, closes it after holdMinutes, and compares the tester's
 * getCommissionInUSD() with 18 USD per million of USD volume on each side.
 *
 * USD volume of a side is units for a USD-base pair and units x fill price for
 * a USD-quote pair.
 */
public class CommissionCheck implements IStrategy {
    public Instrument instrument = Instrument.USDJPY;
    public long amountUnits = 100_000;
    public int holdMinutes = 30;
    public boolean longSide = true;

    private static final double USD_PER_MILLION_PER_SIDE = 18.0d;

    private IContext context;
    private IOrder order;
    private long openedAt;
    private boolean closeSent;
    private final SimpleDateFormat iso = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'");

    @Override
    public void onStart(IContext context) {
        this.context = context;
        iso.setTimeZone(TimeZone.getTimeZone("GMT"));
    }

    @Override
    public void onTick(Instrument instrument, ITick tick) throws JFException {
        if (instrument != this.instrument) {
            return;
        }
        if (order == null) {
            IEngine.OrderCommand cmd = longSide ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
            order = context.getEngine().submitOrder("commcheck", instrument, cmd, amountUnits / 1_000_000.0d);
            openedAt = tick.getTime();
            return;
        }
        if (!closeSent && order.getState() == IOrder.State.FILLED
                && tick.getTime() - openedAt >= holdMinutes * 60_000L) {
            order.close();
            closeSent = true;
        }
    }

    @Override
    public void onMessage(IMessage message) {
        if (message.getType() != IMessage.Type.ORDER_CLOSE_OK || message.getOrder() != order) {
            return;
        }
        double units = order.getAmount() * 1_000_000.0d;
        double usdOpen = usdVolume(units, order.getOpenPrice());
        double usdClose = usdVolume(units, order.getClosePrice());
        double expected = (usdOpen + usdClose) * USD_PER_MILLION_PER_SIDE / 1_000_000.0d;
        double tester = order.getCommissionInUSD();
        boolean pass = Math.abs(Math.round(expected * 100) - Math.round(tester * 100)) == 0;
        context.getConsole().getOut().println("COMMISSION instrument=" + instrument.name()
                + " side=" + (longSide ? "LONG" : "SHORT") + " units=" + units
                + " open=" + order.getOpenPrice() + " close=" + order.getClosePrice()
                + " fill=" + iso.format(new java.util.Date(order.getFillTime()))
                + " closeTime=" + iso.format(new java.util.Date(order.getCloseTime()))
                + " usdVolumeOpen=" + usdOpen + " usdVolumeClose=" + usdClose
                + " expectedUsd=" + expected + " testerUsd=" + tester
                + " pnlUsd=" + order.getProfitLossInUSD()
                + " pass=" + pass);
        context.getConsole().getOut().println("RUN_SUMMARY strategy=CommissionCheck pass=" + pass);
        context.stop();
    }

    private double usdVolume(double units, double price) {
        if ("USD".equals(instrument.getPrimaryJFCurrency().getCurrencyCode())) {
            return units;
        }
        if ("USD".equals(instrument.getSecondaryJFCurrency().getCurrencyCode())) {
            return units * price;
        }
        throw new IllegalStateException("no USD volume for " + instrument);
    }

    @Override public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) { }
    @Override public void onAccount(IAccount account) { }
    @Override public void onStop() { }
}
