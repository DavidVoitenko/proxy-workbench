---
layout: guide
lang: de
title: "Kostenloses VPN für Windows ohne Registrierung"
description: "Installieren Sie Proxy Workbench unter Windows 10 oder 11 ohne Konto und ohne Werbung, prüfen Sie die Datei und verbinden Sie sich mit einem Knopf."
entrance: open
order: 61
---

# Kostenloses VPN für Windows ohne Registrierung

[English](free-vpn-windows.md)

Proxy Workbench ist ein kostenloses Open-Source-VPN für Windows 10 und 11 (64-Bit), ohne Konto, ohne Werbung und ohne Dokumente. Drücken Sie auf **Verbinden**, und die App sucht einen funktionierenden Server oder Proxy, während sich Ihre Browsereinstellungen leicht wiederherstellen lassen.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.de.html">Proxy Workbench herunterladen</a></p>

## So verbinden Sie sich unter Windows

1. Laden Sie den Windows-Installer (oder das portable Archiv) von der [Download-Seite](https://proxyworkbench.com/download.de.html) herunter und vergleichen Sie vor dem Öffnen die SHA-256-Prüfsumme. Sie können auch PowerShell nutzen: `irm https://proxyworkbench.com/install.ps1 | iex` ([Einzeilen-Details](connect.de.md#one-command)).
2. Starten Sie die Datei. Wenn Windows „Der Computer wurde durch Windows geschützt“ zeigt, klicken Sie auf **Weitere Informationen** und auf **Trotzdem ausführen** ([warum es warnt](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Öffnen Sie Proxy Workbench, wählen Sie links **Internet** und drücken Sie auf **Verbinden**.
4. Lesen Sie den ersten Hinweis zu kostenlosen Servern: Fremde betreiben sie und sehen, welche Websites Sie öffnen. Drücken Sie auf **Verstanden, verbinden** oder auf **Nur ohne fremde Server**.
5. Warten Sie auf **Sie sind verbunden** oder **Eingeschaltet, ohne Server**. Für Programme außerhalb des Browsers schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein. Drücken Sie auf **Trennen**, wenn Sie fertig sind.

Kostenlose Server gehören Fremden: gut für öffentliche Seiten und Videos, nicht für Passwörter, Bankgeschäfte oder Arbeitsdokumente ([Wie sicher ist das?](is-it-safe.de.md)). Der Quellcode ist offen unter AGPL-3.0-only.

## Warum warnt Windows SmartScreen vor dem Installer?

Der Windows-Build hat noch keine bezahlte Herausgebersignatur, deshalb zeigt SmartScreen auch bei der echten Datei „Unbekannter Herausgeber“. Prüfen Sie zuerst die SHA-256-Prüfsumme auf der Download-Seite und schalten Sie Smart App Control oder Virenschutz-Warnungen niemals aus.

## Funktioniert es unter Windows 7 oder mit Smart App Control?

Proxy Workbench läuft nicht unter Windows 7; ein älterer PC kann stattdessen die Verbindung eines neueren Computers im selben Heimnetz mitnutzen ([Windows-7-Anleitung](windows-7.de.md)). Smart App Control blockiert unsignierte Apps: Lassen Sie es eingeschaltet und nutzen Sie einen anderen Computer oder ein [Android-Handy](phone-android.de.md).

## Kann ich nur ein einzelnes Windows-Programm über das VPN schicken?

Ja. Wählen Sie unter **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen → Programme** die Option **Nur diese Programme über das VPN**, fügen Sie das Programm hinzu und schalten Sie **Ganzer Computer, alle Programme (VPN)** ein ([Details](one-program.de.md)).

## Wenn es nicht geklappt hat

- **Das Antivirenprogramm löscht `mihomo-`.** Das ist der Open-Source-Netzwerkhelfer, der zur App gehört. Folgen Sie [genau diesen Schritten](../program/download-warnings.md#the-antivirus-removes-only-the-network-component), statt den Virenschutz auszuschalten.
- **Nur der Browser nutzt das VPN.** Schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein und bestätigen Sie das Windows-Berechtigungsfenster.
- **Kein Internet nach einem Absturz.** Öffnen Sie Proxy Workbench erneut, damit es Ihre Proxy-Einstellungen wiederherstellt, oder lesen Sie [Internet nach einem VPN reparieren](fix-internet.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
