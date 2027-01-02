---
layout: guide
lang: de
title: "Android-Hotspot teilt kein VPN"
description: "Warum ein normaler Android-Hotspot das VPN umgeht und wie Sie Workbench VPN mit einem Laptop, Tablet, Fernseher oder einer Konsole teilen."
entrance: open
order: 2.2
---

# Android-Hotspot teilt kein VPN

[English](android-hotspot-vpn.md)

Standard-Android sendet Hotspot-Datenverkehr direkt an Ihren Mobilfunkanbieter und umgeht jede VPN-App ([Android-Hotspot](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). Deshalb sehen Geräte in Ihrem Hotspot Ihre normale Adresse. Um sie über das VPN zu leiten, schalten Sie **VPN teilen** in **Workbench VPN** ein.

Wenn Ihr Hotspot eingeschaltet ist, zeigt **Workbench VPN** auf dem Startbildschirm diese Zeile: **„Sie teilen Ihre Internetverbindung. Diese Geräte gehen am VPN vorbei.“**

**Diesen Knopf brauchen Sie: VPN teilen** (auf Android)

## So teilen Sie das VPN auf Android

1. Verbinden Sie **Workbench VPN** über einen Server. Der Modus ohne Server kann nicht teilen.
2. Schalten Sie den Handy-Hotspot ein oder verbinden Sie beide Geräte mit demselben WLAN.
3. Tippen Sie auf der Hauptseite auf **VPN mit dem Fernseher teilen** (oder öffnen Sie **Mehr → VPN teilen**) und tippen Sie auf **Teilen einschalten**. Ein QR-Code, **Adresse** und **Port** erscheinen (meist Port `8899`).
4. Verbinden Sie das andere Gerät mit demselben Hotspot oder WLAN und richten Sie es ein:
   - **Handy oder Tablet:** Richten Sie die Kamera auf den QR-Code. Eine Einrichtungsseite mit Schritten und Kopierknöpfen öffnet sich. Stellen Sie auf iPhone und iPad unter **Einstellungen → WLAN → i → Proxy konfigurieren → Automatisch** die Adresse `/proxy.pac` von dieser Seite ein. Tippen Sie auf einem anderen Android-Handy mit **Workbench VPN** auf **Über dieses Handy verbinden**.
   - **Computer, Fernseher oder Konsole:** Öffnen Sie die Netzwerkeinstellungen, wählen Sie einen manuellen Proxy und geben Sie **Adresse** und **Port** vom Handy ein. Lassen Sie Benutzername und Passwort leer.
5. Wenn das andere Gerät tatsächlich eine Website über den Proxy öffnet, fragt das erste Handy, ob es Ihnen gehört. Tippen Sie auf **Ja, zulassen**.

Das Öffnen der Einrichtungsseite oder von `/proxy.pac` löst die Freigabefrage nicht aus. Jedes zugelassene Gerät bleibt nur für diese Sitzung freigegeben.

## Was über das VPN läuft

- Über eine Proxy-Einstellung (Computer, iPhone, iPad, Fernseher, Konsole): Browser, Videos und Downloads laufen über das Handy (nur TCP). Die meisten Online-Spiele über UDP und Apps, die Proxy-Einstellungen ignorieren, gehen daran vorbei.
- **Auf einem anderen Android-Handy mit Workbench VPN:** Alle Apps laufen über das erste Handy, einschließlich Anrufen und Spielen über UDP, wenn der aktive Server UDP unterstützt.
- **Android TV oder TV-Box:** Installieren Sie [Workbench VPN besser direkt auf dem Fernseher](android-tv.de.md).

Weitere Details und Fehlerbehebung: [Fernseher, Konsole oder Router: über ein Android-Handy](tv-console-router.de.md#über-ein-android-handy).

## Wenn Sie fertig sind

1. Tippen Sie neben einem einzelnen Gerät auf **Trennen** oder auf Android auf **Teilen ausschalten**, um das Teilen für alle Geräte zu beenden. Das Teilen stoppt auch automatisch, wenn das VPN oder WLAN abbricht.
2. Schalten Sie auf dem anderen Gerät den manuellen oder automatischen Proxy wieder auf **Aus**, sonst hat es kein Internet.

Öffnen Sie kein Online-Banking und geben Sie keine Passwörter über kostenlose Server von Fremden ein ([Wie sicher ist das?](is-it-safe.de.md)).

Für ein zweites Handy, einen Computer über ein USB-Kabel, die Nutzung des Handys als Proxy oder drei Wege mit einem iPhone siehe [Handy-VPN mit einem anderen Handy oder Computer teilen](share-from-phone.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
