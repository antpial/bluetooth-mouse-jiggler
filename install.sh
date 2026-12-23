#!/usr/bin/env bash
# Instalacja systemowa jigglera. Uruchom:  sudo ./install.sh
# Po zmianach w kodzie uruchom ponownie, żeby zaktualizować /opt/jiggler.
set -euo pipefail

[[ $EUID -eq 0 ]] || { echo "Uruchom przez sudo: sudo ./install.sh" >&2; exit 1; }
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX=/opt/jiggler
DROPIN=/etc/systemd/system/bluetooth.service.d/bluetooth-noinput.conf

echo "==> Kod programu -> $PREFIX (właściciel: root, tylko do odczytu)"
# Usługa działa jako root, więc jej kod nie może leżeć w katalogu, który
# zwykły użytkownik może zmienić (inaczej byłaby to furtka do roota).
rm -rf "$PREFIX"
install -d -m 755 "$PREFIX"
cp -r "$SRC/jiggler" "$PREFIX/"
find "$PREFIX" -name __pycache__ -prune -exec rm -rf {} +
chown -R root:root "$PREFIX"
chmod -R u=rwX,go=rX "$PREFIX"

echo "==> Katalog stanu /var/lib/jiggler (zapamiętany adres slave'a)"
install -d -m 755 /var/lib/jiggler

echo "==> Ustawienia /etc/jiggler (zapis dla grupy sudo, czyli dla okienka)"
# setgid (2775): nowe pliki dziedziczą grupę sudo, więc okienko może je podmieniać.
install -d -m 2775 -o root -g sudo /etc/jiggler
if [[ ! -f /etc/jiggler/settings.json ]]; then
    echo '{}' > /etc/jiggler/settings.json
fi
chown root:sudo /etc/jiggler/settings.json
chmod 664 /etc/jiggler/settings.json

echo "==> Usługi systemd, reguła polkit, skrót w menu aplikacji"
install -m 644 "$SRC/systemd/jiggler.service" "$SRC/systemd/jiggler-pair.service" /etc/systemd/system/
install -m 644 "$SRC/polkit/50-jiggler.rules" /etc/polkit-1/rules.d/
install -m 644 "$SRC/desktop/jiggler.desktop" /usr/share/applications/
install -D -m 644 "$SRC/jiggler/gui/icon.png" /usr/share/icons/hicolor/256x256/apps/jiggler.png
gtk-update-icon-cache -q /usr/share/icons/hicolor 2>/dev/null || true

bluetooth_changed=0
if ! cmp -s "$SRC/systemd/bluetooth-noinput.conf" "$DROPIN"; then
    echo "==> bluetoothd bez wtyczki input"
    install -D -m 644 "$SRC/systemd/bluetooth-noinput.conf" "$DROPIN"
    bluetooth_changed=1
fi

systemctl daemon-reload
if (( bluetooth_changed )); then
    systemctl restart bluetooth
fi
systemctl try-restart jiggler.service jiggler-pair.service

echo "Gotowe. Uruchom aplikację 'Jiggler' z menu albo: python3 -m jiggler.gui (w $PREFIX)"
