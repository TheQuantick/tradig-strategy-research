import com.dukascopy.api.*;

/**
 * Test-only (TOM-16): a fresh CxoNative that finds an open position of its own at start, as after a restart.
 *
 * onStart opens a market order labelled cxost3n_1 with a fixed stop SEED_STOP_PIPS away, then CxoNative runs
 * unchanged. The order fills on the first tick, before CxoNative's first onBar. seedDir picks the side.
 */
public class CxoRestartSeed extends CxoNative {

    static final double SEED_STOP_PIPS = 200;

    @Configurable("Side of the seeded position: 1 buy, -1 sell")
    public int seedDir = -1;

    @Override
    public void onStart(IContext context) {
        super.onStart(context);
        try {
            ITick tick = context.getHistory().getLastTick(instrument);
            double price = seedDir == 1 ? tick.getAsk() : tick.getBid();
            double stop = new java.math.BigDecimal(price - seedDir * SEED_STOP_PIPS * instrument.getPipValue())
                    .setScale(instrument.getPipScale() + 1, java.math.RoundingMode.HALF_UP).doubleValue();
            IEngine.OrderCommand cmd = seedDir == 1 ? IEngine.OrderCommand.BUY : IEngine.OrderCommand.SELL;
            IOrder o = context.getEngine().submitOrder("cxost3n_1", instrument, cmd, 0.1, 0, slippagePips, stop, 0);
            context.getConsole().getOut().println("SEED_ORDER label=" + o.getLabel() + " dir=" + seedDir
                    + " price=" + price + " stop=" + stop + " tickT=" + tick.getTime());
        } catch (JFException ex) {
            context.getConsole().getErr().println("SEED_FAILED " + ex);
        }
    }
}
