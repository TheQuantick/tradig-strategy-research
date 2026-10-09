import com.dukascopy.api.IAccount;
import com.dukascopy.api.IBar;
import com.dukascopy.api.IContext;
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IStrategy;
import com.dukascopy.api.ITick;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.Period;

/** Trivial strategy that checks the headless runner: counts bars and prints RUN_SUMMARY. */
public class SmokeStrategy implements IStrategy {
    public Instrument instrument = Instrument.USDJPY;
    public Period period = Period.FIFTEEN_MINS;

    private long bars;
    private IContext context;

    @Override public void onStart(IContext context) { this.context = context; }
    @Override public void onTick(Instrument instrument, ITick tick) { }
    @Override public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) {
        if (instrument == this.instrument && period == this.period) {
            bars++;
        }
    }
    @Override public void onMessage(IMessage message) { }
    @Override public void onAccount(IAccount account) { }
    @Override public void onStop() {
        context.getConsole().getOut().println("RUN_SUMMARY strategy=SmokeStrategy instrument=" + instrument + " period=" + period + " bars=" + bars);
    }
}
