---
layout: guide
lang: de
title: "Geschwindigkeit und Adresse prüfen"
description: "Ein Knopf zeigt, wie schnell der Server ist, welche Adresse Websites sehen und ob etwas am VPN vorbeigeht."
entrance: open
order: 13
---

# Geschwindigkeit und Adresse prüfen

[English](check-connection.md)

Sie sind verbunden und möchten wissen, ob der Server gut ist? Ein Knopf beantwortet drei Fragen: Ist er schnell, nehmen Websites seine Adresse an und geht etwas am VPN vorbei?

**Diesen Knopf brauchen Sie: Geschwindigkeit und Sauberkeit**

## Verbindung in diesem Browser prüfen

Öffnen Sie [Ist VPN an?](https://proxyworkbench.com/vpn-check.de.html). **Genauer prüfen** ist optional. Dabei werden DNS über bash.ws, WebRTC über Cloudflare STUN und Ihre sichtbare Adresse über Cloudflare geprüft. Diese Dienste sehen die Adresse, die für den Test verwendet wird. Schließen Sie die Seite, um den Test zu beenden. Das Ergebnis im Browser bestätigt nicht, wie sich eine andere App verbindet.

Am Computer bedeutet **Nach der Ausgangsadresse**, dass die App die Adresse geprüft hat, die Websites sehen. **Nach der Liste** und **Nach Name oder Serveradresse** sind Hinweise. Achten Sie auf den Zeitpunkt der Prüfung. **Noch nicht geprüft** bedeutet, dass es noch keine Messung gibt.

## Auf dem Computer

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Klicken Sie auf **Verbinden**.
2. Klicken Sie auf **Geschwindigkeit und Sauberkeit**. Drei Karten füllen sich nacheinander, meist in einer halben Minute.
3. Ist eine Karte schlecht? Klicken Sie darin auf **Anderer Server**. Die App nimmt den nächsten Server und prüft erneut.

<img src="../assets/screenshots/open/speed-check.de.webp" alt="Drei Karten: Geschwindigkeit, saubere Adresse und Lecks" width="440">

## Auf einem Android-Handy

1. Warten Sie in [Workbench VPN](phone-android.de.md), bis **Verbunden** angezeigt wird, und tippen Sie dann auf **Mehr** und **Geschwindigkeit und Adresse**. Dieselbe Seite öffnet sich über die Karte mit dem Datenverkehr auf der Hauptseite.
2. Tippen Sie auf **Prüfen**. Das dauert etwa eine halbe Minute und verbraucht bis zu 25 MB. Bei mobilen Daten fragt die App vorher nach.
3. Ist das Ergebnis schlecht? Tippen Sie auf **Anderer Server** und wählen Sie ein anderes Land oder einen anderen Server.

## Was die Wörter bedeuten

- **Geschwindigkeit.** Die höchste Stufe reicht für 4K-Videos, **Gut** für HD-Videos, **Langsam** nur für Websites und Nachrichten.
- **IP-Adresse.** Steht die Serveradresse auf schwarzen Listen, und erkennen Websites daran ein VPN? Bei einem kostenlosen Server passiert das oft. ChatGPT und Online-Shops verlangen dann vielleicht einen Nachweis, dass Sie kein Roboter sind. Steht die Adresse auf schwarzen Listen? Nehmen Sie einen anderen Server.
- **Datenlecks.** Können Websites Ihre eigene Adresse am VPN vorbei sehen? Bei **Datenleck gefunden** verbinden Sie sich noch einmal. Bleibt es dabei? Nehmen Sie einen anderen Server.
- **Nicht gefunden, unklar, nicht geprüft.** Das ist kein Fehler des Servers. Ein Dienst hat nicht geantwortet oder zwei Dienste sind sich uneinig. Versuchen Sie es später noch einmal.

**Gut zu wissen.** Eine saubere Adresse macht einen Fremden nicht vertrauenswürdig: Geben Sie keine Passwörter ein und nutzen Sie Ihre Bank nicht über kostenlose Server. Die App fragt externe Dienste nach der Serveradresse. Welche das sind, steht auf der Seite [Datenschutz](../privacy.md).

## Wenn es nicht geklappt hat

- **Alles ist langsam, egal welchen Server Sie nehmen.** Trennen Sie die Verbindung und prüfen Sie noch einmal. Dann misst die App Ihr gewöhnliches Internet.
- **Eine Website lehnt Sie trotz sauberer Adresse ab.** Vielleicht lehnt sie alle Adressen von Rechenzentren ab. [Ein eigener Proxy](own-proxy.de.md) mit einer Privatanschluss-Adresse hilft öfter.
- **Anrufe im Browser.** Die Prüfung auf dem Handy erkennt keine Lecks im Browser. Die Prüfung am Computer prüft nur den Browser, in dem Sie sie öffnen.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
