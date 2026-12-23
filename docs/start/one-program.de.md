---
layout: guide
lang: de
title: "Ein Programm über das VPN leiten"
description: "Leiten Sie ein Programm am VPN vorbei oder nur ein einzelnes Programm durch das VPN."
entrance: open
order: 17
---

# Ein Programm über das VPN leiten

[English](one-program.md)

Ein Spiel oder ein Banking-Programm funktioniert mit dem VPN nicht? Lassen Sie es direkt ins Internet. Oder umgekehrt: Nur ein bestimmtes Programm soll das VPN nutzen.

## Ein Programm am VPN vorbei leiten, am Computer

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Alle Wege und Einstellungen** und dann auf **Wählen, welche Seiten über die Verbindung gehen**.
3. Klicken Sie unter **Programme ohne VPN** auf **Programm auswählen** und wählen Sie die Programmdatei aus. Die Auswahl wird sofort gespeichert.
4. Startet das Programm noch ein anderes, zum Beispiel ein Spiel über einen Launcher? Fügen Sie auch dieses hinzu.

Websites sehen bei diesen Programmen Ihre eigene Adresse. Die Liste wird ignoriert, solange **Meine Adresse immer verbergen** eingeschaltet ist. Auf einem Mac mit macOS 27 gibt es diesen Knopf nicht: Dieser Mac kann Programme nicht voneinander unterscheiden. Wählen Sie stattdessen **Alle außer** und tragen Sie dort die Websites ein.

## Nur ein Programm durch das VPN leiten, am Computer

1. Wählen Sie am selben Ort **Nur Programme, die ich selbst einstelle** und klicken Sie auf **Speichern**.
2. Klicken Sie auf **Verbinden** und öffnen Sie **Details**. Kopieren Sie die **Lokale Adresse**.
3. Suchen Sie in den Einstellungen des Programms nach dem Proxy und tragen Sie diese Adresse ein.

Der Browser und alle anderen Programme gehen danach wie gewohnt ins Internet.

## Auf einem Android-Handy

1. Tippen Sie in [Workbench VPN](phone-android.de.md) auf **Mehr** und dann auf **Apps über VPN**.
2. Schalten Sie die Apps aus, die das VPN nicht nutzen sollen. Es ist Platz für 50 Apps.

## Wenn es nicht geklappt hat

- **Das Programm nutzt weiterhin das VPN.** Schließen Sie es und starten Sie es neu. Wählen Sie unter Linux das Programm selbst aus, meist unter `/usr/lib` oder `/opt`. Mit Snap, Flatpak und AppImage funktioniert das nicht.
- **In der Zeile steht „Anbieter in diesem Speicher nicht gefunden. Aktualisieren Sie die Liste“.** Ein Update hat das Programm verschoben. Entfernen Sie den Eintrag und wählen Sie es erneut aus.
- **Das Programm hat kein Proxy-Feld.** Dann ist [**Ganzer Computer**](whole-computer.de.md) mit einer Liste von Programmen ohne VPN einfacher.

Funktioniert etwas nicht? Fragen Sie eine KI oder [schreiben Sie an das Projekt](https://github.com/DavidVoitenko/proxy-workbench/discussions).
