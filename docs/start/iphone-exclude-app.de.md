---
layout: guide
lang: de
title: "VPN auf dem iPhone für eine App ausschalten"
description: "Warum Sie unter iOS normalerweise keine einzelne App vom VPN ausschließen können und welche praktischen Umwege es auf dem iPhone gibt."
entrance: open
order: 14.4
---

# VPN auf dem iPhone für eine App ausschalten

[English](iphone-exclude-app.md)

iOS erlaubt es einer normalen VPN-App in der Regel nicht, eine andere App gezielt auszuschließen. Apple beschränkt Per-App-VPN-Regeln auf Geräte, die von einer Organisation über MDM verwaltet werden ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). Deshalb haben weder [Hiddify](https://apps.apple.com/app/id6596777532) noch [Karing](https://apps.apple.com/app/id6472431552) eine App-Ausnahmeliste wie unter Android.

## Was Sie stattdessen nutzen können

### 1. Regel nach Website-Namen (Domain)

Wenn ein Dienst das VPN ablehnt, fügen Sie seine Domain (zum Beispiel die Domain Ihrer Bank) in [Karing](https://apps.apple.com/app/id6472431552) oder [Streisand](https://apps.apple.com/app/id6450534064) zu den Regeln für direkte Verbindungen hinzu. Anfragen an diese Domain laufen direkt, während der übrige Verkehr im VPN bleibt.

### 2. VPN ausschalten, solange diese App geöffnet ist

Erstellen Sie mit Apples App **Kurzbefehle** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) und **Karing** zwei Automationen:

1. **Automation → + → App**: Wählen Sie die App, wählen Sie **Wird geöffnet**, dann **Sofort ausführen** und fügen Sie die Aktion von **Karing** zum Ausschalten des VPNs hinzu.
2. Erstellen Sie eine zweite Automation mit **Wird geschlossen**, die **Karing** wieder einschaltet.

Die vollständigen Schritte finden Sie unter [VPN auf dem iPhone automatisch starten](iphone-auto-vpn.de.md). Beachten Sie: Solange diese App geöffnet ist, läuft der gesamte Verkehr des iPhones direkt ohne VPN.

### 3. Regionale Regeln in der App

Wählen Sie bei der Einrichtung Ihr aktuelles Land: **Region** in [Hiddify](https://apps.apple.com/app/id6596777532) oder **Land oder Region** (Country Or Region) in [Karing](https://apps.apple.com/app/id6472431552). So laufen viele lokale Websites automatisch direkt, ohne dass Sie eine eigene Liste pflegen müssen.

### 4. Über einen Computer zu Hause

Wenn sich Ihr iPhone über Proxy Workbench mit **Ohne App, über dieses WLAN** verbindet ([Anleitung](phone-iphone.de.md#2-ohne-apps-über-dieses-wlan)), öffnen Sie am Computer **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen → Alle außer**, tragen Sie die Domains ein und drücken Sie **Speichern**.

Auf Android und Desktop-Computern funktioniert das gezielte Ausschließen einer einzelnen App direkt ([Ein Programm durch das VPN](one-program.de.md)).

## Gut zu wissen

Jede Website oder App, die direkt läuft, sieht Ihre echte IP-Adresse, und Ihr Internetanbieter sieht, dass Sie sie öffnen. Für Onlinebanking, Passwörter und Zahlungen ist der direkte Weg meist sicherer als kostenlose Server von Fremden.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
