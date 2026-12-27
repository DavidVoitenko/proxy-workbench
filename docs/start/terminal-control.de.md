---
layout: guide
lang: de
title: "Proxy Workbench über ein Terminal steuern"
description: "Verbinden, Status und Websites prüfen sowie trennen, ohne das App-Fenster zu öffnen."
entrance: expert
order: 35
---

# Proxy Workbench über ein Terminal steuern

[English](terminal-control.md)

Sie möchten sich verbinden, prüfen ob sich eine Website öffnet, und die Verbindung über ein Terminal trennen, ohne das Fenster zu öffnen, oder eine bereits laufende Verbindung steuern.

Beim Python-Paket lautet der Befehl `proxy-workbench`. Beim Windows-Installer lautet er `proxy-workbench-cli`.

1. Installieren Sie die Verbindungskomponente einmal, falls sie fehlt: `proxy-workbench unblock install`. Wenn der Download gesperrt ist, übergeben Sie ein gespeichertes Mihomo-Archiv oder eine `.pwopen`-Datei mit `--file FILE`.
2. Optional: Speichern Sie Ihren eigenen Schlüssel oder Proxy mit `proxy-workbench unblock add` (fügen Sie die Zeile ein und drücken Sie Strg+D) oder mit `proxy-workbench unblock add --file FILE`. Für den automatischen Modus können Sie diesen Schritt überspringen.
3. Verbinden Sie sich und lassen Sie dieses Terminal geöffnet:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Fügen Sie `--agree` hinzu, um öffentliche Server ohne Rückfrage zu erlauben, oder nutzen Sie `--own` nur für Ihre eigenen Schlüssel. Lassen Sie `--system-proxy` weg, um nur einen lokalen Proxy unter `127.0.0.1:PORT` (HTTP und SOCKS5) zu erhalten. Mit `--try-minutes 5` trennt sich die Verbindung nach fünf Minuten von selbst.
4. Prüfen Sie in einem zweiten Terminal den Status und Websites:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Ohne Websitenamen testet `check` KI-Dienste.
5. Trennen Sie die Verbindung mit `Ctrl+C` im ersten Terminal oder mit `proxy-workbench unblock down` in einem anderen Terminal.
6. Für Skripte fügen Sie `--json` zu `up`, `status`, `check` oder `down` hinzu.

## Wenn es nicht geklappt hat

- **Komponente fehlt (`core_missing`).** Führen Sie zuerst `proxy-workbench unblock install` aus oder fügen Sie `--archive FILE` zu `up` hinzu.
- **Keine Schlüssel gespeichert.** Führen Sie `proxy-workbench unblock add` aus oder übergeben Sie `--auto --agree` an `up`.
- **Ein anderes Terminal sieht die Verbindung nicht.** Übergeben Sie beiden Befehlen dasselbe `--data FOLDER`.
- **Netzwerkeinstellungen blieben nach einem Absturz geändert.** Führen Sie `proxy-workbench unblock recover` aus.
- **Weitere Optionen.** Siehe [Everything about the connection](../vpn/connection-control.md) und [A Linux server without a screen](../vpn/linux-server.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
