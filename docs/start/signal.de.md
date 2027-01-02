---
layout: guide
lang: de
title: "Signal: Nachrichten, Anrufe und TLS-Proxy"
description: "Verbinden Sie Signal über VPN, öffnen Sie einen Proxy-Link oder starten Sie Ihren eigenen Signal-TLS-Proxy unter Linux."
entrance: open
order: 31
---

# Signal: Nachrichten, Anrufe und TLS-Proxy

[English](signal.md)

Signal sendet keine Nachrichten oder verbindet Sprach- und Videoanrufe in Ihrem Netz nicht.

## Was zu tun ist

1. Versuchen Sie zuerst die eingebaute Zensurumgehung in Signal (Signal-Einstellungen → Datenschutz → Erweitert → Zensurumgehung), falls sie auf Ihrem Gerät verfügbar ist.
2. Öffnen Sie am Computer Proxy Workbench, wählen Sie **Internet**, klicken Sie auf **Verbinden** und schalten Sie **Ganzer Computer** ein ([Festlegen, was durch das VPN läuft](whole-computer.de.md)), damit Signal Desktop und UDP-Anrufe über das VPN laufen.
3. Öffnen Sie auf dem Handy einen Signal-Proxy-Link (`https://signal.tube/#...`) von jemandem, dem Sie vertrauen, und bestätigen Sie in Signal ([Signal-Proxy-Hilfe](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Eigenen Signal-Proxy betreiben

1. Sie brauchen Docker unter Linux, eine Domain, die auf den Server zeigt, und ein vorhandenes Zertifikat für diesen Namen unter `/etc/letsencrypt/live/`. Verwenden Sie eine Adresse, bei der TCP-Port 443 frei ist. Jeder, der diesen Port erreichen kann, kann den Proxy für Signal nutzen.
2. Ersetzen Sie beide Beispiele durch die IPv4-Adresse und Domain Ihres Servers. Führen Sie diesen Befehl im Terminal des Servers aus:

   ```sh
   proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --confirm
   ```

3. Prüfen Sie den Plan und geben Sie zum Starten `yes` ein. Ohne `--confirm` sehen Sie nur den Plan. Scannen Sie den QR-Code oder öffnen Sie den angezeigten Link auf Ihrem Handy. Bestätigen Sie in Signal. Geben Sie den Link nur privat weiter.
4. Zum Beenden deaktivieren Sie den Proxy in Signal und führen den angezeigten Befehl mit `--stop` aus. Hinweise zur Zertifikatserneuerung finden Sie in der [Server-Anleitung](../gateway/whatsapp-proxy.md) und die eigenen Installationsschritte im [offiziellen Signal-Projekt](https://github.com/signalapp/Signal-TLS-Proxy).

## Auf einem Android-Handy

1. Öffnen Sie [Workbench VPN](phone-android.de.md), tippen Sie auf **Wofür: alles** und wählen Sie **Anrufe**.
2. Tippen Sie auf **Verbinden** und prüfen Sie **Mehr** → **Spiele und Anrufe**, falls die Sprachqualität schwankt.

Signal verschlüsselt Nachrichten und Anrufe Ende-zu-Ende. Ein Proxy- oder VPN-Server kann Ihre Nachrichten nicht lesen, ein Proxy sieht aber Ihre IP-Adresse. Signal-Anrufe brauchen TCP 443 und laufen am besten, wenn UDP (einschließlich der Ports 3478 und 10000 für Gruppenanrufe) erlaubt ist ([Signal-Hilfe](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Wenn es nicht geklappt hat

- Nachrichten funktionieren, Anrufe nicht. Der Server blockiert vielleicht UDP. Klicken Sie am Computer auf **Anderer Server** oder nutzen Sie unter Android **Spiele und Anrufe**.
- Signal Desktop bleibt offline. Prüfen Sie, ob **Ganzer Computer** eingeschaltet ist.
- Ein TLS-Proxy-Link verbindet sich nicht. Fragen Sie die Person, die ihn betreibt, oder wechseln Sie stattdessen zum VPN.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
