---
layout: guide
lang: de
title: "Spotify über Proxy Workbench"
description: "Tragen Sie die lokale Proxy-Adresse in Spotify am Computer ein oder verbinden Sie Spotify unter Android."
entrance: open
order: 25
---

# Spotify über Proxy Workbench

[English](spotify.md)

Spotify öffnet sich in Ihrem Netz nicht oder nur die Spotify-App am Computer soll Proxy Workbench nutzen.

## Am Computer

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Alle Wege und Einstellungen** und dann auf **Wählen, welche Seiten über die Verbindung gehen**.
3. Wenn Sie damit einverstanden sind, dass andere Programme Ihre normale Verbindung nutzen und Ihre Adresse zeigen können, wählen Sie **Nur Programme, die ich selbst einstelle** und klicken Sie auf **Speichern**. Falls andere Apps das VPN ebenfalls brauchen, lassen Sie den normalen Modus eingeschaltet (siehe [Ein Programm über das VPN leiten](one-program.de.md)).
4. Wählen Sie bei Bedarf ein **Land**. Klicken Sie auf **Verbinden**.
5. Öffnen Sie **Details** und kopieren Sie die **Lokale Adresse** (`127.0.0.1` und die Portnummer).
6. Öffnen Sie in der Spotify-App am Computer Ihr Profilmenü → Einstellungen, scrollen Sie zu den Proxy-Einstellungen, wählen Sie HTTP oder SOCKS5, tragen Sie `127.0.0.1` und diesen Port ein und starten Sie Spotify neu.

## Auf einem Android-Handy

Spotify unter Android hat kein Proxy-Feld. Öffnen Sie [Workbench VPN](phone-android.de.md), wählen Sie unter **Länder** ein unterstütztes Land und tippen Sie auf **Verbinden**.

## Was die Spotify-Regeln sagen

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) weist darauf hin, dass VPNs oder Proxys einen Schutzfehler auslösen können, und bittet Nutzer, sie auszuschalten. Das Land Ihres Kontos ist an den Ort der Anmeldung und Ihre Zahlungsmethode gebunden ([Spotify-Einstellungen für Land oder Region](https://support.spotify.com/us/article/country-region-settings/)). Geben Sie Ihr Spotify-Passwort oder Ihre Kartendaten nicht über kostenlose öffentliche Server ein ([Wie sicher ist das?](is-it-safe.de.md)).

## Wenn es nicht geklappt hat

- Spotify meldet, dass die Anfrage nicht verarbeitet werden kann. Klicken Sie auf **Anderer Server** oder probieren Sie [Ihren eigenen Proxy](own-proxy.de.md), falls eine gemeinsam genutzte Adresse markiert wurde.
- Es gibt keinen Proxy-Bereich oder er funktioniert nicht. Stellen Sie den Spotify-Proxy zurück auf Kein Proxy oder Automatisch erkennen, wechseln Sie in Proxy Workbench zurück auf **Alle** und schalten Sie **Ganzer Computer** ein ([Festlegen, was durch das VPN läuft](whole-computer.de.md)).
- Spotify funktioniert nicht mehr, nachdem Sie Proxy Workbench geschlossen haben. Stellen Sie in Spotify die Proxy-Einstellungen wieder auf Automatisch erkennen oder Kein Proxy, wenn die App nicht läuft.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
