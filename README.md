<p align="center">
  <img src="docs/assets/order-book.webp" alt="" width="100%">
</p>

<h1 align="center">Bisq Advanced Monitor</h1>

<p align="center">Watch the Bisq 1 order book from your terminal. Recheck an offer from Telegram.</p>

<p align="center">
  <a href="https://github.com/ArthurBogiano/bisq-advanced-monitor/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/ArthurBogiano/bisq-advanced-monitor/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <img alt="Bisq 1" src="https://img.shields.io/badge/Bisq-1-67e8b8?style=flat-square">
  <img alt="Linux with systemd" src="https://img.shields.io/badge/Linux-systemd-7dd9ed?style=flat-square">
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-f5a445?style=flat-square"></a>
</p>

<p align="center">
  <b>English</b> · <a href="README.pt-BR.md">Português (Brasil)</a> ·
  <a href="docs/SETUP.md">Setup</a> · <a href="docs/GUIDE.md">How it works</a>
</p>

**What would I pay, and how much BTC would I need up front?** The monitor compares public BRL and EUR offers to Bisq’s reference prices. It shows the transfer, refundable deposit, estimated fees and result from **your side** of an existing offer.

![Illustrated bisq-top preview showing a Pix buy and a SEPA sale with fictional prices](docs/assets/bisq-top.svg)

*Simulated data. The terminal and bot speak Brazilian Portuguese. Both guides are bilingual.*

## From a price gap to an alert

In the Pix example above, R$ 342,000/BTC is **5% below** a R$ 360,000 reference. For 0.02 BTC that saves R$ 360 before fees. After R$ 87.83 in estimated Bisq trading and mining fees, the difference is **R$ 272.17**. The deposit ties up BTC; it is not a fee.

> 📈 **Economia estimada: +3,78%**<br>
> 💰 **R$ 272,17**<br>
> 🟢 **COMPRA DE BTC · Pix**
>
> 👛 Tenha na Bisq: **0,00524398 BTC** *(≈ R$ 1.887,83)*<br>
> 🔒 Caução incluída: **0,00500000 BTC** *(retornável)*
>
> 📤 Você paga: **R$ 6.840,00**<br>
> 📥 Você recebe: **0,02000000 BTC**
>
> ℹ️ *Após taxas Bisq, vs. mercado. Custos externos não incluídos.*<br>
> ID: `demo-brl`
>
> **↻ Validar oferta**

**Validar oferta** checks the public book, prices and fees again. If the result falls below your minimum, the bot replies with a short warning. [See the math and limitations](docs/GUIDE.md). This is a comparison to a market quote, not realized profit.

## Get started

For Linux with user systemd, Python 3.10+, JDK 21 and a matching **Bisq 1 daemon + CLI**. Tested with the Arch Linux layout described in the [installation guide](docs/SETUP.md). The desktop app alone is not enough.

```bash
git clone https://github.com/ArthurBogiano/bisq-advanced-monitor.git
cd bisq-advanced-monitor
./install.sh
```

Run as your **regular user**. Next, [configure Telegram, review the Bisq terms and start the detector](docs/SETUP.md). Upgrading from the shared-wallet version? Stop its services first; see the migration note in that guide.

> [!IMPORTANT]
> This independent monitor does not trade or manage your funds. The detector creates a separate Bisq profile. **Never fund the detector.** Use the desktop app for your wallet, deposits and trades.

## Controls

| Where | Input | What happens |
| --- | --- | --- |
| `bisq-top` | `↑` / `↓` or `j` / `k` | Browse offers and events |
| `bisq-top` | `Tab` · `Enter` · `Esc` · `q` | Switch panes · open details · go back · quit |
| Telegram | `/set_min_lucro` | Show the group’s minimum (default R$ 80) |
| Telegram | `/set_min_lucro 120` | Save a new minimum in BRL |
| Telegram | `/clear` | Reset duplicate suppression and rescan; keep the minimum and history |

The terminal may show candidates below the Telegram threshold. Only use a **trusted private group**: any member can change the shared minimum or request a rescan.

[Configuration & architecture](docs/GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)

Independent project. No Bisq binaries are included. [Bisq](https://github.com/bisq-network/bisq) is separately licensed.
