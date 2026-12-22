---
layout: guide
lang: de
title: "Es funktioniert nicht: Was nun?"
description: "Finden Sie die angezeigte Meldung und erfahren Sie, was Sie drücken müssen."
entrance: both
order: 30
---

# Es funktioniert nicht: Was nun?

[English](it-does-not-work.md)

Sehen Sie sich die große Zeile oben unter **Offenes Internet** an. Dort steht, was los ist. **Offenes Internet** wird links nicht angezeigt? Laden Sie Version 4.0.0 oder neuer von der [Downloadseite](https://davidvoitenko.github.io/proxy-workbench/download.de.html) herunter.

**Die Taste, die Sie brauchen: Erneut versuchen**

## Was in der Zeile steht

| Sie sehen | Was Sie tun können |
| --- | --- |
| **Nicht verbunden** | Drücken Sie die große runde Taste. |
| **Suche nach einem Server** seit mehr als drei Minuten | Drücken Sie die Taste zum Anhalten und dann noch einmal. |
| **Verbunden**, aber eine Webseite bleibt geschlossen | Laden Sie die Seite neu. Ist sie immer noch geschlossen? Drücken Sie **Webseite lässt sich nicht öffnen?** und [geben Sie die Adresse ein](site-does-not-open.de.md). |
| **Schwache Verbindung** | Warten Sie eine Minute. Die App sucht einen anderen Server. |
| **Noch nicht** | Drücken Sie **Erneut versuchen** und probieren Sie dann ein anderes WLAN oder den Hotspot eines Handys. |
| **Kein Internet** | Prüfen Sie das WLAN oder das Kabel. Ohne Internet kann die App nicht helfen. |

## Ihr eigener Server antwortet nicht

1. Drücken Sie **Alle Wege und Einstellungen** und dann **Meine Schlüssel auswählen oder prüfen**.
2. Drücken Sie **Alle prüfen**. Bei einem funktionierenden Server wird eine Zahl angezeigt, zum Beispiel **84 ms**.
3. Bei allen steht **Funktioniert nicht**? Bitten Sie um einen neuen Link oder entfernen Sie die Server und drücken Sie **Verbinden**. Die App sucht dann nach kostenlosen Servern.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Geprüfte Serverliste mit Antwortzeiten und der Markierung Funktioniert nicht -->

## Das Internet ist ganz weg

Fotografieren Sie diesen Abschnitt jetzt. Ohne Internet können Sie ihn später nicht öffnen.

1. Starten Sie Proxy Workbench. Sehen Sie **Einstellungen wiederherstellen**, drücken Sie darauf. Andernfalls drücken Sie **Trennen**.
2. Die App startet nicht? Schalten Sie den Proxy manuell aus.
   - **Windows:** Öffnen Sie **Einstellungen → Netzwerk und Internet → Proxy**. Schalten Sie unter **Manuelle Proxyeinrichtung** die Option **Proxyserver verwenden** aus. Unter Windows 11 drücken Sie zuerst die Taste daneben und zum Schluss **Speichern**.
   - **Mac:** Öffnen Sie **Systemeinstellungen → Netzwerk**, wählen Sie Ihre Verbindung und dann **Details → Proxys**. Schalten Sie **Webproxy (HTTP)** und **Sicherer Webproxy (HTTPS)** aus und drücken Sie **OK**.

## Fragen Sie andere

1. Schalten Sie den **Erweiterten Modus** ein, öffnen Sie **Anleitung** und drücken Sie **Problem melden**.
2. Beschreiben Sie, was Sie getan haben, und drücken Sie **Meldung kopieren**.
3. Veröffentlichen Sie den Bericht in den [Projektdiskussionen](https://github.com/DavidVoitenko/proxy-workbench/discussions). Sie können in jeder Sprache schreiben. Dafür brauchen Sie ein kostenloses GitHub-Konto. Die Webseite ist auf Englisch.

Jeder kann den Bericht lesen. Veröffentlichen Sie daher niemals Ihre Links, Passwörter oder Serveradressen.

## Wenn es nicht funktioniert

- **Das System lässt Sie die App nicht öffnen.** Lesen Sie, [wie Sie sie sicher öffnen](../download-warnings.md#if-your-system-warns-about-a-download).
- **Es gibt zu wenige Proxys.** Siehe [Funktionierende kostenlose Proxys finden](find-free-proxies.de.md).
- **Die App auf dem Handy funktioniert nicht.** Siehe [Android](phone-android.de.md#wenn-es-nicht-funktioniert) oder [iPhone](phone-iphone.de.md#wenn-es-nicht-funktioniert).
