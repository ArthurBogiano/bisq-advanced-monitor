# Install the detector

[← README](../README.md) · [Português](SETUP.pt-BR.md) · [Reference](GUIDE.md)

## 1. Check your system

Target: Arch Linux, Bash, Git, Python 3.10+ with curses, user systemd and JDK 21 (including `javac`). The scripts prefer `/opt/bisq-java/bin` and otherwise use Java on your PATH. Use a trusted single-user machine. This is not a Bisq 2 client.

Install matching [Bisq 1](https://github.com/bisq-network/bisq/releases/tag/v1.10.13) CLI and daemon builds first. Tested on **1.10.13**. Verify the upstream signature. The desktop installer alone does not supply this layout. You need executable wrappers and the corresponding complete Java library directories, not just a renamed desktop executable.

```bash
python3 --version
systemctl --user is-active default.target
ls /usr/bin/bisq-{cli,daemon}
ls -d /opt/bisq-{cli,daemon}/lib
```

If a path is missing, stop. The installer does not download Bisq or build its JARs. For source builds, see [Bisq's build guide](https://github.com/bisq-network/bisq/blob/v1.10.13/docs/build.md). Check that ports 10098 (local API) and 10099 (node) are available.

**Migrating from a shared profile?** Review any active trades in the desktop app before scheduling downtime. Stop the old monitor and daemon first: `systemctl --user stop bisq-offer-monitor.service bisq-daemon.service`. Do not copy or link your wallet into the detector folder. The new monitor watches the public book; it no longer watches personal trades or issues deposit addresses. Existing local state can contain private history. Keep it private.

## 2. Install without sudo

```bash
git clone https://github.com/ArthurBogiano/bisq-advanced-monitor.git
cd bisq-advanced-monitor
./install.sh
export PATH="$HOME/.local/bin:$PATH"
```

Skip the clone if you already have a checkout. Add the PATH export to your shell profile if needed. The installer compiles the Java helper, enables (but does not start) both user services and creates a detector password. It preserves existing configuration. Never paste that password into Telegram.

## 3. Set up a private Telegram group

Create a dedicated bot with `/newbot` in [@BotFather](https://t.me/BotFather). Add the bot to a trusted private group and send `/start@YourBotName` there, using its username. Allow it to send messages. The bot does not need administrator privileges.

```bash
python3 tools/chat-id.py
nano ~/.config/bisq-monitor/telegram.env
chmod 600 ~/.config/bisq-monitor/telegram.env
```

The optional helper reads pending messages once using [getUpdates](https://core.telegram.org/bots/api#getupdates) and prints only groups with a start command. Run it **before** polling starts, in a private terminal. It never saves the token. If you already know the ID, skip the helper.

Replace both `CHANGE_ME` values in the file: `TELEGRAM_BOT_TOKEN` from BotFather and `TELEGRAM_CHAT_ID` for the correct group, including the minus sign. Use plain values without quotes. Never edit the tracked example. Do not share the token, terminal output or screenshots.

## 4. Review the Bisq terms

On a new profile or after a [terms change](https://github.com/bisq-network/bisq/blob/v1.10.13/docs/specifications/application/terms-acceptance.md), stop both services if running. Run `./tools/first-run` in a private terminal. Bisq prints its terms and exits if acceptance is required. If already accepted, it will start instead; stop it gracefully with Ctrl+C before proceeding.

Only if you have read and accept the current terms, run `./tools/first-run --acceptTerms=true` once. Let startup complete, then press Ctrl+C and wait for shutdown. Never persist that flag in a service: it could accept future changes without review. If you decline, leave the services disabled.

## 5. Start and verify

```bash
systemctl --user start bisq-daemon.service bisq-offer-monitor.service
systemctl --user is-active bisq-daemon.service bisq-offer-monitor.service
bisqctl getversion
bisqctl getdaostatus
bisq-top
```

Allow time for Tor, peers and DAO synchronization. Both units should be active; `getdaostatus` should eventually be `true`. Wait for **Detector: ONLINE** and **DAO: OK**. Send `/set_min_lucro` in the group to check the bot without triggering a rescan. For startup before login, optionally run `sudo loginctl enable-linger "$USER"`.

| Symptom | Check |
| --- | --- |
| Command not found | Try `~/.local/bin/bisq-top`. Check PATH and that you installed as the same user. |
| Daemon keeps restarting | Inspect `journalctl --user -u bisq-daemon.service -n 60` privately. Check terms, ports, permissions and duplicate processes. |
| No public data | Wait for DAO sync. Check `bisqctl getoffers --direction=sell --currency-code=BRL`. Rebuild the helper after Bisq upgrades. |
| No Telegram alert | Check `/set_min_lucro`, both credentials, bot permissions and any other poller or webhook. Some candidates miss the fee-adjusted minimum. |

## Maintenance

For a clean checkout on `main`:

```bash
git pull --ff-only
./install.sh
systemctl --user restart bisq-daemon.service bisq-offer-monitor.service
```

Recheck terms if Bisq asks. To stop automatic startup, use `systemctl --user disable --now bisq-offer-monitor.service bisq-daemon.service`. This preserves both profiles, configuration and state.

### Optional Arch updater

**Separate, privileged and not required.** On Arch with packages named `bisq-cli`, `bisq-daemon` and `bisq-desktop`, this timer checks daily around 06:00–06:30 local time. If a Bisq package has an Arch update, it runs a **full unattended system upgrade** (`pacman -Syu --noconfirm`), restarts the services and checks the API. For source builds it only notifies about a newer upstream tag. It does not update this Git checkout.

Run only if you accept that policy. From the monitor account:

```bash
sudo pacman -S --needed pacman-contrib
sudo ./install-updater.sh
sudo /usr/local/sbin/bisq-auto-update --check
```

Only `--check` is read-only; installing the persistent timer enables it immediately and can catch up a missed run. `--notify-test` sends a real message. To disable the timer: `sudo systemctl disable --now bisq-auto-update.timer`.
