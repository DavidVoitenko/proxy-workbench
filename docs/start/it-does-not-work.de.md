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

Wählen Sie links **Internet** aus und sehen Sie sich die große Zeile an. Dort steht, was los ist. Wird links kein **Internet** angezeigt? Laden Sie Version 4.0.0 oder neuer von der [Downloadseite](https://davidvoitenko.github.io/proxy-workbench/download.de.html) herunter.

**Die Taste, die Sie brauchen: Erneut versuchen**

## Was in der Zeile steht

| Sie sehen | Was Sie tun können |
| --- | --- |
| **Nicht verbunden** | Drücken Sie die große runde Taste. |
| **Server wird gesucht** seit mehr als drei Minuten | Drücken Sie die Taste zum Anhalten und dann noch einmal. |
| **Sie sind verbunden** oder **Eingeschaltet, ohne Server**, aber eine Webseite bleibt geschlossen | Laden Sie die Seite neu. Ist sie immer noch geschlossen? Drücken Sie **Alle Wege und Einstellungen** und dann **Herausfinden, warum sich eine Seite nicht öffnet**. [Geben Sie ihre Adresse ein](site-does-not-open.de.md). |
| **Schwache Verbindung** | Warten Sie eine Minute. Die App sucht einen anderen Server. |
| **Noch nicht geklappt** | Drücken Sie **Erneut versuchen** und probieren Sie dann ein anderes WLAN oder den Hotspot eines Handys. |
| **Kein Internet** | Prüfen Sie das WLAN oder das Kabel. Ohne Internet kann die App nicht helfen. |

## Ihr eigener Proxy antwortet nicht

1. Drücken Sie **Alle Wege und Einstellungen**, dann **Für Fortgeschrittene** und **Meine Server**.
2. Drücken Sie **Alle prüfen**. Bei einem funktionierenden Proxy oder Server wird eine Zahl angezeigt, zum Beispiel **84 ms**.
3. Steht bei allen **Funktioniert nicht**? Bitten Sie den Anbieter um einen anderen Proxy oder entfernen Sie die Einträge und drücken Sie **Verbinden**. Die App sucht dann nach kostenlosen Servern.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Geprüfte Serverliste mit Antwortzeiten und der Markierung Funktioniert nicht -->

## Das Internet ist ganz weg

Fotografieren Sie diesen Abschnitt jetzt. Ohne Internet können Sie ihn später nicht öffnen.

1. Starten Sie Proxy Workbench und wählen Sie **Internet**. Wird angezeigt, dass die Netzwerkeinstellungen des Computers noch nicht wiederhergestellt sind? Drücken Sie **Details** und dann **Einstellungen wiederherstellen**. Steht auf der großen Taste **Trennen**, drücken Sie darauf.
2. Die App startet nicht? Schalten Sie den Proxy manuell aus.
   - **Windows:** Öffnen Sie **Einstellungen → Netzwerk und Internet → Proxy**. Schalten Sie unter **Manuelle Proxyeinrichtung** die Option **Proxyserver verwenden** aus. Unter Windows 11 drücken Sie zuerst die Taste daneben und zum Schluss **Speichern**.
   - **Mac:** Öffnen Sie **Systemeinstellungen → Netzwerk**, wählen Sie Ihre Verbindung und dann **Details → Proxys**. Schalten Sie **Webproxy (HTTP)** und **Sicherer Webproxy (HTTPS)** aus und drücken Sie **OK**.

## Ist alles in Ordnung?

Öffnen Sie in der Android-App **Mehr**, dann **Hilfe**, und tippen Sie auf die erste Zeile **Ist alles in Ordnung?**. Dieselbe Zeile erscheint nach einem fehlgeschlagenen Verbindungsversuch auch unter **Weitere Wege**.

1. Tippen Sie auf **Prüfen**.
2. Die App prüft der Reihe nach das Internet, die Uhrzeit, die Art des Netzes, ein anderes VPN, die VPN-Berechtigung, Serverlisten, die Reserve, den Start des Verbindungsmoduls, die aktuelle Verbindung, Akku-Regeln, Benachrichtigungen, freien Speicher, eine neuere Version und den letzten Absturz.
3. Jede Zeile zeigt einen Status und, sofern die App helfen kann, eine Taste. Unten steht in einer kurzen Zeile, was zuerst zu tun ist.
4. Wenn Sie dem Projekt schreiben möchten, tippen Sie auf **Bericht kopieren**. Der Text enthält keine Adressen, Netzwerknamen, Webseiten oder App-Namen.

Wenn Sie Ihre Adresse verbergen oder doppelten Schutz verwenden, wird die direkte Netzwerkprüfung übersprungen, es sei denn, Sie stimmen ihr zu.

## Fragen Sie andere

1. Schalten Sie den **Für Fortgeschrittene** ein, öffnen Sie **So funktioniert es** und drücken Sie **Problem melden**.
2. Beschreiben Sie, was Sie getan haben, und drücken Sie **Meldung kopieren**.
3. Veröffentlichen Sie den Bericht in den [Projektdiskussionen](https://github.com/DavidVoitenko/proxy-workbench/discussions). Sie können in jeder Sprache schreiben. Dafür brauchen Sie ein kostenloses GitHub-Konto. Die Webseite ist auf Englisch.

Jeder kann den Bericht lesen. Veröffentlichen Sie daher niemals Ihre Links, Passwörter oder Serveradressen.

## Wenn es nicht funktioniert

- **Das System lässt Sie die App nicht öffnen.** Lesen Sie, [wie Sie sie sicher öffnen](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Es gibt zu wenige Proxys.** Siehe [Funktionierende kostenlose Proxys finden](find-free-proxies.de.md).
- **Die App auf dem Handy funktioniert nicht.** Siehe [Android](phone-android.de.md#wenn-es-nicht-funktioniert) oder [iPhone](phone-iphone.de.md#wenn-es-nicht-funktioniert).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
