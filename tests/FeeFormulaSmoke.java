import bisq.core.util.coin.CoinUtil;
import org.bitcoinj.core.Coin;

/** Detached JVM: no daemon credentials, RPC, or wallet. */
public final class FeeFormulaSmoke {
    private static void expect(String name, long actual, long expected) {
        if (actual != expected) {
            throw new AssertionError(name + ": expected " + expected + ", got " + actual);
        }
    }

    private static long fee(long perBtc, long floor, long amount) {
        return BisqOfferDetails.tradeFee(Coin.valueOf(perBtc), Coin.valueOf(floor), amount);
    }

    public static void main(String[] args) {
        expect("old detached taker fee", CoinUtil.getTakerFee(true, Coin.valueOf(3_500_000)).value, 5000);
        expect("taker BTC 0.035", fee(1_150_000, 7500, 3_500_000), 40250);
        expect("maker BTC 0.035 (minimum)", fee(150_000, 7500, 3_500_000), 7500);
        expect("taker BTC 0.001 (minimum)", fee(1_150_000, 7500, 100_000), 7500);
        expect("taker BSQ 0.035 (rounded)", fee(49_795, 3, 3_500_000), 1743);
        expect("maker BSQ 0.035", fee(6495, 3, 3_500_000), 227);
        expect("taker BSQ 0.00001 (minimum)", fee(49_795, 3, 1000), 3);
        expect("half unit rounds up", fee(150_000, 1, 1000), 2);
        System.out.println("8 verificações da fórmula de taxas passaram.");
    }
}
