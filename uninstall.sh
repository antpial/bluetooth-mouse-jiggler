#!/usr/bin/env bash
# Usuwa wszystko, co zainstalował install.sh, i przywraca zwykły bluetoothd.
# Uruchom:  sudo ./uninstall.sh
set -euo pipefail

[[ $EUID -eq 0 ]] || { echo "Uruchom przez sudo: sudo ./uninstall.sh" >&2; exit 1; }

systemctl disable --now jiggler.service jiggler-pair.service 2>/dev/null || true
rm -f /etc/systemd/system/jiggler.service /etc/systemd/system/jiggler-pair.service \
      /etc/systemd/system/bluetooth.service.d/bluetooth-noinput.conf \
      /etc/polkit-1/rules.d/50-jiggler.rules \
      /usr/share/applications/jiggler.desktop \
      /usr/share/icons/hicolor/256x256/apps/jiggler.png
rm -rf /opt/jiggler /var/lib/jiggler /etc/jiggler
systemctl daemon-reload
systemctl restart bluetooth
echo "Odinstalowano. Własne myszy i klawiatury Bluetooth mastera znowu działają."
