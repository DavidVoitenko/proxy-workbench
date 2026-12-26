---
layout: guide
lang: de
title: "Kostenloses VPN auf dem iPhone über Telegram Mini App"
description: "Wie unsere iPhone-Seite in Safari und in Telegram funktioniert, warum sich zuerst Safari öffnet und was bei gesperrtem Telegram zu tun ist."
entrance: open
order: 14.8
---

# Kostenloses VPN auf dem iPhone über Telegram Mini App

[English](iphone-telegram.md)

Telegram kann auf einem iPhone kein VPN von selbst einschalten: Apple erlaubt das nur installierten Apps. Eine Telegram Mini App kann nicht einmal direkt eine andere App starten, weil Telegram nur normale `http`- und `https`-Links zulässt.

Unsere [iPhone-VPN-Seite](https://proxyworkbench.com/iphone.de.html) funktioniert sowohl direkt in Safari als auch als Telegram Mini App ohne Server oder Bot-Backend.

## So verbinden Sie sich

1. Öffnen Sie die [iPhone-VPN-Seite](https://proxyworkbench.com/iphone.de.html) (oder öffnen Sie sie über den Projekt-Bot in Telegram, sobald er veröffentlicht ist).
2. Wählen Sie **Karing**, **Hiddify** oder **Happ** und installieren Sie die App aus dem App Store, falls Sie sie noch nicht haben.
3. Wählen Sie ein Land (vermeiden Sie Ihr eigenes Land) oder lassen Sie **Alle Länder** ausgewählt.
4. Tippen Sie auf **Zu Karing hinzufügen** (oder Ihre gewählte App).
   - In **Safari** fragt der Browser sofort, ob die App geöffnet werden soll.
   - In **Telegram** öffnet sich zuerst Safari mit einem Knopf. Tippen Sie dort auf **Öffnen** und bestätigen Sie dann in der Abfrage.
5. Bestätigen Sie das Hinzufügen des Abonnements in der App und drücken Sie auf Verbinden. Beim ersten Mal bittet das iPhone um Erlaubnis für die VPN-Konfiguration: Tippen Sie auf **Erlauben** und geben Sie Ihren Code ein.

Ausführliche Schritt-für-Schritt-Bilder und Hilfe bei Problemen zu jeder App finden Sie unter [Kostenloses VPN auf dem iPhone ohne Computer](iphone-without-computer.de.md), in der [Tabelle der fünf kostenlosen Apps](iphone-apps.de.md) und in der [Auswahl für das iPhone](iphone.de.md).

## Sicherheit und Datenschutz

- Fremde betreiben kostenlose Server und sehen, welche Seiten Sie öffnen. Geben Sie darüber keine Passwörter ein und öffnen Sie kein Online-Banking.
- **Die Apps stammen von anderen Entwicklern.** Prüfen Sie den Entwicklernamen im App Store (Supernova Nebula LLC für Karing, Holistic Resilience für Hiddify, Flyfrog LLC für Happ).
- **Aus Telegram wird nichts gelesen.** Unsere Seite lädt kein externes Skript von `telegram.org`. Beim Öffnen in Telegram entfernt sie die Startdaten von Telegram (Name, Konto-ID und Sprache) sofort aus der Seitenadresse, liest sie nie und sendet nichts an das Projekt. GitHub sieht beim Laden der Seite und der Serverliste Ihre IP-Adresse, wie jede andere Website auch.

## Telegram öffnet sich nicht?

Eine Mini App kann nicht laden, wenn Telegram selbst gesperrt ist. Öffnen Sie die [iPhone-VPN-Seite](https://proxyworkbench.com/iphone.de.html) direkt in Safari oder sehen Sie unter [Funktionierender kostenloser Proxy für Telegram](free-telegram-proxy.de.md) nach kostenlosen SOCKS5-Proxys und der lokalen Brücke am Computer.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
