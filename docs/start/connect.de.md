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

1. Öffnen Sie Proxy Workbench und wählen Sie links **Offenes Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download). Sie sehen eine große runde Taste.
2. Drücken Sie **Verbinden**. Beim ersten Mal fragt die App nach kostenlosen Servern.
3. Drücken Sie **Verstanden, verbinden**. Möchten Sie diese Server nicht nutzen? Drücken Sie **Nur ohne fremde Server**. Dann kann die App weniger Möglichkeiten ausprobieren.
4. Warten Sie kurz, meist weniger als eine Minute. Sie sehen **Suche nach einem Server** und die einzelnen Suchschritte. Beim ersten Mal lädt die App außerdem einen fehlenden eigenen Bestandteil herunter. Er ist etwa 20 MB groß.
5. Sobald **Verbunden** angezeigt wird, öffnen Sie die Webseite, die vorher nicht erreichbar war.
6. Fertig? Drücken Sie **Trennen**.

![Die App ist verbunden: große runde Taste, Land und Geschwindigkeit](../assets/screenshots/open/connected.webp)

**Gut zu wissen.** Kostenlose Server gehören anderen Menschen. Ihre Betreiber können sehen, welche Webseiten Sie öffnen. Für Webseiten und Videos sind sie in Ordnung. Passwörter und Bankgeschäfte sollten Sie darüber nicht aufrufen.

## Wenn es nicht funktioniert

- **„Noch nicht“.** Das Internet funktioniert, aber dieses Netzwerk blockiert alle Verbindungen, die die App gefunden hat. Drücken Sie **Erneut versuchen**.
- **Es hat nicht geholfen.** Verbinden Sie sich mit einem anderen WLAN oder mit dem Hotspot eines Handys. Drücken Sie dann **Verbinden**.
- **Nichts hilft.** Drücken Sie **Jemanden in der Nähe um Hilfe bitten**. Eine Person, bei der Webseiten erreichbar sind, kann [ihre Internetverbindung mit Ihnen teilen](help-relatives.de.md).
- **Der fehlende Bestandteil wird nicht geladen.** Drücken Sie die Taste noch einmal. Der Download wird an der Stelle fortgesetzt, an der er abgebrochen ist.
- **Eine Webseite lässt sich weiterhin nicht öffnen.** Drücken Sie **Webseite lässt sich nicht öffnen?** und [geben Sie die Adresse ein](site-does-not-open.de.md).
- **Ein Programm nutzt das VPN nicht.** Schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein.
- **Die Bank funktioniert nicht.** Drücken Sie währenddessen **Trennen** oder [lassen Sie die Bank am VPN vorbeigehen](whole-computer.de.md#nur-bestimmte-webseiten).
- **Nach einem Absturz ist das Internet weg.** Starten Sie die App neu. [Mehr dazu](it-does-not-work.de.md#das-internet-ist-ganz-weg)

## Was Sie noch tun können

- **Ein Land auswählen.** Drücken Sie **Land**. Anfangs ist **Der schnellste** ausgewählt.
- **Nichts tun, wenn ein Server ausfällt.** Die App wechselt selbst zum nächsten.
- **Das Fenster schließen.** Die Verbindung bleibt bestehen. Das Menü neben der Uhr zeigt sie an; dort können Sie sie auch trennen.
- **Den Computer neu starten.** Wenn Sie verbunden waren, verbindet sich die App beim Start wieder.
- **Webseiten angeben, die erreichbar sein müssen.** Drücken Sie **Alle Wege und Einstellungen** und dann **Festlegen, welche Webseiten erreichbar sein müssen**. Die App verbindet sich nur über einen Server, der alle angegebenen Webseiten öffnet, bis zu acht.
- **Ihre Adresse immer verbergen.** Manche Wege öffnen eine Webseite ohne Server. Dann sieht die Webseite Ihre eigene Adresse. Aktivieren Sie **Meine Adresse immer verbergen**, damit die App diese Wege überspringt.
- **Tor nutzen.** Installieren Sie den Tor Browser von [torproject.org](https://www.torproject.org/). Öffnen Sie unter **Alle Wege und Einstellungen** den Bereich **Tor** und drücken Sie **Einschalten**. Drücken Sie danach **Verbinden**. Tor ist langsam. Ihr Anbieter kann sehen, dass Sie Tor nutzen, aber nicht, welche Webseiten Sie öffnen.
- **Cloudflare WARP nutzen.** Sie finden es ebenfalls unter **Alle Wege und Einstellungen**. Es ist kostenlos; Sie müssen den Bedingungen von Cloudflare zustimmen.
