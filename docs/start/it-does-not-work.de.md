---
layout: guide
lang: de
title: "Es funktioniert nicht: Was nun?"
description: "Suchen Sie die Meldung, die Ihnen die App zeigt, und sehen Sie, worauf Sie klicken müssen."
entrance: both
order: 16
---

# Es funktioniert nicht: Was nun?

[English](it-does-not-work.md)

Schauen Sie zuerst auf die große Zeile oben unter **Offenes Internet**. Sie sagt, was gerade los ist. Links steht kein **Offenes Internet**? Diesen Bereich gibt es nur in Versionen, die neuer als 3.3.3 sind. Ihre Nummer steht ganz unten auf der Seite der App.

**Diesen Knopf brauchen Sie: Alle prüfen**

## Was die Zeile bedeutet

| Das sehen Sie | Das tun Sie |
| --- | --- |
| **Nicht verbunden** | Klicken Sie auf den großen grünen Knopf. |
| **Verbindung wird aufgebaut…** seit mehreren Minuten | Klicken Sie auf den großen Knopf, um abzubrechen. Gehen Sie dann zu den Schritten weiter unten. |
| **Verbunden. Webseiten lassen sich öffnen** | Laden Sie die Seite im Browser neu. Sie öffnet sich immer noch nicht? Gehen Sie zu Schritt 3. |
| **Verbindung unterbrochen. Neuer Versuch…** | Warten Sie eine Minute. Die App sucht gerade einen anderen Schlüssel aus. |
| **Internet ist angehalten** | Die Schlüssel antworten nicht, und das Häkchen bei **Offline bleiben, wenn die Verbindung abbricht** ist gesetzt. Klicken Sie auf **Trennen**, dann ist das Internet wieder da. Es läuft dann ohne Schlüssel: Ihr Internetanbieter sieht wieder, welche Webseiten Sie öffnen. |
| **Der Status ist nicht abrufbar** | Starten Sie die App neu: Suchen Sie ihr Symbol neben der Uhr (auf dem Mac oben am Bildschirm), wählen Sie **Beenden** (Quit) und öffnen Sie die App wieder. |

## Was Sie tun können

1. Klicken Sie auf **Schlüssel und Einstellungen**, dann auf **Meine Schlüssel** und **Alle prüfen**. Bei einem Schlüssel, der funktioniert, steht eine Zahl, zum Beispiel **84 ms**.
2. Bei allen steht **Funktioniert nicht**? Bitten Sie um einen neuen Schlüssel oder wählen Sie [einen Weg ohne Schlüssel](no-key.de.md).
3. Klicken Sie auf **Warum öffnet sich diese Website nicht?**, geben Sie die Adresse ein und klicken Sie auf **Herausfinden**. Sie sehen den Grund und einen Knopf, der helfen kann.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Die Liste der Schlüssel nach einer Prüfung, mit Antwortzeiten und dem Vermerk „Funktioniert nicht“ -->

## Das Internet ist ganz weg

Fotografieren Sie diesen Teil jetzt: Ohne Internet können Sie ihn nicht öffnen.

1. Starten Sie Proxy Workbench. Wenn Sie **Einstellungen wiederherstellen** sehen, klicken Sie darauf. Wenn nicht, klicken Sie auf **Trennen**.
2. Die App startet nicht? Schalten Sie den Proxy von Hand aus.
   - **Windows:** Öffnen Sie **Einstellungen → Netzwerk und Internet → Proxy**. Schalten Sie unter **Manuelle Proxyeinrichtung** die Option **Proxyserver verwenden** aus. Unter Windows 11 klicken Sie zuerst auf den Knopf daneben und am Ende auf **Speichern**.
   - **Mac:** Öffnen Sie **Systemeinstellungen → Netzwerk**, wählen Sie Ihre Verbindung und dann **Details → Proxies**. Schalten Sie **Web-Proxy (HTTP)** und **Sicherer Web-Proxy (HTTPS)** aus und klicken Sie auf **OK**.

## Wenn es nicht geklappt hat

- **Das System lässt Sie die App nicht öffnen.** Lesen Sie, [wie Sie sie sicher öffnen](../download-warnings.md#if-your-system-warns-about-a-download) (auf Englisch).
- **Es sind zu wenige Proxys.** Lesen Sie [Kostenlose Proxys finden, die funktionieren](find-free-proxies.de.md).
- **Sie möchten andere fragen.** Schalten Sie **Erweiterter Modus** ein, öffnen Sie **Anleitung** und klicken Sie auf **Problem melden**. Beschreiben Sie, was Sie getan haben, klicken Sie auf **Meldung kopieren** und stellen Sie die Meldung in die [Diskussionen des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions). Sie brauchen dafür ein kostenloses GitHub-Konto, und die Website dort ist auf Englisch. Schreiben können Sie auf Englisch oder Russisch. Alle können es lesen. Veröffentlichen Sie deshalb nie Ihre Schlüssel, Passwörter oder Serveradressen.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
