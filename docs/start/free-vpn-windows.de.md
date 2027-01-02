---
layout: guide
lang: de
title: "Kostenloses VPN für Windows ohne Registrierung"
description: "Installieren Sie Proxy Workbench unter Windows 10 oder 11 ohne Konto und ohne Werbung, prüfen Sie die Datei und verbinden Sie sich per Knopfdruck."
entrance: open
order: 61
---

# Kostenloses VPN für Windows ohne Registrierung

[English](free-vpn-windows.md)

Proxy Workbench ist ein kostenloses Open-Source-VPN für Windows 10 und 11 (64-Bit), ohne Konto, ohne Werbung und ohne Ausweisdokumente. Klicken Sie auf **Verbinden**, und die App sucht einen funktionierenden Server oder Proxy, während sich Ihre Browsereinstellungen leicht wiederherstellen lassen.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.de.html">Proxy Workbench herunterladen</a></p>

## So verbinden Sie sich unter Windows

1. Öffnen Sie **Einstellungen → System → Info → Systemtyp**. Wählen Sie auf der [Download-Seite](https://proxyworkbench.com/download.de.html) für einen x64-Prozessor eine Datei mit `windows-x64`. Für ARM wählen Sie `windows-arm64`, falls diese Version im Release enthalten ist. Windows 11 auf ARM kann auch die x64-Version über Emulation ausführen. Windows 10 auf ARM kann das nicht.
2. [Prüfen Sie die SHA-256-Prüfsumme](../program/download-warnings.md) genau dieser Datei. Starten Sie das Installationsprogramm mit der Endung `setup.exe` unter Ihrem eigenen Benutzerkonto. Behalten Sie den vorgeschlagenen Ordner bei. Für die Installation sind keine Administratorrechte nötig. Sie können das Programm auch [mit einem Befehl installieren](connect.de.md#one-command).
3. Öffnen Sie Proxy Workbench, wählen Sie links **Internet** und klicken Sie auf **Verbinden**.
4. Lesen Sie den ersten Hinweis zu kostenlosen Servern: Fremde betreiben sie und sehen, welche Websites Sie öffnen. Klicken Sie auf **Verstanden, verbinden** oder auf **Nur ohne fremde Server**, um sie zu überspringen.
5. Warten Sie auf **Sie sind verbunden** oder **Eingeschaltet, ohne Server**. Für Programme außerhalb des Browsers schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein. Klicken Sie auf **Trennen**, wenn Sie fertig sind.

Kostenlose Server gehören Fremden: gut für öffentliche Seiten und Videos, nicht für Passwörter, Online-Banking oder Arbeitsdokumente ([Wie sicher ist das?](is-it-safe.de.md)). Der Quellcode ist offen unter AGPL-3.0-only.

## Warum warnt Windows SmartScreen vor dem Installer?

SmartScreen zeigt bei einem unsignierten Programm möglicherweise „Unbekannter Herausgeber“ an. Wenn die Prüfsumme stimmt, Sie der Quelle vertrauen und die einzige Warnung den unbekannten Herausgeber betrifft, wählen Sie **Weitere Informationen → Trotzdem ausführen**. Nennt Ihr Antivirenprogramm eine Bedrohung, brechen Sie ab und [prüfen Sie die Warnung](../program/download-warnings.md). Lassen Sie Ihren Schutz eingeschaltet.

## ZIP ohne Installation starten

Wählen Sie **Alle extrahieren** und öffnen Sie `proxy-workbench-gui.exe` im entpackten Ordner. Lassen Sie alle Dateien zusammen, einschließlich des Mihomo-Archivs. Wenn Sie das Programm direkt im ZIP öffnen, bittet es Sie zuerst, die Dateien zu entpacken. Standardmäßig teilen sich die ZIP-Version und die installierte App die Daten des aktuellen Windows-Benutzers unter `%LOCALAPPDATA%\proxy-workbench`. Eine andere Person kann sich mit ihrem eigenen Windows-Konto anmelden und erhält ein eigenes Profil.

Möchten Sie die Daten direkt neben dem Programm speichern? Entpacken Sie das ZIP vor dem ersten Start in einen privaten lokalen Ordner außerhalb von OneDrive. Öffnen Sie in diesem Ordner PowerShell und führen Sie `.\proxy-workbench-cli.exe --portable` aus. Der Ordner enthält nun auch Ihre Einstellungen. Geben Sie ihn nicht weiter. Wenn OneDrive Dateien nur online speichert, laden Sie das gesamte ZIP herunter und entpacken Sie es erneut in einen leeren lokalen Ordner.

## Aktualisieren oder deinstallieren

Wenn Sie nur den Browser-Tab schließen, läuft die App weiter. Speichern Sie Ihre Arbeit und klicken Sie vor einem Update auf **Trennen**. Fragt das Installationsprogramm, ob die App geschlossen werden soll, setzt **Yes** das Update fort und **No** lässt die App weiterlaufen. Sie können die App auch über **Start → Quit Proxy Workbench** beenden. Warten Sie, bis alle Befehle in offenen Terminals beendet sind.

Wählen Sie beim Deinstallieren über **Einstellungen → Apps** bei der Frage nach dem Löschen der Daten **No**, wenn Sie Ihre Server und Einstellungen behalten möchten. Um auch diese zu entfernen, [stellen Sie zuerst die Computereinstellungen wieder her und löschen Ihre Daten](remove-the-app.de.md). Bei einer ZIP-Version können Sie danach den entpackten Ordner löschen.

## Funktioniert es unter Windows 7 oder mit Smart App Control?

Proxy Workbench läuft nicht unter Windows 7; ein älterer PC kann stattdessen die Verbindung eines neueren Computers im selben Heimnetz mitnutzen ([Windows-7-Anleitung](windows-7.de.md)). Smart App Control blockiert unsignierte Apps: Lassen Sie es eingeschaltet und nutzen Sie einen anderen Computer oder ein [Android-Handy](phone-android.de.md).

## Kann ich nur ein einzelnes Windows-Programm über das VPN leiten?

Ja. Wählen Sie unter **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen → Programme** die Option **Nur diese Programme über das VPN**, fügen Sie das Programm hinzu und schalten Sie **Ganzer Computer, alle Programme (VPN)** ein ([Details](one-program.de.md)).

## Wenn es nicht geklappt hat

- **Das Antivirenprogramm entfernt eine Datei, deren Name mit `mihomo-` beginnt.** Prüfen Sie [den Dateinamen und die Warnung](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Lassen Sie den Virenschutz eingeschaltet.
- **Nur der Browser nutzt das VPN.** Schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein und bestätigen Sie das Windows-Berechtigungsfenster.
- **Nach dem Ruhezustand oder einem WLAN-Wechsel.** Warten Sie, bis sich das Netz wieder verbindet, und prüfen Sie den Status unter **Internet**. Wenn das Netz eine Anmeldung verlangt, folgen Sie den Hinweisen der App. Lassen Sie den Notausschalter bei der Fehlersuche eingeschaltet.
- **Kein Internet nach einem Absturz oder Stromausfall.** Wenn Sie sich abmelden, neu starten oder den Computer ausschalten, stellt die App den vorherigen Proxy von selbst wieder her. Nach einem Absturz oder Stromausfall öffnen Sie dieselbe Kopie der App unter demselben Windows-Konto erneut. Die App versucht dann, den vorherigen Proxy für Ihre Verbindung wiederherzustellen. Erscheint ein Wiederherstellungshinweis, wählen Sie **Wiederherstellung prüfen** und prüfen Sie die Einstellungen, bevor Sie auf **Vorherige Einstellungen wiederherstellen** klicken. Hat ein anderes Programm den Proxy geändert, öffnen Sie [Internet nach einem VPN reparieren](fix-internet.de.md) und klicken Sie auf **Untersuchen**. Dabei wird nichts geändert. Haben Sie die App nicht mehr? Öffnen Sie unter Windows **Einstellungen → Netzwerk und Internet → Proxy → Proxyserver verwenden**. Steht dort die Adresse `127.0.0.1`, schalten Sie den Proxy aus.
- **Die App startet nicht zusammen mit Windows.** Schalten Sie den [Start bei der Anmeldung](../program/windows-login.md) in der App erneut ein, auch wenn Sie ihn zuvor im Task-Manager deaktiviert haben.
- **Firmen-Proxy und IPv6.** Lassen Sie Firmeneinstellungen und IPv6 unverändert. Wenn eine Richtlinie oder ein Konfigurationsskript den Proxy steuert, fragen Sie Ihren Administrator, wie Sie ein VPN in diesem Netz nutzen können.
- **Websites öffnen sich unter Windows, aber nicht in WSL 2.** Ab Windows 11 Build 22621 können Sie die [WSL-2-Einstellungen](fix-internet.de.md#4-wsl-2-und-docker) getrennt anwenden und mit **Rückgängig** wieder zurücknehmen. Speichern Sie Ihre Arbeit und starten Sie WSL nach jeder Änderung neu.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
