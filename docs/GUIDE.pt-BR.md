# Referência · Bisq 1

[← README](../README.pt-BR.md) · [English](GUIDE.md) · [Instalação](SETUP.pt-BR.md)

## Arquitetura

```text
Bisq 1 Desktop                         BisqDetector · systemd
~/.local/share/Bisq                    ~/.local/share/BisqDetector
        │                                      │
        └─ ×  carteiras separadas                 └─ gRPC · loopback:10098
                                                     │
                                           bisqctl + Java
                                                     │
                                               Python monitor
                                                 ├─ state.json ── bisq-top
                                                 └─ HTTPS ↔ Telegram
```

O coletor Java lê as ofertas públicas e os parâmetros de taxas do DAO. O monitor Python verifica a sincronização, consulta cotações pela CLI, calcula os resultados e conversa com o Telegram. A tela atualiza a cada segundo **a partir do estado local**, não da rede. Mostra até 20 candidatos por vantagem bruta e os 100 eventos mais recentes. Se o detector desconectar, os dados antigos podem permanecer na tela. Confira o status e o horário.

Os serviços bloqueiam o perfil pessoal padrão. São perfis distintos, mas usam a mesma conta do sistema. A Bisq cria uma carteira no detector: **deixe-a vazia**. `bisq-gui` abre o app pessoal. `/deposit` apenas explica a separação. Veja [segurança e dados](../SECURITY.md).

## Quando uma oferta é vantajosa?

O lado da oferta é o de quem anunciou (**maker**). Você seria quem aceita (**taker**). Em uma oferta `SELL`, você compra BTC e busca pagar abaixo do mercado. Em uma `BUY`, você vende e busca receber acima.

| Sua ação | Vantagem bruta | Diferença antes das taxas |
| --- | --- | --- |
| Comprar BTC | `(mercado − oferta) / mercado` | referência − valor pago |
| Vender BTC | `(oferta − mercado) / mercado` | valor recebido − referência |

A lista usa a diferença bruta de preços. O relatório usa a quantidade **máxima**, o volume fiduciário informado pela Bisq (não o preço exibido multiplicado e arredondado) e a referência na mesma moeda. A estimativa usa decimais e satoshis inteiros. 1 BTC = 100.000.000 sat.

- **Referência:** quantidade de BTC × cotação de mercado. O percentual do relatório divide o resultado após taxas da Bisq por essa referência. Não é retorno sobre a caução.
- **Negociação:** o Java consulta `DEFAULT_TAKER_FEE_*` e `MIN_TAKER_FEE_*` na moeda escolhida. Aplica a taxa por BTC, o arredondamento da Bisq e o mínimo. Não soma a taxa do anunciante nem presume percentual fixo.
- **Mineração:** três parcelas estimadas de 233 vB × sat/vB. Em BSQ, os satoshis queimados compensam no máximo uma parcela. O custo dos BSQ é convertido pela média de um dia em BTC, sem cobrar também a taxa de negociação alternativa em BTC.
- **Saldo em BTC:** caução devolvível + mineração + taxa de negociação em BTC, se for o caso. Some o principal **só na venda**. Na compra, tenha também os reais ou euros da transferência. Caução devolvida não é despesa nem lucro.
- **Resultado:** diferença antes das taxas menos negociação e mineração, na moeda da oferta. Em EUR há equivalência em reais por BTC/BRL ÷ BTC/EUR. Não é uma cotação de remessa.

Exemplo: 0,02 BTC × R$ 360.000 = R$ 7.200 de referência. Pagamento de R$ 6.840. Taxa fictícia de 23.000 sat + (3 × 233 × 2) sat = 24.398 sat ou R$ 87,8328. Economia: **R$ 272,17** (3,78%). Com caução de 500.000 sat, são **0,00524398 BTC** na carteira.

Confirme os valores na Bisq. Entradas da carteira, quantidade, moeda de taxa e regras da rede podem alterar o total. A estimativa não inclui custo real de aquisição, corretagem, saque, câmbio, remessa nem tributos.

## Configurações

Edite `~/.config/bisq-monitor/telegram.env` fora do Git e rode `systemctl --user restart bisq-offer-monitor.service`. Veja o [modelo](../config/telegram.env.example).

| Variável | Padrão | Função |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | obrigatórios | Bot dedicado e um grupo confiável |
| `MONITOR_INTERVAL` | 60 | Segundos entre o fim da consulta e a próxima |
| `OPPORTUNITY_CURRENCIES` | BRL,EUR | Uma ou ambas as moedas |
| `OPPORTUNITY_MIN_ADVANTAGE_PCT` | 1.5 | Vantagem bruta mínima em porcentagem |
| `OPPORTUNITY_REALERT_IMPROVEMENT_PCT` | 1.0 | Melhora em pontos percentuais para repetir |
| `OPPORTUNITY_MAX_ALERTS_PER_CYCLE` | 3 | Limite por consulta, sem garantia de fila |
| `OPPORTUNITY_RESET_HOURS` | 24 | Horas de ausência até esquecer a oferta |
| `OPPORTUNITY_TAKER_FEE_CURRENCY` | BTC | BTC ou BSQ; use a mesma escolha do app |

`/set_min_lucro 80` salva o mínimo compartilhado em centavos de real no estado local. O filtro usa o resultado **antes do arredondamento**. Sem taxas ou cotações suficientes, não há alerta automático de oportunidade. Avisos de funcionamento são independentes. `/clear` zera o filtro de repetição sem apagar as configurações ou o histórico.

**Validar oferta** responde à mensagem original: removida, abaixo do mínimo, estimativa indisponível, sem mudanças ou relatório atualizado. Mesmo que as condições da oferta não mudem, o bot confere os custos de novo. A confirmação não garante o preço nem o resultado.
