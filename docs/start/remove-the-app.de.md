---
layout: guide
lang: de
title: "Die App entfernen"
description: "Ein Knopf stellt die ursprünglichen Einstellungen des Computers wieder her. Danach löschen Sie das Programm."
entrance: both
order: 5
---

# Die App entfernen

[English](remove-the-app.md)

Sie brauchen Proxy Workbench nicht mehr? Lassen Sie die App zuerst die ursprünglichen Einstellungen des Computers wiederherstellen und löschen Sie sie dann.

**Der Knopf, den Sie brauchen: Alles von diesem Computer entfernen**

## Am Computer

1. Öffnen Sie die App und wählen Sie links **Internet**. Klicken Sie auf **Alle Wege und Einstellungen**, dann auf **Alles von diesem Computer entfernen**.
2. Klicken Sie auf **Alles wiederherstellen**. Die App trennt die Verbindung, stellt die Interneteinstellungen wieder her, schließt den Zugang für andere und startet nicht mehr mit dem Computer. Sie prüft jeden dieser Punkte.
3. Warten Sie auf **Der Computer ist wieder wie zuvor eingerichtet.** Eine Zeile ohne Häkchen zeigt, was noch zu tun ist.
4. Sie möchten auch Ihre Server, Passwörter und Ergebnisse löschen? Setzen Sie ein Häkchen bei **Ich weiß, dass nichts wiederhergestellt werden kann** und klicken Sie auf **Alles löschen und App schließen**. Diese Daten lassen sich nicht wiederherstellen.
5. Haben Sie Telegram hier eingeschaltet? Wählen Sie in Telegram **Einstellungen** → **Erweitert** → **Verbindungstyp** und **Proxy deaktivieren**.
6. Beenden Sie die App und löschen Sie das Programm.
   - **Windows:** Öffnen Sie **Einstellungen → Apps → Installierte Apps**, suchen Sie **Proxy Workbench** und klicken Sie auf **Deinstallieren**. Bei der portablen Version löschen Sie den Ordner.
   - **Mac:** Ziehen Sie **Proxy Workbench** unter **Programme** in den Papierkorb. Ist die App dort nicht zu finden? Dann haben Sie sie per Befehl installiert: Drücken Sie im Finder `Shift + Command + G` und geben Sie `~/Applications` ein.
   - **Linux:** Löschen Sie die AppImage-Datei.

Hat die App einen Server für Sie eingerichtet? Klicken Sie vor Schritt 1 wie [hier beschrieben](own-server.de.md#wenn-es-nicht-geklappt-hat) auf **Vom Server entfernen**. Kündigen Sie danach den gemieteten Server beim Hosting-Anbieter, sonst zahlen Sie weiter.

## Auf einem Handy

- **Android:** Öffnen Sie Workbench VPN und tippen Sie auf **Trennen**. Löschen Sie die App anschließend wie jede andere App.
- **iPhone:** Löschen Sie die aus dem App Store installierte App. Haben Sie die Variante ohne App genutzt? Öffnen Sie **Einstellungen → WLAN**, tippen Sie neben Ihrem Netzwerk auf „i“ und dann auf **Proxy konfigurieren** und **Aus**.

## Wenn es nicht geklappt hat

- **Das Internet ist weg.** Installieren Sie die App erneut, starten Sie sie und lassen Sie sie [die Einstellungen wiederherstellen](it-does-not-work.de.md#das-internet-ist-ganz-weg). Löschen Sie sie danach noch einmal.
- **Sie haben das Programm schon gelöscht.** Installieren Sie es erneut, führen Sie die Schritte 1 bis 3 aus und löschen Sie es noch einmal.
- **Telegram verbindet sich nicht.** Der Proxy ist noch eingeschaltet. Wiederholen Sie Schritt 5.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
