---
layout: guide
lang: de
title: "Gesperrte Webseiten mit einer Taste öffnen"
description: "Drücken Sie auf Verbinden. Die App sucht kostenlos und ohne Konto selbst nach einer funktionierenden Verbindung."
entrance: open
order: 1
---

# Gesperrte Webseiten mit einer Taste öffnen

[English](connect.md)

Das ist ein kostenloses VPN für Ihren Computer. Sie drücken eine Taste, und die App sucht nach einer Verbindung, die funktioniert. Sie brauchen weder ein Konto noch Einstellungen.

**Die Taste, die Sie brauchen: Verbinden**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Sie sehen eine große runde Taste.
2. Drücken Sie **Verbinden**. Beim ersten Mal fragt die App nach kostenlosen Servern.
3. Drücken Sie **Verstanden, verbinden**. Möchten Sie diese Server nicht nutzen? Drücken Sie **Nur ohne fremde Server**. Dann kann die App weniger Möglichkeiten ausprobieren.
4. Warten Sie kurz, meist weniger als eine Minute. Sie sehen **Server wird gesucht** und die einzelnen Suchschritte. Beim ersten Mal lädt die App außerdem einen fehlenden eigenen Bestandteil herunter. Er ist etwa 20 MB groß.
5. Sobald **Sie sind verbunden** oder **Eingeschaltet, ohne Server** angezeigt wird, öffnen Sie die Webseite, die vorher nicht erreichbar war.
6. Fertig? Drücken Sie **Trennen**.

![Die App ist verbunden: große runde Taste, Land und Geschwindigkeit](../assets/screenshots/open/connected.webp)

**Gut zu wissen.** Kostenlose Server gehören anderen Menschen. Ihre Betreiber können sehen, welche Webseiten Sie öffnen. Für Webseiten und Videos sind sie in Ordnung. Passwörter und Bankgeschäfte sollten Sie darüber nicht aufrufen. Wenn die App einen kostenlosen Proxy oder einen Weg ohne Server nutzt, sieht Ihr Internetanbieter weiterhin, welche Webseiten Sie öffnen.

## Wenn es nicht funktioniert

- **„Noch nicht“.** Das Internet funktioniert, aber dieses Netzwerk blockiert alle Verbindungen, die die App gefunden hat. Drücken Sie **Erneut versuchen**.
- **Es hat nicht geholfen.** Verbinden Sie sich mit einem anderen WLAN oder mit dem Hotspot eines Handys. Drücken Sie dann **Erneut versuchen**.
- **„Dieses Netz verlangt zuerst eine Anmeldung oder Zahlung.“** Öffnen Sie eine beliebige Webseite im Browser und erledigen Sie das. Die Suche läuft von selbst weiter.
- **Nichts hilft.** Versuchen Sie es später oder in einem anderen Netz noch einmal: Kostenlose Server kommen und gehen. Haben Sie einen Proxy gekauft, [verbinden Sie sich darüber](own-proxy.de.md).
- **Der fehlende Bestandteil wird nicht geladen.** Drücken Sie die Taste noch einmal. Der Download wird an der Stelle fortgesetzt, an der er abgebrochen ist.
- **Eine Webseite lässt sich weiterhin nicht öffnen.** Drücken Sie **Eine Seite öffnet sich nicht?** und [geben Sie die Adresse ein](site-does-not-open.de.md).
- **Ein Programm nutzt das VPN nicht.** Schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein.
- **Die Bank funktioniert nicht.** Drücken Sie währenddessen **Trennen** oder [lassen Sie die Bank am VPN vorbeigehen](whole-computer.de.md#nur-bestimmte-webseiten).
- **Nach einem Absturz ist das Internet weg.** Starten Sie die App neu. [Mehr dazu](it-does-not-work.de.md#das-internet-ist-ganz-weg)

## Was Sie noch tun können

- **Ein Land auswählen.** Drücken Sie **Land**. Anfangs ist **Das schnellste** ausgewählt. Während Sie verbunden sind, drücken Sie auf die Karte mit dem Ländernamen.
- **Nichts tun, wenn ein Server ausfällt.** Die App wechselt selbst zum nächsten. Wenn Sie kostenlose Server erlaubt haben, kann sie auch dann einen fremden Server nehmen, wenn Sie mit Ihrem eigenen Proxy angefangen haben.
- **Das Fenster schließen.** Die Verbindung bleibt bestehen. Zum Trennen öffnen Sie Proxy Workbench erneut. Auf dem Mac geht das auch über das Menü neben der Uhr.
- **Den Computer neu starten.** Aktivieren Sie unter **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen** die Option **Beim Start des Computers verbinden**. Dann startet die App und verbindet sich erneut. Wenn **Ganzer Computer** eingeschaltet ist, drücken Sie selbst auf **Verbinden**: Das System fragt jedes Mal nach Ihrer Zustimmung.
- **Webseiten angeben, die erreichbar sein müssen.** Drücken Sie **Alle Wege und Einstellungen**, dann **Seiten festlegen, die sich öffnen müssen** und **Welche Webseiten müssen sich öffnen?** Geben Sie bis zu acht ein und drücken Sie **Speichern**. Die App verbindet sich nur über einen Weg, der alle diese Seiten öffnet.
- **Ihre Adresse immer verbergen.** Manche Wege öffnen eine Webseite ohne Server. Dann sieht die Webseite Ihre eigene Adresse. Drücken Sie **Alle Wege und Einstellungen**, dann **Wählen, welche Seiten über die Verbindung gehen**, aktivieren Sie **Meine Adresse immer verbergen** und drücken Sie **Speichern**. Die App überspringt diese Wege dann. Anrufe im Browser und manche Programme können trotzdem am VPN vorbeigehen. Schalten Sie zusätzlich [**Ganzer Computer**](whole-computer.de.md) ein.

## Für erfahrene Nutzer

- **Tor.** Installieren Sie den Tor Browser von [torproject.org](https://www.torproject.org/). Drücken Sie **Alle Wege und Einstellungen**, dann **Für Fortgeschrittene** und **Tor**. Drücken Sie **Einschalten**, gehen Sie zurück zur ersten Seite und drücken Sie **Verbinden**. Tor ist langsam. Ihr Anbieter kann sehen, dass Sie Tor nutzen, aber nicht, welche Webseiten Sie öffnen.
- **Cloudflare WARP.** Drücken Sie **Alle Wege und Einstellungen**, dann **Für Fortgeschrittene** und **Cloudflare WARP**. Aktivieren Sie **Ich akzeptiere die Bedingungen von Cloudflare** und drücken Sie **Schlüssel holen**.
- **Mehr.** [Eigenen Server verbinden](i-have-a-key.de.md) oder [Internetverbindung teilen](help-relatives.de.md).

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
