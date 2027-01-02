---
layout: guide
lang: de
title: "Kostenloses VPN für Linux ohne Registrierung"
description: "Starten Sie das AppImage ohne FUSE, installieren Sie per pipx, zeigen Sie ein Systemleisten-Symbol unter Wayland an und stellen Sie Proxy-Einstellungen unter GNOME und KDE Plasma wieder her."
entrance: open
order: 64
---

# Kostenloses VPN für Linux ohne Registrierung

[English](free-vpn-linux.md)

Sie können Proxy Workbench ohne Konto und ohne Installation ausführen. Unter Ubuntu, Debian, Fedora, Arch Linux, Linux Mint und openSUSE starten Sie am besten mit dem AppImage. Ein Browser reicht aus, um die Oberfläche zu öffnen.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.de.html">Proxy Workbench herunterladen</a></p>

## Das AppImage ohne FUSE starten

1. Wählen Sie auf der [Download-Seite](https://proxyworkbench.com/download.de.html) die passende Datei für Ihren Prozessor. Prüfen Sie dies mit `uname -m`. Wählen Sie x86_64 für `x86_64` oder ARM64 für `aarch64`.
2. Speichern Sie die Datei in einem Ordner, der Ihnen gehört und in den Sie schreiben dürfen. In den Beispielen heißt sie `Workbench.AppImage`. Vergleichen Sie die Ausgabe von `sha256sum Workbench.AppImage` mit der veröffentlichten Prüfsumme für Ihren Download.
3. Öffnen Sie ein Terminal in diesem Ordner und führen Sie diese Befehle als normaler Benutzer aus.

```sh
chmod u+x Workbench.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
```

Den ersten Befehl brauchen Sie nur einmal. Der zweite entpackt das Programm für diesen Start. Wenn FUSE verfügbar ist, können Sie die Datei auch direkt öffnen. Ihre Daten liegen daneben im Ordner `Workbench.AppImage.profile`. Behalten Sie beide Namen bei, wenn Sie das Paar verschieben.

Möchten Sie die App lieber installieren? Probieren Sie die [Installation mit einem Befehl](connect.de.md#one-command). Mit Python 3.11 oder neuer und pipx führen Sie `pipx install proxy-workbench` und danach `proxy-workbench` aus.

## Verbinden und Einstellungen wiederherstellen

1. Unter **GNOME** starten Sie die App wie gewohnt. Nutzen Sie ein normales Benutzerkonto mit der Berechtigung, GNOME-Einstellungen zu ändern. Das AppImage benötigt die Befehle `gsettings` und `gdbus`.
2. Unter **KDE Plasma** ist der Systemproxy anfangs ausgeschaltet. Um ihn zu aktivieren, beenden Sie die App vollständig und starten Sie sie mit dem Befehl unten. Bei pipx verwenden Sie `PROXY_WORKBENCH_SYSTEM_PROXY=1 proxy-workbench`.

   ```sh
   PROXY_WORKBENCH_SYSTEM_PROXY=1 APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
   ```

3. Öffnen Sie **Internet** und klicken Sie auf **Verbinden**. Lesen Sie den Hinweis. Wenn Sie nur eigene Server nutzen möchten, wählen Sie **Nur ohne fremde Server**. Betreiber kostenloser Server können Zieladressen und unverschlüsselte Daten sehen. [Mehr zu den Risiken](is-it-safe.de.md).
4. **Trennen** stellt die vorherigen Einstellungen wieder her. Lassen Sie unter KDE beim nächsten Start `PROXY_WORKBENCH_SYSTEM_PROXY=1` weg, um diese Option wieder auszuschalten.

Der Systemproxy wirkt nur auf Programme, die sich nach den HTTP- und HTTPS-Einstellungen der Desktop-Umgebung richten. Website-Ausnahmen bleiben erhalten. Andere Programme und DNS-Anfragen können weiterhin direkt ins Netz gehen. KDE benötigt den üblichen Ordner `~/.config` ohne bereits festgelegten Proxy und ohne Administratorrichtlinie. Starten Sie jedes Programm neu, das noch die alte Adresse verwendet.

Nach einem Absturz versucht ein eigener Prozess, Ihre Einstellungen wiederherzustellen. Bleibt eine Warnung bestehen, öffnen Sie dieselbe Kopie unter demselben Benutzerkonto. Bei einer Verbindung über **Gateway** wählen Sie – falls angezeigt – **Wiederherstellung prüfen** und dann **Vorherige Einstellungen wiederherstellen**. Manuelle Änderungen bleiben erhalten. Prüfen Sie sie in den Netzwerkeinstellungen Ihres Desktops.

## Ganzer Computer und Energiesparmodus

Für Terminal-Werkzeuge und Programme mit eigenen Einstellungen öffnen Sie **Internet → Alle Wege und Einstellungen → [Ganzer Computer](whole-computer.de.md)** und bestätigen die Systemabfrage. Sie benötigen `pkexec` und ein polkit-Fenster. Starten Sie die Desktop-App als normaler Benutzer. Falls bereits ein anderes VPN aktiv ist, prüfen Sie vorher dessen Status.

Prüfen Sie die Verbindung nach dem Aufwachen aus dem Energiesparmodus oder nach einem WLAN-Wechsel. Für Schutz bei Abbrüchen aktivieren Sie vorab **Offline bleiben, wenn die Verbindung abbricht**. Auf einem Server ohne Bildschirm beginnen Sie mit dem [5-Minuten-Test](linux-whole-system.de.md). Für eine WireGuard-Datei lesen Sie [WireGuard unter Linux mit Fenster](wireguard-linux-window.de.md).

## Nur eine einzelne App über das VPN senden

Wählen Sie in den Routen-Einstellungen **Programme → Nur diese Programme über das VPN**, fügen Sie die Programmdatei hinzu und schalten Sie **Ganzer Computer** ein. Im Terminal übergeben Sie `--device --only-app /path/to/program`. Andere Programme und ihre DNS-Anfragen gehen direkt ins Netz. [Mehr zur Auswahl von Programmen](whole-computer.de.md#nur-bestimmte-programme).

## Symbol in der Systemleiste unter Wayland

Wenn Sie das Symbol möchten, installieren Sie mit `pipx install --system-site-packages 'proxy-workbench[tray]'`. So kann die App die Python-Bibliotheken des Systems nutzen. Sie benötigen GTK 3, PyGObject, AppIndicator und ein Panel mit StatusNotifier-Unterstützung. Aktivieren Sie unter **Anleitung** die Option **Systemleisten-Symbol anzeigen** und klicken Sie auf **Anwenden**. Ohne Panel öffnen Sie die Oberfläche einfach erneut über dieselbe Datei oder denselben Befehl.

## Aktualisieren oder deinstallieren

- Trennen Sie vor einem Update die Verbindung und beenden Sie die App. Sichern Sie das AppImage und seinen `.profile`-Ordner gemeinsam. Für ein Update in einem separaten Ordner nutzen Sie die [Befehle, die beide Kopien prüfen](../program/portable.md#manage-a-linux-appimage-without-a-python-installation). Bei einer normalen pipx-Installation führen Sie `pipx upgrade proxy-workbench` aus.
- Stellen Sie vor dem Deinstallieren [Ihre Computereinstellungen wieder her](remove-the-app.de.md). Löschen Sie dann das AppImage oder führen Sie `pipx uninstall proxy-workbench` aus. Wenn Sie die Installation mit einem Befehl genutzt haben, führen Sie `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` aus. Ihre Daten können Sie separat behalten.

## Wenn es nicht geklappt hat

- **Das AppImage öffnet sich nicht.** Prüfen Sie den freien Speicherplatz und ob Dateien sowohl im App-Ordner als auch im temporären Ordner ausgeführt werden dürfen. Für eine Offline-Prüfung führen Sie `APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage doctor --json --api-port 0 --gateway-port 0` aus.
- **Nur Website-Namen funktionieren nicht.** Prüfen Sie, welcher Dienst für DNS zuständig ist. Nutzen Sie `resolvectl status` für systemd-resolved oder `nmcli device show` für NetworkManager. Diese Befehle zeigen nur den Status an. Geben Sie die vollständige Ausgabe nicht öffentlich weiter.
- **Kostenlose Server brechen oft ab.** Für den regelmäßigen Einsatz können Sie [Ihren eigenen Server](own-server.de.md) verbinden.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
