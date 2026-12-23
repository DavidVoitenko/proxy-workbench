---
layout: guide
lang: de
title: "Auf einen neuen Computer umziehen"
description: "Ihre Proxys, Server, Einstellungen und Ergebnisse liegen in einem Ordner. Kopieren Sie ihn, und die App macht dort weiter, wo sie aufgehört hat."
entrance: open
order: 12
---

# Auf einen neuen Computer umziehen

[English](new-computer.md)

Ihre Proxys, Server, Einstellungen und Ergebnisse liegen in einem Ordner. Kopieren Sie ihn, und die App macht dort weiter, wo sie aufgehört hat.

## Was Sie tun

1. Beenden Sie die App auf dem alten Computer: auf dem Mac über das Menü neben der Uhr, unter Windows mit **Quit Proxy Workbench** im Startmenü. Das Fenster zu schließen reicht nicht.
2. Öffnen Sie den Ordner aus der Tabelle unten und gehen Sie eine Ebene nach oben. Kopieren Sie den ganzen Ordner `proxy-workbench` auf einen USB-Stick.
3. [Laden Sie die App](https://davidvoitenko.github.io/proxy-workbench/download.de.html) auf den neuen Computer herunter und [machen Sie sie startklar](../program/download-warnings.md#if-your-system-warns-about-a-download). Starten Sie sie aber noch nicht.
4. Legen Sie den Ordner `proxy-workbench` an der Stelle aus der Tabelle ab.
5. Starten Sie die App. Ihre Proxys und Einstellungen sind da. Klicken Sie auf **Verbinden**.
6. Löschen Sie die Kopie auf dem USB-Stick.

| System | Speicherort des Ordners | So öffnen Sie ihn |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\proxy-workbench` | Fügen Sie die Zeile in die Adressleiste eines beliebigen Ordners ein und drücken Sie Enter. |
| Mac | `~/Library/Application Support/proxy-workbench` | Drücken Sie im Finder Cmd+Shift+G und fügen Sie die Zeile ein. |
| Linux | Neben der AppImage-Datei, mit demselben Namen und `.profile` am Ende | Kopieren Sie die Datei und diesen Ordner zusammen. |

**Gut zu wissen.** Der Ordner enthält Ihre Links und Passwörter. Verschicken Sie ihn nicht per E-Mail und lassen Sie den USB-Stick nicht herumliegen.

## Wenn es nicht geklappt hat

- **Der Ordner ist nicht da.** Nutzen Sie die portable Version für Windows? Ihre Daten liegen im Ordner `data` neben dem Programm. Kopieren Sie diesen Ordner. Oder haben Sie einmal einen anderen Speicherort gewählt? Die App zeigt ihn unter **Anleitung** an.
- **Die App ist auf dem neuen Computer leer.** Der Ordner liegt am falschen Ort oder in einem weiteren Ordner mit demselben Namen. Beenden Sie die App, gleichen Sie den Speicherort mit der Tabelle ab und versuchen Sie es noch einmal.
- **Die App fragt erneut nach einer Anmeldung.** Anmeldedaten, die das System selbst speichert, bleiben auf dem alten Computer. Geben Sie sie noch einmal ein.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
