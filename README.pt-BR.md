<p align="center">
  <img src="docs/assets/order-book.webp" alt="" width="100%">
</p>

<h1 align="center">Bisq Advanced Monitor</h1>

<p align="center">Acompanhe as ofertas da Bisq 1 pelo terminal. Confira se ainda valem a pena pelo Telegram.</p>

<p align="center">
  <a href="https://github.com/ArthurBogiano/bisq-advanced-monitor/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/ArthurBogiano/bisq-advanced-monitor/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <img alt="Bisq 1" src="https://img.shields.io/badge/Bisq-1-67e8b8?style=flat-square">
  <img alt="Linux with systemd" src="https://img.shields.io/badge/Linux-systemd-7dd9ed?style=flat-square">
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-f5a445?style=flat-square"></a>
</p>

<p align="center">
  <a href="README.md">English</a> · <b>Português (Brasil)</b> ·
  <a href="docs/SETUP.pt-BR.md">Instalação</a> · <a href="docs/GUIDE.pt-BR.md">Como funciona</a>
</p>

**Quanto vou pagar? Quanto preciso ter em BTC antes de aceitar?** O monitor compara ofertas públicas em reais e euros com as cotações da Bisq. Mostra a transferência, a caução, as taxas estimadas e o resultado do ponto de vista de **quem aceita a oferta**.

![Prévia ilustrativa do bisq-top com uma compra via Pix e uma venda via SEPA, com preços fictícios](docs/assets/bisq-top.svg)

*Dados simulados. O painel e o bot estão em português. Os guias também têm versão em inglês.*

## Do preço ao alerta

No exemplo do Pix, R$ 342.000 por BTC está **5% abaixo** da referência de R$ 360.000. Em uma compra de 0,02 BTC, a diferença bruta é R$ 360. Descontando R$ 87,83 de taxas estimadas de negociação e mineração, sobram **R$ 272,17 de economia**. A caução fica bloqueada em BTC, mas não é uma taxa.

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

Ao tocar em **Validar oferta**, o bot consulta o livro, a cotação e as taxas de novo. Se o resultado cair abaixo do mínimo, responde só com um aviso. A comparação é com o mercado, não com seu custo real de aquisição. [Entenda o cálculo e seus limites](docs/GUIDE.pt-BR.md).

## Primeiros passos

Requer Linux com systemd de usuário, Python 3.10+, JDK 21 e **daemon e CLI da Bisq 1** da mesma versão. Testado no Arch Linux com os caminhos do [guia de instalação](docs/SETUP.pt-BR.md). Só o aplicativo gráfico não basta.

```bash
git clone https://github.com/ArthurBogiano/bisq-advanced-monitor.git
cd bisq-advanced-monitor
./install.sh
```

Execute como **usuário normal**. Depois, [configure o Telegram, leia os termos da Bisq e inicie o detector](docs/SETUP.pt-BR.md). Se estiver migrando da versão com carteira compartilhada, pare os serviços antigos antes de instalar. Veja a seção de migração no guia.

> [!IMPORTANT]
> O monitor é independente e não negocia nem movimenta fundos. O detector cria um perfil separado. **Nunca deposite no detector.** Use o aplicativo gráfico para sua carteira, depósitos e negociações.

## Controles

| Onde | Comando | Ação |
| --- | --- | --- |
| `bisq-top` | `↑` / `↓` ou `j` / `k` | Navegar pelas ofertas e eventos |
| `bisq-top` | `Tab` · `Enter` · `Esc` · `q` | Alternar seção · abrir detalhes · voltar · sair |
| Telegram | `/set_min_lucro` | Consultar o mínimo do grupo (padrão: R$ 80) |
| Telegram | `/set_min_lucro 120` | Salvar um novo mínimo em reais |
| Telegram | `/clear` | Zerar o filtro de repetição e consultar novamente, mantendo o mínimo e o histórico |

O terminal pode mostrar ofertas abaixo do mínimo do Telegram. Use um **grupo privado de confiança**: qualquer participante pode mudar o mínimo compartilhado ou pedir uma nova consulta.

[Configuração e arquitetura](docs/GUIDE.pt-BR.md) · [Contribuições](CONTRIBUTING.md) · [Segurança](SECURITY.md) · [Licença MIT](LICENSE)

Projeto independente. Não inclui os binários da [Bisq](https://github.com/bisq-network/bisq), que tem licença própria.
