---
layout: guide
lang: de
title: "Ein Hinweis für Journalistinnen und Journalisten"
description: "Was ein VPN schützt, was es nicht verbirgt und wann Sie stattdessen den Tor Browser nutzen sollten."
entrance: open
order: 4.3
---

# Ein Hinweis für Journalistinnen und Journalisten

[English](for-journalists.md)

Sie arbeiten mit sensiblen Quellen oder gesperrten Websites und müssen wissen, was ein VPN schützt, was es preisgibt und wann Sie Tor brauchen.

1. Kennen Sie die Grenzen jedes VPNs. Ein VPN verschiebt das Vertrauen von Ihrem Internetanbieter zum Serverbetreiber. Nutzen Sie niemals kostenlose Server von Fremden für Quellen, Entwürfe, Konten oder Passwörter ([Wie sicher ist das?](is-it-safe.de.md)). Ihr Anbieter kann weiterhin erkennen, dass Sie ein VPN nutzen, und jede Website, bei der Sie sich anmelden, kennt Ihr Konto weiterhin.
2. Ziehen Sie für die tägliche Arbeit [Ihren eigenen Server](own-server.de.md) in Betracht. Wenn kein einzelner Server sowohl Ihre Adresse als auch Ihre besuchten Websites sehen soll, wählen Sie **Doppelt** (auf Android **Double**) oder **Abgeschirmt** (am Computer: **Internet → Alle Wege und Einstellungen → Schutz: normal, abgeschirmt oder doppelt**; auf Android: **Mehr → Schutz**; siehe [Doppelter Schutz](../vpn/double-protection.md)). Schalten Sie am Computer **Ganzer Computer** mit **Offline bleiben, wenn die Verbindung abbricht** (Kill-Switch) ein ([Festlegen, was durch das VPN läuft](whole-computer.de.md)).
3. Wenn Sie Ihre Identität schützen müssen, machen Sie sich klar, was der Tor Browser verbergen kann und was nicht. Websites können einen normalen Browser selbst über ein VPN oder Tor anhand seiner Cookies und Einstellungen erkennen. Laden Sie den [Tor Browser](https://www.torproject.org/download/) herunter und lesen Sie das [Handbuch zum Tor Browser](https://tb-manual.torproject.org/). Proxy Workbench kann auch **Über Tor** mit Brücken nutzen, wenn schnellere Wege nicht funktionieren ([Tor und WARP](../vpn/tor-and-warp.md)) – ein Netzwerk kann Tor aber trotzdem bemerken.
4. Verringern Sie die Sichtbarkeit auf dem Handy, wenn ein VPN-Symbol ein Risiko darstellt. Öffnen Sie auf Android **Mehr → Eine unauffällige App** für ein neutrales Symbol und einen neutralen Namen (Rechner, Notizen, Wetter oder Uhr), die App-Sperre oder **Alles löschen**. Android zeigt in den Systemeinstellungen weiterhin den echten Namen und während der Verbindung das VPN-Symbol in der Statusleiste an.
5. Geben Sie die App offline weiter, wenn Downloads gesperrt sind. Folgen Sie den Schritten für lokales WLAN oder eine verschlüsselte `.pwopen`-Datei auf einem USB-Stick ([Die App ohne Internet weitergeben](without-internet.de.md)).

## Wenn etwas schiefgelaufen ist

Senden Sie keine sensiblen Daten mehr. Schreiben Sie keine sensiblen Details öffentlich auf GitHub, da Beiträge und Sterne neben Ihrem Kontonamen sichtbar sind. Wenn Sie Zugangsdaten auf einem fremden Server eingegeben oder eine [Zertifikatswarnung](certificate-error.de.md) gesehen haben, folgen Sie den Schritten zur Wiederherstellung unter [Wie sicher ist das?](is-it-safe.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
