---
layout: guide
lang: de
title: "Funktionierende kostenlose Proxys finden"
description: "Sammeln Sie kostenlose Proxys aus offenen Listen und behalten Sie nur die, die die gewünschte Website öffnen."
entrance: proxies
order: 20
---

# Funktionierende kostenlose Proxys finden

[English](find-free-proxies.md)

Ein Proxy ist der Computer einer anderen Person. Er leitet Ihre Anfragen weiter. Die Website sieht dann seine Adresse statt Ihrer. Offene Listen enthalten Tausende kostenlose Proxys, aber die meisten funktionieren nicht mehr. Die App prüft sie, bis genug funktionieren.

Zuerst liest die App eine Liste mit HTTP- und SOCKS5-Proxys, die alle drei Stunden auf GitHub geprüft wird. Fehlt sie, nutzt die App weitere offene Listen. Jeder Proxy wird weiterhin auf Ihrem Gerät geprüft, mit derselben Zustimmung und denselben Warnungen.

> **Sie möchten nur gesperrte Seiten öffnen?** Dann [klicken Sie auf einen Knopf](connect.de.md). Das geht einfacher und schneller.

**Diesen Knopf brauchen Sie: Suchen**

Das funktioniert am Computer und [auf einem Android-Handy](#auf-einem-android-handy).

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Prüfen**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Geben Sie die Website ein, die die Proxys öffnen sollen, oder lassen Sie das Feld leer. Prüfen Sie nur Websites, die Sie prüfen dürfen.
3. Klicken Sie auf **Suchen**. Die Zeile darunter zählt mit: **Gefunden 7 / 20**. Die Suche dauert bis zu drei Minuten.
4. Klicken Sie auf **Kopieren**. Die funktionierenden Adressen stehen jetzt einzeln in der Zwischenablage.
5. Fügen Sie eine Adresse in die Proxy-Einstellungen Ihres Programms ein. Oder lassen Sie die App zwischen ihnen wechseln: [Eine Adresse für mein Programm](one-address.de.md).

![Die App hat funktionierende Proxys gefunden](../assets/screenshots/open/quick-start-found.webp)

**Gut zu wissen.** Kostenlose Proxys werden von Fremden betrieben. Geben Sie darüber niemals Passwörter ein und öffnen Sie nicht Ihre Bank.

## Auf einem Android-Handy

1. Öffnen Sie [Workbench VPN](phone-android.de.md) und tippen Sie auf **Mehr**, dann auf **Kostenlose Proxys**.
2. Tippen Sie auf **Proxys suchen**. Die ersten kommen meist innerhalb von zehn Sekunden. Die Suche endet bei 30 Proxys, nach vier Minuten oder wenn Sie die Seite verlassen.
3. Brauchen Sie ein bestimmtes Land oder nur **HTTP** oder **SOCKS5**? Wählen Sie es oberhalb der Liste aus.
4. Tippen Sie auf einen Proxy, um seine Adresse zu kopieren oder sich damit zu verbinden. Mit **Alle kopieren** übernehmen Sie die ganze Liste.

## Wenn es nicht geklappt hat

- **Es wurden nur wenige oder gar keine gefunden.** Öffnen Sie **Weitere Einstellungen**, leeren Sie das Feld **Länder**, aktivieren Sie **Alle aktiven Quellen** und klicken Sie noch einmal auf **Suchen**.
- **„Dienst nicht verfügbar.“** Die Website antwortet nicht oder bittet Sie zu warten. Prüfen Sie die Adresse und versuchen Sie es später erneut.
- **Sie öffnen Telegram oder YouTube nicht.** Öffnen Sie **Weitere Einstellungen**, wählen Sie das unter **Wofür brauchen Sie den Proxy?** aus und suchen Sie erneut.
- **Sie sind langsam oder Websites halten Sie für einen Roboter.** Aktivieren Sie unter **Suchen** die Option **Nur schnelle** oder **Nur unauffällige** und suchen Sie erneut. Das dauert dann länger.
- **Vor einer Stunde gingen sie noch, jetzt nicht mehr.** Bei kostenlosen Proxys ist das normal. Prüfen Sie sie direkt, bevor Sie sie nutzen.
- **Sie möchten wissen, warum ein Proxy nicht funktioniert.** Wählen Sie links **Proxys**, öffnen Sie **Weitere Einstellungen** und wählen Sie **Fehlgeschlagen**.
- **Die Namen links sind anders.** Die Option **Erweiterter Modus** ist eingeschaltet. Klicken Sie oben darauf, um zur einfachen Ansicht zurückzukehren, die auf dieser Seite beschrieben wird.
- **Während der Suche ist Ihr Internet zu Hause langsam.** Viele gleichzeitige Verbindungen belasten einen kleinen Router. Wenn der Router sie ablehnt, wird die App langsamer. Warten Sie, bis die Suche beendet ist.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
