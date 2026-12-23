import bisq.cli.GrpcClient;
import bisq.core.util.coin.CoinUtil;
import bisq.proto.grpc.OfferInfo;
import bisq.proto.grpc.TxFeeRateInfo;
import org.bitcoinj.core.Coin;
import java.math.BigDecimal;

public final class BisqOfferDetails {
    private static Coin daoFee(GrpcClient client, String parameter, int decimals) {
        Coin fee = Coin.valueOf(new BigDecimal(client.getDaoParamValue(parameter))
                .movePointRight(decimals).longValueExact());
        if (!fee.isPositive()) {
            throw new IllegalStateException("Parâmetro DAO inválido: " + parameter);
        }
        return fee;
    }

    static long tradeFee(Coin perBtc, Coin floor, long amount) {
        return CoinUtil.maxCoin(CoinUtil.getFeePerBtc(perBtc, Coin.valueOf(amount)), floor).value;
    }

    public static void main(String[] args) {
        if (args.length != 4) {
            System.err.println("uso: host port direction currency");
            System.exit(2);
        }
        String password = System.getenv("BISQ_DETECTOR_API_PASSWORD");
        if (password == null || password.isBlank()) {
            throw new IllegalStateException("Senha do detector não configurada");
        }
        GrpcClient client = new GrpcClient(args[0], Integer.parseInt(args[1]), password);
        Coin btcPerBtc = daoFee(client, "DEFAULT_TAKER_FEE_BTC", 8);
        Coin btcFloor = daoFee(client, "MIN_TAKER_FEE_BTC", 8);
        Coin bsqPerBtc = daoFee(client, "DEFAULT_TAKER_FEE_BSQ", 2);
        Coin bsqFloor = daoFee(client, "MIN_TAKER_FEE_BSQ", 2);
        long feeRate = -1;
        try {
            TxFeeRateInfo feeInfo = client.getTxFeeRate();
            feeRate = feeInfo.getFeeServiceRate(); // A custom RPC rate is for withdrawals.
        } catch (RuntimeException ignored) {
            // The monitor can reuse another observation from this same scan.
        }
        for (OfferInfo offer : client.getOffers(args[2], args[3])) {
            if (offer.getIsBsqSwapOffer()) continue;
            long minTakerFee = tradeFee(btcPerBtc, btcFloor, offer.getMinAmount());
            long maxTakerFee = tradeFee(btcPerBtc, btcFloor, offer.getAmount());
            long minTakerBsq = tradeFee(bsqPerBtc, bsqFloor, offer.getMinAmount());
            long maxTakerBsq = tradeFee(bsqPerBtc, bsqFloor, offer.getAmount());
            System.out.printf("%s\t%s\t%s\t%d\t%d\t%s\t%s\t%s\t%d\t%d\t%d\t%d\t%b\t%d\t%d\t%d\t%d\t%d\t%d%n",
                    offer.getId(), offer.getDirection(), offer.getPrice(),
                    offer.getMinAmount(), offer.getAmount(), offer.getMinVolume(),
                    offer.getVolume(), offer.getPaymentMethodShortName(),
                    offer.getBuyerSecurityDeposit(), offer.getSellerSecurityDeposit(),
                    offer.getTxFee(), offer.getMakerFee(), offer.getIsCurrencyForMakerFeeBtc(),
                    offer.getDate(), minTakerFee, maxTakerFee, feeRate, minTakerBsq, maxTakerBsq);
        }
    }
}
