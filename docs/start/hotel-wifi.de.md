---
layout: guide
lang: de
title: "WLAN im Hotel, Café oder am Flughafen"
description: "Melden Sie sich zuerst auf der WLAN-Anmeldeseite an. Danach verbindet sich Proxy Workbench von selbst."
entrance: open
order: 36
---

# WLAN im Hotel, Café oder am Flughafen

[English](hotel-wifi.md)

WLAN im Hotel, Café oder am Flughafen verlangt zuerst eine Anmeldung auf einer eigenen Seite. Ein VPN kann diese Seite blockieren oder beim Verbinden hängen bleiben.

1. Verbinden Sie sich mit dem Hotel- oder Café-WLAN und öffnen Sie dann Proxy Workbench. Gehen Sie am Computer zu **Internet → Verbinden**; tippen Sie auf Android auf **Verbinden**.
2. Wenn die App meldet, dass Sie sich zuerst im Netz anmelden müssen: Öffnen Sie am Computer eine beliebige normale Seite im Browser, damit die WLAN-Anmeldeseite erscheint. Tippen Sie auf Android auf **Anmeldeseite öffnen** (oder **Anmelden**): Nur diese Anmeldeseite läuft am VPN vorbei, während Ihre anderen Apps geschützt bleiben.
3. Melden Sie sich an (Zimmernummer, Zugangscode oder Bestätigungsknopf) und schließen Sie die Anmeldeseite.
4. Warten Sie ein paar Sekunden. Am Computer läuft die Suche von selbst weiter (die App wartet bis zu 30 Minuten). Auf Android startet die Suche nach der Anmeldung von selbst.
5. Für künftige Reisen öffnen Sie am Computer **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen → Fremde Netze**, markieren Ihr Heim-WLAN mit **Das ist mein Netz** und aktivieren **VPN in Netzen einschalten, die ich nicht als meine markiert habe**. Die ersten Sekunden in einem neuen Netz laufen noch ohne VPN.

Wenn **Meine Adresse immer verbergen**, der Schutz **Doppelt** oder Tor eingeschaltet ist, bleibt das Internet gesperrt, bis die Verbindung steht. Klicken Sie zuerst auf **Trennen**, melden Sie sich auf der WLAN-Seite an und klicken Sie dann erneut auf **Verbinden** ([Alles über die Verbindung](../vpn/connection-control.md)).

Geben Sie im öffentlichen WLAN über kostenlose Server von Fremden niemals Passwörter ein und öffnen Sie kein Online-Banking ([Wie sicher ist das?](is-it-safe.de.md)).

## Wenn es nicht geklappt hat

- **Die Anmeldeseite öffnet sich nicht.** Klicken Sie auf **Trennen**, öffnen Sie eine normale Seite im Browser, damit die Anmeldeseite erscheint, melden Sie sich an und klicken Sie dann erneut auf **Verbinden**.
- **Nach der Anmeldung immer noch keine Verbindung.** Warten Sie kurz und klicken Sie auf **Erneut versuchen**, oder prüfen Sie, ob das Hotel-WLAN VPN-Ports sperrt ([Verbunden, aber nichts öffnet sich](connected-but-nothing-opens.de.md)).
- **Die App fragt nicht, ob sie fortfahren soll.** Lassen Sie Proxy Workbench während der Anmeldung geöffnet. Passiert weiterhin nichts, klicken Sie selbst auf **Verbinden**.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
