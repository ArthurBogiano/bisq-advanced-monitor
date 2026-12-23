# Reference · Bisq 1

[← README](../README.md) · [Português](GUIDE.pt-BR.md) · [Installation](SETUP.md)

## Architecture

```text
Bisq 1 Desktop                         BisqDetector · systemd
~/.local/share/Bisq                    ~/.local/share/BisqDetector
        │                                      │
        └─ ×  no shared wallet                 └─ gRPC · loopback:10098
                                                     │
                                           bisqctl + Java
                                                     │
                                               Python monitor
                                                 ├─ state.json ── bisq-top
                                                 └─ HTTPS ↔ Telegram
```

The Java collector reads the public book and DAO fee parameters. Python checks sync, obtains quotes via the CLI, calculates each offer and polls Telegram. The screen refreshes every second **from local state**, not the network. It shows up to 20 candidates by gross advantage and the last 100 events. A disconnected detector can leave stale rows on screen. Check the status and age.

The user services block the default personal profile. They do not provide separate OS accounts. The new profile has a wallet because Bisq creates one. **Leave it empty.** `bisq-gui` opens the personal desktop. `/deposit` only explains that separation. See [security and data flows](../SECURITY.md).

## What counts as an opportunity?

The offer side is the **maker's**. You would be the **taker**. A `SELL` offer means you buy BTC, looking for a price below market. A `BUY` offer means you sell, looking for a price above market.

| User action | Gross advantage | Difference before fees |
| --- | --- | --- |
| Buy BTC | `(market − offer) / market` | reference − fiat paid |
| Sell BTC | `(offer − market) / market` | fiat received − reference |

The list uses the gross price gap. The report uses the **maximum** size, the fiat volume returned by Bisq (not the displayed price multiplied and rounded), and the current reference in the same currency. The calculation uses decimal values and integer satoshis; 1 BTC = 100,000,000 sat.

- **Reference:** BTC amount × market price. The percentage in the report is the result after estimated Bisq costs divided by this reference, not a return on the deposit.
- **Taker:** the Java helper reads `DEFAULT_TAKER_FEE_*` and `MIN_TAKER_FEE_*` in the selected currency. It uses Bisq's per-BTC rounding and applies the floor. The maker's fee is not added. No fixed trading percentage is assumed.
- **Mining:** the estimate reserves three portions of 233 vB × sat/vB. With BSQ, burnt satoshis offset at most one portion. BSQ is priced separately at the one-day BTC average. The alternative BTC trading fee is not charged.
- **BTC needed:** refundable buyer or seller deposit + mining + any BTC taker fee + principal **only for a sale**. Have the fiat payment separately for a purchase. A returned deposit is not profit or a fee.
- **Result:** difference before fees − trading and mining costs, all in the trade currency. EUR amounts also show BRL using BTC/BRL ÷ BTC/EUR. This implied rate is not a remittance quote.

Example: 0.02 BTC × R$ 360,000 = R$ 7,200 reference. Fiat payment R$ 6,840. Illustrative taker fee 23,000 sat + (3 × 233 × 2) sat = 24,398 sat or R$ 87.8328. Savings: **R$ 272.17** (3.78%). Add these 24,398 sat to the 500,000 sat deposit for **0.00524398 BTC** up front.

These are estimates. Wallet inputs, actual size, fee selection and network overrides can change the final quote. Verify in Bisq. Exchange fees, withdrawal, cost basis, conversion, remittance and taxes are not included.

## Settings

Edit `~/.config/bisq-monitor/telegram.env` outside Git, then run `systemctl --user restart bisq-offer-monitor.service`. See the [template](../config/telegram.env.example).

| Key | Default | Meaning |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | required | Dedicated bot and one trusted chat |
| `MONITOR_INTERVAL` | 60 | Seconds between completed scans and the next start |
| `OPPORTUNITY_CURRENCIES` | BRL,EUR | Public books to read; choose one or both |
| `OPPORTUNITY_MIN_ADVANTAGE_PCT` | 1.5 | Minimum gross advantage in percent |
| `OPPORTUNITY_REALERT_IMPROVEMENT_PCT` | 1.0 | Improvement in percentage points for a repeat |
| `OPPORTUNITY_MAX_ALERTS_PER_CYCLE` | 3 | Cap per scan, not a delivery queue |
| `OPPORTUNITY_RESET_HOURS` | 24 | Expire a remembered offer after absence |
| `OPPORTUNITY_TAKER_FEE_CURRENCY` | BTC | BTC or BSQ; match your desktop selection |

`/set_min_lucro 80` stores the shared minimum in BRL cents locally. Telegram compares the **unrounded** estimate to this floor. Missing fee data or prices suppress automatic opportunities. Health messages are separate. `/clear` resets remembered offers, not your settings or chat history.

**Validar oferta** replies to the original message: removed, below threshold, estimate unavailable, unchanged, or updated report. Even an unchanged offer is checked against fresh costs. An unchanged reply refers to offer terms, not a guaranteed price or return.
