---
layout: guide
lang: de
title: "Telegram wieder nutzen"
description: "Schalten Sie Telegram-Nachrichten ein, ohne Server und Konto, solange die App läuft."
entrance: open
order: 6
---

# Telegram wieder nutzen

[English](telegram.md)

Am Computer brauchen Sie keinen Server. Die App leitet Telegram über die Adresse, die auch die Telegram-Website nutzt, ohne fremden Server. Ihr Internetanbieter kann diese Adresse sehen. Telegram verschlüsselt Ihre Nachrichten wie immer selbst. Diese Methode ist für Nachrichten gedacht. Für Anrufe [verbinden Sie sich mit einem Knopf](connect.de.md) und schalten [**Ganzer Computer**](whole-computer.de.md) ein.

**Diesen Knopf brauchen Sie: Für Telegram einschalten**

## Am Computer

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Alle Wege und Einstellungen**, dann auf **Kostenlose Wege: ohne Server, Telegram** und auf **Telegram**.
3. Klicken Sie auf **Für Telegram einschalten**. Der Knopf heißt danach **In Telegram öffnen**.
4. Klicken Sie auf **In Telegram öffnen**. Fragt der Browser, ob Telegram geöffnet werden soll, stimmen Sie zu.
5. Telegram zeigt ein kleines Fenster zu einem Proxyserver mit der Adresse `127.0.0.1`. Das ist Ihr eigener Computer. Klicken Sie auf **Proxy verbinden**.
6. Nach einigen Sekunden werden Ihre Chats aktualisiert.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram ist eingeschaltet und der Knopf In Telegram öffnen ist zu sehen" width="440">

**Gut zu wissen.** Proxy Workbench fragt Sie nie nach einem Code oder Passwort für Ihr Telegram-Konto.

Lassen Sie die App laufen, solange Sie Telegram nutzen. Die App-Seite im Browser können Sie schließen. Die Verbindung bleibt bestehen, bis Sie die App beenden (auf dem Mac im Menü neben der Uhr, unter Windows mit **Proxy Workbench beenden** im Startmenü). Schalten Sie Telegram nach jedem Start der App hier erneut ein. Das gilt nur für Telegram auf diesem Computer.

## Auf einem Android-Handy

1. Öffnen Sie [Workbench VPN](phone-android.de.md) und tippen Sie auf **Verbinden**.
2. Warten Sie, bis **Verbunden** angezeigt wird, und sehen Sie auf die Zeile darunter. Steht dort ein Land? Dann läuft Telegram über einen Server. Öffnen Sie Telegram.
3. Steht dort **Ohne Server**? Andere Webseiten öffnen sich vielleicht, Telegram aber möglicherweise nicht. Tippen Sie auf **Länder**, wählen Sie ein Land und verbinden Sie sich erneut. Jetzt nutzt die App nur Server.

Auf einem iPhone nutzen Sie eine dieser [drei Möglichkeiten](phone-iphone.de.md).

## Wenn Sie Telegram nicht mehr so nutzen möchten

Öffnen Sie in Telegram **Einstellungen → Erweitert → Verbindungstyp** und wählen Sie **Proxy deaktivieren**. Wenn Sie Proxy Workbench löschen und diesen Schritt vergessen, sucht Telegram weiter danach und verbindet sich nicht.

## Wenn es nicht geklappt hat

- **Telegram verbindet sich ständig.** Klicken Sie in der App auf **Ausschalten**, dann erneut auf **Für Telegram einschalten** und **In Telegram öffnen**.
- **Telegram ging nach dem Schließen der App oder einem Neustart des Computers nicht mehr.** Starten Sie die App, öffnen Sie dieselbe Stelle und klicken Sie erneut auf **Für Telegram einschalten**. Telegram verbindet sich von selbst. Oder schalten Sie den Proxy wie oben beschrieben aus.
- **Nichts hilft.** Vielleicht sperrt Ihr Netz auch die Telegram-Website. Dann [verbinden Sie sich mit einem Knopf](connect.de.md).

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
