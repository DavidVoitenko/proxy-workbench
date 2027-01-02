---
layout: guide
lang: de
title: "Kostenloses VPN über kostenlose Proxys"
description: "Die App findet kostenlose Proxys, prüft sie für Ihre Websites und verbindet Sie über einen funktionierenden Proxy."
entrance: open
order: 11
---

# Kostenloses VPN über kostenlose Proxys

[English](free-proxies-vpn.md)

Die Schaltfläche **Verbinden** probiert kostenlose Proxys bereits aus, wenn nichts Besseres gefunden wird. Diese Anleitung ist für den Fall, dass Sie gezielt kostenlose Proxys nutzen möchten, zum Beispiel für eine einzelne Website.

**Die Schaltfläche, die Sie brauchen: Finden und verbinden**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Alle Wege und Einstellungen** und dann auf **Kostenlose Wege: ohne Server, Telegram**.
3. Öffnen Sie **Von der App gefundene und geprüfte kostenlose Proxys**.
4. Geben Sie die gewünschte Website ein oder lassen Sie das Feld leer.
5. Aktivieren Sie **Ich verstehe das Risiko und gebe keine Passwörter ein** und klicken Sie auf **Finden und verbinden**. Die App liest öffentliche Listen ein und zeigt den Fortschritt an: **Es wird geprüft, welche funktionieren**.
6. Sobald **Sie sind verbunden** angezeigt wird, öffnen Sie die Website.

<img src="../assets/screenshots/open/free-proxies.webp" alt="Die App zählt geprüfte kostenlose Proxys" width="440">

## Was die App prüft

- Ob sich die angegebene Website tatsächlich über den Proxy öffnen lässt.
- Ob jemand in diesem Moment das Zertifikat dieser Website austauscht. Ein Proxy, bei dem das auffällt, wird aussortiert.
- Ob der Proxy noch funktioniert. Fällt er aus, nimmt die App den nächsten und weist Sie darauf hin, wenn nur noch wenige übrig sind.

## Was der Betreiber eines Proxys sieht

Diese Proxys werden von Fremden betrieben. Der Betreiber sieht Ihre Adresse und die Websites, die Sie öffnen. Was Sie auf einer Website mit `https://` lesen und schreiben, kann er nicht sehen. Ihr Internetanbieter sieht weiterhin, welche Websites Sie öffnen.

**Nicht verwenden für:** Bankgeschäfte, E-Mails, die Arbeit oder alles, wofür Sie ein Passwort brauchen. Nutzen Sie dafür [Ihren eigenen Proxy](own-proxy.de.md).

## Wenn es nicht funktioniert

- **Es wurden keine Proxys gefunden.** Lassen Sie das Feld für die Website leer und klicken Sie noch einmal auf die Schaltfläche.
- **Es ist langsam.** Bei kostenlosen Proxys ist das normal. Klicken Sie auf **Weitere kostenlose Proxys suchen**.
- **Es hat funktioniert und dann plötzlich nicht mehr.** Kostenlose Proxys halten oft nur Stunden, nicht Monate. Starten Sie die Suche erneut.
- **Sie brauchen die Adressen selbst.** Siehe [Funktionierende kostenlose Proxys finden](find-free-proxies.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
