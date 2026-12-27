---
layout: guide
lang: de
title: "Einen eigenen Server einrichten"
description: "Mieten Sie einen kleinen Server. Die App richtet darauf ein VPN ein, das nur Sie nutzen."
entrance: expert
order: 31
---

# Einen eigenen Server einrichten

[English](own-server.md)

Für Fortgeschrittene. Sie mieten einen kleinen Server in einem anderen Land. Die App richtet ihn ein. Niemand sonst nutzt ihn, und die ganze Geschwindigkeit steht Ihnen zur Verfügung.

> **Das ist schwieriger als die anderen Anleitungen.** Sie geben zwei Befehle ein und bezahlen einen Hosting-Anbieter, also eine Firma, die Server vermietet. Haben Sie noch nie ein Terminal geöffnet? Bitten Sie jemanden, der sich damit auskennt, sich neben Sie zu setzen.

**Diesen Knopf brauchen Sie: Server einrichten**

## Mieten Sie zuerst den Server

1. Öffnen Sie auf dem Mac das Terminal, unter Windows PowerShell. Geben Sie `ssh-keygen -t ed25519` ein und drücken Sie Enter, bis keine Fragen mehr kommen. So erstellen Sie eine Datei, mit der Sie den Server statt mit einem Passwort öffnen. Werden Sie gefragt, ob eine Datei überschrieben werden soll, geben Sie `n` ein: Sie haben bereits eine.
2. Geben Sie `cat ~/.ssh/id_ed25519.pub` ein. Es erscheint eine Zeile, die mit `ssh-ed25519` beginnt. Kopieren Sie sie.
3. Bestellen Sie einen möglichst kleinen Server im Ausland mit **Debian** oder **Ubuntu**. Prüfen Sie zuerst den Monatspreis und zahlen Sie monatlich, nicht jährlich. Fügen Sie die Zeile dort ein, wo bei der Bestellung nach einem SSH-Schlüssel gefragt wird.

## Lassen Sie dann die App den Server einrichten

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Alle Wege und Einstellungen**, dann auf **Für Fortgeschrittene** und **Eigenen Server einrichten**.
3. Fügen Sie die Adresse des neuen Servers bei **Serveradresse** ein. Geben Sie bei **SSH-Schlüsseldatei auf diesem Computer** `~/.ssh/id_ed25519` ein.
4. Geben Sie bei **Website zur Tarnung** die Adresse einer großen ausländischen Website ein, die bei Ihnen erreichbar ist. Außenstehende sehen dann diese Seite statt Ihres Servers.
5. Klicken Sie auf **Anzeigen, was sich ändert**. Vergleichen Sie den Fingerabdruck mit dem auf der Hosting-Seite. Sind sie unterschiedlich? Brechen Sie hier ab.
6. Klicken Sie auf **Server einrichten** und warten Sie, bis **Fertig** erscheint.
7. Klicken Sie auf **Verbinden**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Die Liste der Serveränderungen mit dem Fingerabdruck -->

**Gut zu wissen.** Der Hosting-Anbieter weiß, wer bezahlt. Eine Adresse kann später gesperrt werden. Mit der Datei `id_ed25519` öffnen Sie Ihren Server. Schicken Sie sie niemals jemandem.

## Wenn es nicht geklappt hat

- **„Server konnte nicht verwendet werden.“** Prüfen Sie die Adresse. Manche Anbieter verwenden statt `root` einen anderen Namen, zum Beispiel `ubuntu`. Tragen Sie ihn bei **Benutzer** ein.
- **Sie haben nur ein Passwort bekommen.** Öffnen Sie auf der Hosting-Seite die Serverkonsole und melden Sie sich an. Führen Sie diesen Befehl aus und ersetzen Sie `LINE` durch Ihre Zeile: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Die Hosting-Seite zeigt keinen Fingerabdruck.** Führen Sie in derselben Konsole `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` aus.
- **„Diese Website eignet sich nicht zur Tarnung.“** Geben Sie eine andere große Website ein.
- **Es ging erst und dann nicht mehr.** Klicken Sie auf **Server prüfen**. Wenn er funktioniert, ist vielleicht seine Adresse gesperrt. Fragen Sie den Hosting-Anbieter nach einer anderen.
- **Sie brauchen den Server nicht mehr.** Klicken Sie auf **Vom Server entfernen**. Löschen Sie danach den Server auf der Hosting-Seite, sonst bezahlen Sie weiter.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
