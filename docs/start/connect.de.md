---
layout: guide
lang: de
title: "Gesperrte Websites mit einer Taste öffnen"
description: "Klicken Sie auf Verbinden. Die App sucht kostenlos und ohne Konto nach einem Weg."
entrance: open
order: 1
---

# Gesperrte Websites mit einer Taste öffnen

[English](connect.md)

Das ist ein kostenloses VPN für Ihren Computer. Sie drücken einen Knopf, und die App sucht nach einer Verbindung, die funktioniert. Sie brauchen weder ein Konto noch Einstellungen.

**Der Knopf, den Sie brauchen: Verbinden**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). 
2. Klicken Sie auf **Verbinden**. Beim ersten Mal fragt die App nach kostenlosen Servern. Sie werden von Fremden betrieben, die sehen, welche Websites Sie öffnen: Für Websites und Videos ist das in Ordnung, für Passwörter und Bankgeschäfte nicht. Klicken Sie auf **Verstanden, verbinden** oder auf **Nur ohne fremde Server**, wenn Sie diese nicht nutzen möchten.
3. Warten Sie. Meist dauert es weniger als eine Minute.
4. Sobald **Sie sind verbunden** oder **Eingeschaltet, ohne Server** angezeigt wird, öffnen Sie die Website, die vorher nicht erreichbar war.
5. Wenn Sie fertig sind, klicken Sie auf **Trennen**.

![Die App ist verbunden: großer runder Knopf, Land und Geschwindigkeit](../assets/screenshots/open/connected.webp)

**Gut zu wissen.** Wenn die App über einen kostenlosen Proxy oder ohne Server verbindet, sieht Ihr Internetanbieter weiterhin, welche Websites Sie öffnen.

## Wenn es nicht funktioniert

- **„Noch nicht geklappt“.** Das Internet funktioniert, aber dieses Netzwerk blockiert alle Verbindungen, die die App gefunden hat. Drücken Sie **Erneut versuchen**.
- **Es hat nicht geholfen.** Lassen Sie die App geöffnet und wechseln Sie zu einem anderen WLAN oder zum Hotspot eines Handys. Eineinhalb Stunden lang erkennt die App ein neues Netzwerk und sucht automatisch erneut. Passiert nichts? Klicken Sie auf **Erneut versuchen**.
- **„Dieses Netzwerk verlangt zuerst eine Anmeldung oder Zahlung.“** Öffnen Sie eine beliebige Webseite im Browser und erledigen Sie das. Die Suche wird automatisch fortgesetzt.
- **Nichts hilft.** Versuchen Sie es später oder in einem anderen Netz noch einmal: Kostenlose Server kommen und gehen. Haben Sie einen Proxy gekauft, [verbinden Sie sich darüber](own-proxy.de.md).
- **Eine Website lässt sich weiterhin nicht öffnen.** Drücken Sie **Alle Wege und Einstellungen** und dann **Herausfinden, warum sich eine Seite nicht öffnet**. [Geben Sie die Adresse ein](site-does-not-open.de.md).
- **Ein Programm nutzt das VPN nicht.** Schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein.
- **Die Bank funktioniert nicht.** Drücken Sie währenddessen **Trennen** oder [lassen Sie die Bank am VPN vorbeigehen](whole-computer.de.md#nur-bestimmte-websites).
- **Nach einem Absturz ist das Internet weg.** Starten Sie die App neu. [Mehr dazu](it-does-not-work.de.md#das-internet-ist-ganz-weg)

## Was Sie noch tun können

- **Ein Land auswählen.** Drücken Sie **Land**. Anfangs ist **Das schnellste** ausgewählt. Während Sie verbunden sind, drücken Sie auf die Karte mit dem Ländernamen.
- **Nichts tun, wenn ein Server ausfällt.** Die App wechselt selbst zum nächsten. Wenn keiner Ihrer Server oder Proxys antwortet, fragt sie Sie, bevor sie einen Server von jemand Fremdem nimmt. Bis Sie antworten, öffnen sich keine Websites.
- **Das Fenster schließen.** Die Verbindung bleibt bestehen. Zum Trennen öffnen Sie Proxy Workbench erneut. Auf dem Mac geht das auch über das Menü neben der Uhr.
- **Den Computer neu starten.** Aktivieren Sie unter **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen** die Option **Beim Start des Computers verbinden**. Dann startet die App und verbindet sich erneut. Wenn **Ganzer Computer** eingeschaltet ist, drücken Sie selbst auf **Verbinden**: Das System fragt jedes Mal nach Ihrer Zustimmung.
- **Websites angeben, die erreichbar sein müssen.** Drücken Sie **Alle Wege und Einstellungen**, dann **Seiten festlegen, die sich öffnen müssen** und **Welche Webseiten müssen sich öffnen?** Geben Sie bis zu acht ein und drücken Sie **Speichern**. Die App verbindet sich nur über einen Weg, der alle diese Seiten öffnet.
- **Ihre Adresse immer verbergen.** Manche Wege öffnen eine Website ohne Server. Dann sieht die Website Ihre eigene Adresse. Drücken Sie **Alle Wege und Einstellungen**, dann **Wählen, welche Seiten über die Verbindung gehen**, aktivieren Sie **Meine Adresse immer verbergen** und drücken Sie **Speichern**. Die App überspringt diese Wege dann. Anrufe im Browser und manche Programme können trotzdem am VPN vorbeigehen. Schalten Sie zusätzlich [**Ganzer Computer**](whole-computer.de.md) ein.

## Für erfahrene Nutzer

- **Tor.** Drücken Sie **Alle Wege und Einstellungen**, dann **Für Fortgeschrittene** und **Tor**. Drücken Sie **Tor herunterladen**, falls die App diese Option anbietet, dann **Einschalten**, gehen Sie zurück zur ersten Seite und drücken Sie **Verbinden**. Tor ist langsam. Ihr Anbieter kann sehen, dass Sie Tor nutzen, aber nicht, welche Websites Sie öffnen.
- **Cloudflare WARP.** Ein weiterer kostenloser Weg über das Unternehmen Cloudflare. Drücken Sie **Alle Wege und Einstellungen**, dann **Für Fortgeschrittene** und **Cloudflare WARP**. Aktivieren Sie **Ich akzeptiere die Bedingungen von Cloudflare** und drücken Sie **Schlüssel holen**. Drücken Sie anschließend erneut **Verbinden**.
- **Mehr.** [Eigenen Server verbinden](i-have-a-key.de.md) oder [Internetverbindung teilen](help-relatives.de.md).

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
