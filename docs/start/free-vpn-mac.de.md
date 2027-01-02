---
layout: guide
lang: de
title: "Kostenloses VPN für Mac ohne Registrierung"
description: "Nutzen Sie Proxy Workbench unter macOS (Apple Silicon und Intel) ohne Konto und ohne Werbung, mit Safari-Unterstützung und Modus für den ganzen Mac."
entrance: open
order: 62
---

# Kostenloses VPN für Mac ohne Registrierung

[English](free-vpn-mac.md)

Proxy Workbench ist ein kostenloses Open-Source-VPN für macOS (Apple Silicon und Intel), ohne Konto, ohne Werbung und ohne Registrierung. Standardmäßig setzt es den macOS-Systemproxy, sodass Safari und andere Browser sofort funktionieren, und stellt Ihre Einstellungen beim Trennen wieder her.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.de.html">Proxy Workbench herunterladen</a></p>

## So verbinden Sie sich auf einem Mac

1. Laden Sie die `.dmg`-Datei für Ihren Mac von der [Download-Seite](https://proxyworkbench.com/download.de.html) herunter (oder installieren Sie per Terminal: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) und prüfen Sie zuerst die SHA-256-Prüfsumme.
2. Öffnen Sie das Disk-Image und ziehen Sie Proxy Workbench in den Ordner **Programme**.
3. Starten Sie die App. Wenn macOS meldet, dass es die App nicht prüfen konnte, klicken Sie auf **Fertig**, öffnen Sie **Systemeinstellungen → Datenschutz & Sicherheit → Sicherheit** und klicken Sie auf **Trotzdem öffnen** ([Details](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Wählen Sie links **Internet** und drücken Sie auf **Verbinden**. Bestätigen Sie Ihr macOS-Administratorpasswort, falls das System fragt, ob es die Proxy-Einstellungen ändern darf.
5. Warten Sie auf **Sie sind verbunden** oder **Eingeschaltet, ohne Server**. Trennen Sie die Verbindung in der App oder über das Symbol in der Menüleiste neben der Uhr.

Kostenlose Server werden von Fremden betrieben: Öffnen Sie darüber kein Online-Banking, keine Passwörter und keine Arbeitsdokumente ([Wie sicher ist das?](is-it-safe.de.md)). Für Programme, die den Systemproxy ignorieren, schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein.

## Warum sagt macOS, es konnte die App nicht überprüfen?

Der Mac-Build hat noch keine bezahlte Apple-Developer-Signatur, daher warnt Gatekeeper auch bei echten Dateien. Diese Meldung bedeutet nicht, dass Schadsoftware gefunden wurde. Prüfen Sie die SHA-256-Prüfsumme auf der Download-Seite, bevor Sie auf **Trotzdem öffnen** klicken.

## Funktioniert es mit Safari?

Ja. Im Standardmodus **Browser und die meisten Programme** ändert Proxy Workbench die HTTP- und HTTPS-Proxy-Einstellungen von macOS, sodass Safari die Verbindung ohne Browser-Erweiterung nutzt ([Safari-auf-dem-Mac-Anleitung](safari-mac.de.md)).

## Kann ich auf einem Mac einzelne Apps für das VPN auswählen?

Nein. macOS meldet der App nicht zuverlässig, welches Programm eine Verbindung geöffnet hat, daher ist die App-Liste auf dem Mac ausgeblendet. Nutzen Sie stattdessen **Alle außer** oder **Nur Webseiten aus meiner Liste** unter **Wählen, welche Seiten über die Verbindung gehen** ([Details](whole-computer.de.md#nur-bestimmte-websites)).

## Wenn es nicht geklappt hat

- **Safari zeigt weiter Ihr altes Land.** Pausieren Sie iCloud Private Relay in den macOS-Einstellungen oder schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein ([Safari-Anleitung](safari-mac.de.md)).
- **Der Knopf Trotzdem öffnen fehlt.** Starten Sie die App zuerst einmal, damit macOS den Versuch vermerkt; der Knopf erscheint danach etwa eine Stunde lang.
- **Es gibt keinen Knopf Fertig.** Sie haben macOS 14 oder älter. Klicken Sie auf **Abbrechen**, dann bei gedrückter Ctrl-Taste auf die App im Ordner **Programme**, wählen Sie **Öffnen** und noch einmal **Öffnen**.
- **Ein anderes VPN ist aktiv.** Trennen Sie zuerst das andere VPN oder lesen Sie [Verbunden, aber nichts öffnet sich](connected-but-nothing-opens.de.md).
- **Kein Internet nach einem Absturz.** Öffnen Sie Proxy Workbench erneut, um die Proxy-Einstellungen wiederherzustellen, oder folgen Sie [Internet nach einem VPN reparieren](fix-internet.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
