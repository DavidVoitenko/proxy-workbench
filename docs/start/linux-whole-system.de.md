---
layout: guide
lang: de
title: "Ganzes Linux über eine Adresse leiten"
description: "Leiten Sie das gesamte Linux-System mit Testlauf und Prüfung über eine einzige Proxy- oder Serveradresse."
entrance: expert
order: 36
---

# Ganzes Linux über eine Adresse leiten

[English](linux-whole-system.md)

Proxy-Einstellungen im Browser lassen Terminal-Tools, Hintergrunddienste und viele Linux-Programme weiter direkt laufen. Mit einem fertigen Befehl und einer Prüfung können Sie den gesamten Linux-Rechner über eine Adresse leiten.

Auf dem Desktop starten Sie die App als normaler Benutzer. Wählen Sie unter **Internet → Alle Wege und Einstellungen** den Punkt [Ganzer Computer](whole-computer.de.md). Das System fragt nur für den Teil, der das Netzwerk einrichtet, über polkit nach Ihrer Erlaubnis.

Die Befehle unten sind für einen Server mit einer Systeminstallation von `proxy-workbench`. Führen Sie das AppImage nicht als root aus. Der volle Schutz (`--device --kill-switch`) braucht den Linux-Kernel 5.12 oder neuer, nftables-Unterstützung (`nf_tables`) und den Befehl `ip`. Sie müssen iptables-Regeln nicht von Hand ändern. Für den automatischen Start wird `systemd` benötigt. Jeder Benutzer hat eigene Schlüssel; verwenden Sie daher bei allen Schritten dasselbe Konto.

1. Installieren Sie die Komponente Mihomo für root: `sudo proxy-workbench unblock install`.
2. Speichern Sie Ihre Adresse (einen Proxy wie `socks5://user:pass@host:port`, `http://...` oder einen Server-Link wie `vless://...`, `wireguard://...`): `sudo proxy-workbench unblock add`, fügen Sie die Zeile ein und drücken Sie Strg+D. Bei einem einfachen `host:port`-Proxy ohne Schema ergänzen Sie `--kind socks5` oder `--kind http`.
3. Starten Sie zuerst mit einem fünfminütigen Testlauf, damit bei Verbindungsverlust alles von selbst zurückkehrt:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   Über SSH erkennt die App den SSH-Port und hält ihn erreichbar. Wenn sie den Port nicht findet, ergänzen Sie `--open-port 22`. Entfernen Sie nach dem Test `--try-minutes 5` (oder ersetzen Sie `--own` durch `--auto --agree` für öffentliche Server).
4. Prüfen Sie in einem zweiten Terminal den Zustand und die sichtbare Ausgangsadresse:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Trennen Sie die Verbindung mit `Strg+C` oder `sudo proxy-workbench unblock down`. Für den automatischen Start mit Linux:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

## Wenn es nicht geklappt hat

- **Ein anderes VPN (WireGuard, Tailscale) ist aktiv.** `--device` bricht ab, damit dieser Tunnel erhalten bleibt. Schalten Sie ihn zuerst aus oder melden Sie sich über direktes SSH an.
- **Root meldet, dass keine Schlüssel vorhanden sind.** `add` ohne `sudo` hat die Schlüssel für Ihren normalen Benutzer gespeichert. Führen Sie `sudo proxy-workbench unblock add` aus.
- **Ein eingehender Dienst-Port muss offen bleiben.** Fügen Sie `--open-port PORT` hinzu (TCP auf dem Host selbst; Docker-Container bleiben vom Kill-Switch blockiert).
- **Mehr Details.** Siehe [Ein Linux-Server ohne Bildschirm](../vpn/linux-server.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
