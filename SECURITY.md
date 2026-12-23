# Security · Segurança

[Report a vulnerability privately / Relatar em privado](https://github.com/ArthurBogiano/bisq-advanced-monitor/security/advisories/new)

Please use the private form, not a public issue. Include the commit, OS, Bisq version, impact and steps with **fictional data**. Never attach credentials, unfiltered logs, wallet files, backups or personal identifiers. Rotate any exposed credential first. Security fixes target `main`.

- Use a trusted single-user Linux host. Profiles are separate, not separate OS accounts. Keep the API on loopback. Bisq's CLI and daemon can put API credentials in process arguments. Do not share process lists, unit status or debug dumps.
- Keep `~/.config/bisq-monitor/*.env` and `~/.local/state/bisq-monitor/state.json` private (mode 600). State can include offer IDs, events and old wallet-related metadata. Never use an actual wallet for tests.
- Telegram receives offer details and status messages over HTTPS, outside Bisq's Tor connection. Anyone in the configured group can use bot commands. Use a dedicated bot, limit membership and revoke exposed tokens in BotFather.
- The optional Arch updater runs as root. Review it before enabling it. It contacts GitHub for release information and can upgrade the entire OS.

## Português

Use o formulário privado, não uma issue. Informe commit, sistema, versão da Bisq, impacto e passos com **dados fictícios**. Não envie credenciais, logs brutos, carteiras, cópias de segurança ou identificadores pessoais. Revogue credenciais expostas antes de relatar. Correções de segurança são destinadas à `main`.

- Use uma máquina pessoal de confiança. Perfis separados não são contas de sistema isoladas. Mantenha a API local. A CLI e o daemon podem passar a senha nos argumentos dos processos. Não compartilhe listas de processos, status completos ou diagnósticos brutos.
- Proteja os arquivos `.env` e `state.json` com permissão 600. O estado pode conter IDs de ofertas, eventos e metadados antigos da carteira. Não use sua carteira em testes.
- O Telegram recebe detalhes e avisos por HTTPS, fora do Tor da Bisq. Qualquer membro do grupo configurado pode usar os comandos. Restrinja o acesso e revogue tokens expostos no BotFather.
- O atualizador opcional do Arch usa root, consulta o GitHub e pode atualizar o sistema inteiro. Revise antes de habilitar.
