#!/usr/bin/env bash
set -euo pipefail

project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
[[ $EUID -eq 0 ]] || { echo "Execute com sudo: sudo ./install-updater.sh" >&2; exit 1; }
monitor_user="${BISQ_USER:-${SUDO_USER:-}}"
if [[ ! "$monitor_user" =~ ^[a-zA-Z_][a-zA-Z0-9_.-]*$ ]] ||
        ! id "$monitor_user" >/dev/null 2>&1 || [[ $(id -u "$monitor_user") == 0 ]]; then
    echo "Execute com sudo a partir da conta do monitor." >&2
    exit 1
fi

install -m 755 "$project_dir/bin/bisq-auto-update" /usr/local/sbin/bisq-auto-update
install -m 644 "$project_dir/systemd/bisq-auto-update.service" /etc/systemd/system/
install -d -m 755 /etc/systemd/system/bisq-auto-update.service.d
printf '[Service]\nEnvironment=BISQ_USER=%s\n' "$monitor_user" > /etc/systemd/system/bisq-auto-update.service.d/monitor.conf
install -m 644 "$project_dir/systemd/bisq-auto-update.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now bisq-auto-update.timer
systemctl list-timers bisq-auto-update.timer --no-pager
