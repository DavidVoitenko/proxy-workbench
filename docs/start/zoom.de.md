---
layout: guide
lang: de
title: "Zoom und Videokonferenzen"
description: "Beheben Sie Probleme, wenn Zoom-Anrufe einfrieren oder keine Verbindung herstellen, und wählen Sie einen geeigneten Server für Videokonferenzen."
entrance: open
order: 32
---

# Zoom und Videokonferenzen

[English](zoom.md)

Zoom-Meetings frieren ein, der Ton setzt aus oder die Verbindung klappt in Ihrem Netzwerk nicht.

## Was zu tun ist

1. [Zooms Netzwerkanleitung](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) empfiehlt, Web-Proxys für Echtzeit-Audio und -Video zu umgehen, weil Proxys Verzögerungen verursachen. Wenn es für Sie in Ordnung ist, dass Zoom Ihre IP-Adresse sieht, können Sie die App vom VPN ausnehmen ([Ein Programm über das VPN leiten](one-program.de.md)).
2. Wenn Ihr Netzwerk Zoom blockiert, öffnen Sie Proxy Workbench, wählen Sie **Internet**, klicken Sie auf **Verbinden** und schalten Sie **Ganzer Computer** ein ([Festlegen, was durch das VPN läuft](whole-computer.de.md)), damit die UDP-Verbindungen von Zoom für Ton und Bild (Ports 3478, 3479 und 8801 bis 8810 laut [Zoom-Support](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)) über das VPN laufen.
3. Wählen Sie unter **Land** ein nahe gelegenes Land ([Ein Land auswählen](choose-country.de.md)).
4. Klicken Sie vor dem Meeting auf **Geschwindigkeit und Sauberkeit**, um Geschwindigkeit und Stabilität zu prüfen ([Geschwindigkeit und Adresse prüfen](check-connection.de.md)).
5. Treten Sie einem kurzen Testanruf bei, um Mikrofon und Kamera zu prüfen.

## Auf einem Android-Handy

1. Öffnen Sie [Workbench VPN](phone-android.de.md), tippen Sie auf **Wofür: alles** und wählen Sie **Anrufe**.
2. Tippen Sie auf **Verbinden** und prüfen Sie die UDP-Verzögerung unter **Mehr** → **Spiele und Anrufe**, wenn der Ton verspätet ankommt.

Kostenlose öffentliche Server können mitten im Anruf langsamer werden oder die Verbindung verlieren. Für berufliche Anrufe oder lange Meetings ist [ein eigener Server](own-server.de.md) stabiler.

## Wenn es nicht geklappt hat

- Ton oder Bild stocken. Wählen Sie ein näher gelegenes Land oder klicken Sie auf **Anderer Server**, und schalten Sie während des Anrufs HD-Video aus.
- Zoom zeigt einen Netzwerkfehler an. Prüfen Sie, ob **Ganzer Computer** eingeschaltet ist. In Firmen- oder Schulnetzen blockieren strenge Firewalls UDP manchmal vollständig.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
