"""Okienko do sterowania jigglerem:  python3 -m jiggler.gui

Okienko działa bez roota i samo nie rusza myszą. Steruje dwiema usługami
systemd zainstalowanymi przez install.sh:
    jiggler.service       zwykła praca (łączy się z zapamiętanym slave'em)
    jiggler-pair.service  parowanie nowego slave'a, potem zwykła praca

Zgodę na start/stop bez hasła daje reguła polkit (polkit/50-jiggler.rules).
Stan połączenia okienko czyta z logów usług (journalctl), a ustawienia ruchu
zapisuje do /etc/jiggler/settings.json, który jiggler śledzi w locie.

Moduły (od logiki do wyglądu):
    model.py    stan połączenia z logów, lista urządzeń, formatowanie (bez Tk)
    system.py   systemctl, bluetoothctl, journalctl
    theme.py    paleta i czcionki: motyw "las": mech, kora, len, woda
    widgets.py  własne widżety na Canvas: zaokrąglone karty i przyciski,
                suwak-łodyga, kamyk statusu, nagłówek z gałązką
    dachshund.py  jamnik w stopce (kliknij go)
    window.py   układ okna i reakcje na kliknięcia
"""
