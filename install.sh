#!/usr/bin/env bash
set -euo pipefail

project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)

[[ $EUID -ne 0 ]] || { echo "Execute ./install.sh como usuário normal, sem sudo." >&2; exit 1; }
for command in python3 systemctl; do
    command -v "$command" >/dev/null || { echo "Dependência ausente: $command" >&2; exit 1; }
done
compiler=javac
if [[ -x /opt/bisq-java/bin/javac ]]; then compiler=/opt/bisq-java/bin/javac; fi
command -v "$compiler" >/dev/null || { echo "Instale um JDK 21." >&2; exit 1; }
for lib in /opt/bisq-cli/lib /opt/bisq-daemon/lib; do
    compgen -G "$lib/*.jar" >/dev/null || { echo "Bibliotecas ausentes: $lib" >&2; exit 1; }
done
for binary in /usr/bin/bisq-daemon /usr/bin/bisq-cli; do
    [[ -x "$binary" ]] || { echo "Bisq headless ausente: $binary" >&2; exit 1; }
done

detector_dir="$HOME/.local/share/BisqDetector"
if [[ -L "$detector_dir" || "$detector_dir" -ef "$HOME/.local/share/Bisq" ]]; then
    echo "O detector precisa de um diretório próprio, sem links para a carteira pessoal." >&2
    exit 1
fi
install -d -m 700 "$detector_dir" "$HOME/.config/bisq-monitor" "$HOME/.local/state/bisq-monitor"
install -d "$HOME/.local/bin" "$HOME/.config/systemd/user" "$HOME/.local/share/applications"
install -d "$HOME/.local/lib/bisq-monitor"
"$compiler" --release 21 -cp '/opt/bisq-cli/lib/*:/opt/bisq-daemon/lib/*' -d "$HOME/.local/lib/bisq-monitor" \
    "$project_dir/src/BisqOfferDetails.java"
detector_env="$HOME/.config/bisq-monitor/detector.env"
if [[ ! -e "$detector_env" ]]; then
    (umask 077; set -o noclobber
        python3 -c 'import secrets; print("BISQ_DETECTOR_API_PASSWORD=" + secrets.token_hex(32))' > "$detector_env")
fi
install -m 700 "$project_dir/src/bisq-offer-monitor.py" "$HOME/.local/bin/"
install -m 700 "$project_dir/bin/bisq-top" "$HOME/.local/bin/"
install -m 700 "$project_dir/bin/bisqctl" "$HOME/.local/bin/"
install -m 700 "$project_dir/bin/bisq-gui" "$HOME/.local/bin/"
install -m 700 "$project_dir/bin/bisq-offer-details" "$HOME/.local/bin/"
install -m 644 "$project_dir/config/bisq-desktop.desktop" "$HOME/.local/share/applications/"
install -m 644 "$project_dir/systemd/bisq-daemon.service" \
    "$project_dir/systemd/bisq-offer-monitor.service" "$HOME/.config/systemd/user/"
if [[ ! -f "$HOME/.config/bisq-monitor/telegram.env" ]]; then
    install -m 600 "$project_dir/config/telegram.env.example" "$HOME/.config/bisq-monitor/telegram.env"
    echo "Edite ~/.config/bisq-monitor/telegram.env antes de iniciar o monitor." >&2
fi

systemctl --user daemon-reload
systemctl --user enable bisq-daemon.service bisq-offer-monitor.service

echo "Instalação concluída. Configure os arquivos .env e execute:"
echo "Em um perfil novo, leia primeiro a seção sobre os termos da Bisq em docs/SETUP.pt-BR.md."
echo "  systemctl --user start bisq-daemon.service bisq-offer-monitor.service"
echo "  bisq-top"
