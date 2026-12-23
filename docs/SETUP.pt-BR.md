# Instalação do detector

[← README](../README.pt-BR.md) · [English](SETUP.md) · [Referência](GUIDE.pt-BR.md)

## 1. Confira o sistema

Ambiente de referência: Arch Linux, Bash, Git, Python 3.10+ com curses, systemd de usuário e JDK 21 (com `javac`). Os scripts preferem `/opt/bisq-java/bin` e, na ausência dele, usam o Java do PATH. Use uma máquina pessoal de confiança. O projeto não atende à Bisq 2.

Instale o daemon e a CLI da [Bisq 1](https://github.com/bisq-network/bisq/releases/tag/v1.10.13) na mesma versão. Testado na **1.10.13**. Confira a assinatura da distribuição oficial. O app gráfico sozinho não fornece os executáveis e as bibliotecas necessários.

```bash
python3 --version
systemctl --user is-active default.target
ls /usr/bin/bisq-{cli,daemon}
ls -d /opt/bisq-{cli,daemon}/lib
```

Se algum caminho não existir, pare. O instalador não baixa a Bisq nem compila suas bibliotecas. Para compilar do código-fonte, consulte o [guia da Bisq](https://github.com/bisq-network/bisq/blob/v1.10.13/docs/build.md). Confira se as portas 10098 (API local) e 10099 (nó) estão livres.

**Migrando de um perfil compartilhado?** Confira as negociações em andamento no app antes de programar a parada. Pare os serviços antigos com `systemctl --user stop bisq-offer-monitor.service bisq-daemon.service`. Nunca copie nem vincule a carteira pessoal ao detector. O novo monitor consulta o livro público, não acompanha negociações pessoais nem gera endereços de depósito. O estado local antigo pode conter histórico privado.

## 2. Instale sem sudo

```bash
git clone https://github.com/ArthurBogiano/bisq-advanced-monitor.git
cd bisq-advanced-monitor
./install.sh
export PATH="$HOME/.local/bin:$PATH"
```

Se já clonou o projeto, entre na pasta e pule o clone. Se necessário, adicione o `export` ao perfil do shell. O instalador compila o coletor Java, habilita os serviços para o login e cria uma senha do detector. Preserva as configurações existentes e não inicia os serviços imediatamente. Nunca envie essa senha ao Telegram.

## 3. Configure o Telegram

Crie um bot exclusivo com `/newbot` no [@BotFather](https://t.me/BotFather). Adicione-o a um grupo privado de confiança. Envie ali `/start@NomeDoSeuBot`, com o nome de usuário correto. Ele precisa de permissão para enviar mensagens, não de ser administrador.

```bash
python3 tools/chat-id.py
nano ~/.config/bisq-monitor/telegram.env
chmod 600 ~/.config/bisq-monitor/telegram.env
```

A ferramenta opcional consulta as mensagens pendentes uma vez via [getUpdates](https://core.telegram.org/bots/api#getupdates) e exibe apenas os grupos com o comando de início. Use em um terminal privado **antes** de iniciar o monitor. Ela não grava o token. Se já sabe o ID do grupo, pule a primeira linha.

Substitua os dois `CHANGE_ME` no arquivo local: `TELEGRAM_BOT_TOKEN` pelo token do BotFather e `TELEGRAM_CHAT_ID` pelo ID do grupo, incluindo o sinal de menos. Use valores sem aspas. Nunca edite o modelo do repositório nem compartilhe capturas com esses dados.

## 4. Leia os termos da Bisq

Em um perfil novo ou quando os [termos mudarem](https://github.com/bisq-network/bisq/blob/v1.10.13/docs/specifications/application/terms-acceptance.md), pare os serviços se estiverem ativos. Execute `./tools/first-run` em um terminal privado. A Bisq exibe os termos e encerra se ainda não houve aceite. Caso já tenham sido aceitos, o daemon inicia: pressione Ctrl+C e aguarde o encerramento antes de prosseguir.

Somente se leu e concorda com os termos atuais, execute `./tools/first-run --acceptTerms=true` uma única vez. Aguarde a inicialização, use Ctrl+C e espere o encerramento completo. Não deixe a opção fixa no serviço, pois isso poderia aceitar termos futuros. Se discordar, desabilite os serviços.

## 5. Inicie e confira

```bash
systemctl --user start bisq-daemon.service bisq-offer-monitor.service
systemctl --user is-active bisq-daemon.service bisq-offer-monitor.service
bisqctl getversion
bisqctl getdaostatus
bisq-top
```

Aguarde a conexão ao Tor, à rede e a sincronização do DAO. Os dois serviços devem ficar ativos e `getdaostatus` deve passar a `true`. Procure **Detector: ONLINE** e **DAO: OK** no painel. Envie `/set_min_lucro` para testar a resposta sem zerar a fila. Para iniciar antes do login, opcionalmente execute `sudo loginctl enable-linger "$USER"`.

| Sintoma | O que conferir |
| --- | --- |
| Comando não encontrado | Tente `~/.local/bin/bisq-top`. Confira o PATH e o usuário da instalação. |
| Daemon reiniciando | Leia `journalctl --user -u bisq-daemon.service -n 60` em privado. Confira termos, portas, permissões e processos duplicados. |
| Sem dados públicos | Aguarde o DAO. Teste `bisqctl getoffers --direction=sell --currency-code=BRL`. Recompile o coletor após atualizar a Bisq. |
| Sem alertas | Confira `/set_min_lucro`, credenciais, permissões e se outro processo ou webhook usa o bot. Nem toda oferta do painel atinge o mínimo. |

## Manutenção

Na branch `main`, sem alterações locais:

```bash
git pull --ff-only
./install.sh
systemctl --user restart bisq-daemon.service bisq-offer-monitor.service
```

Revise os termos se a Bisq pedir. Para desabilitar o início automático, use `systemctl --user disable --now bisq-offer-monitor.service bisq-daemon.service`. Isso preserva os perfis, configurações e histórico.

### Atualizador opcional do Arch Linux

**Separado, com privilégios de administrador.** No Arch com pacotes `bisq-cli`, `bisq-daemon` e `bisq-desktop`, a verificação ocorre entre 06:00 e 06:30, hora local. Se houver atualização da Bisq nos repositórios do Arch, ele executa uma **atualização completa do sistema sem confirmação** (`pacman -Syu --noconfirm`), reinicia os serviços e testa a API. Para compilações locais, só avisa sobre novas versões oficiais. Não atualiza o código deste projeto.

Execute somente se aceitar essa política, pela conta do monitor:

```bash
sudo pacman -S --needed pacman-contrib
sudo ./install-updater.sh
sudo /usr/local/sbin/bisq-auto-update --check
```

A opção `--check` apenas consulta. A instalação do timer ativa a rotina imediatamente e pode disparar uma execução pendente. `--notify-test` envia mensagem real. Para desligar: `sudo systemctl disable --now bisq-auto-update.timer`.
