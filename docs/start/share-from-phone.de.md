---
layout: guide
lang: de
title: "Handy-VPN mit einem anderen Handy oder Computer teilen"
description: "Geben Sie ein Android-VPN an ein zweites Handy, per USB-Kabel oder als Proxy weiter, plus drei Wege, die mit einem iPhone klappen."
entrance: open
order: 2.25
---

# Handy-VPN mit einem anderen Handy oder Computer teilen

[English](share-from-phone.md)

Auf Ihrem Handy läuft ein VPN und Sie wollen es mit einem zweiten Handy oder einem Computer teilen, oder Sie haben es mit einem iPhone probiert und es klappte nicht.

**VPN teilen** (auf Android)

## Zweites Handy von Android

1. Verbinden Sie auf dem ersten Android-Handy Workbench VPN über einen Server. Der direkte Umgehungsmodus kann nicht teilen.
2. Schalten Sie den Handy-Hotspot ein oder verbinden Sie beide Handys mit demselben WLAN (kein Gast-WLAN).
3. Öffnen Sie **Mehr → VPN teilen** und tippen Sie auf **Teilen einschalten**. Ein QR-Code, **Adresse** und **Port** (meist `8899`) erscheinen.
4. Scannen Sie auf dem zweiten Handy den QR-Code:
   - Android mit Workbench VPN: Tippen Sie auf **Über dieses Handy verbinden**. Alle Apps laufen über das erste Handy, auch Anrufe und Spiele per UDP, wenn der Server UDP unterstützt.
   - iPhone: Öffnen Sie die Einrichtungsseite, kopieren Sie die `/proxy.pac`-Adresse, öffnen Sie Einstellungen → WLAN → i → Proxy konfigurieren → Automatisch und fügen Sie sie bei URL ein (oder tragen Sie **Adresse** und **Port** manuell ein).
   - Android ohne App: Öffnen Sie die Einstellungen dieses WLANs, wählen Sie einen manuellen Proxy und tragen Sie **Adresse** und **Port** ein.
5. Wenn das zweite Handy eine Seite über den Proxy öffnet, tippen Sie auf dem ersten Android-Handy auf **Ja, zulassen**.

## Computer per USB-Kabel oder als Proxy von Android

Der normale [Android-Hotspot und USB-Tethering](https://support.google.com/android/answer/9059108) umgehen VPN-Apps ([VpnService](https://developer.android.com/reference/android/net/VpnService)). Nutzen Sie stattdessen **VPN teilen**:

1. Verbinden Sie Workbench VPN auf dem Android-Handy über einen Server.
2. Für ein USB-Kabel (Windows, Linux oder macOS bei unterstütztem USB-Ethernet) verbinden Sie zuerst ein Datenkabel und schalten USB-Tethering in den Android-Netzwerkeinstellungen ein. Ohne Kabel schalten Sie den Hotspot ein oder nutzen dasselbe WLAN.
3. Öffnen Sie **Mehr → VPN teilen** und tippen Sie auf **Teilen einschalten**. Die App zeigt die lokale **Adresse**, den **Port** (meist `8899`) und den `/proxy.pac`-Link.
4. Tragen Sie am Computer diese `/proxy.pac`-URL oder manuell HTTP/HTTPS-**Adresse** und **Port** ein (Benutzername und Passwort leer): Windows (Einstellungen → Netzwerk und Internet → Proxy), macOS (Systemeinstellungen → Netzwerk → Details → Proxies), Linux-Netzwerkeinstellungen oder eine einzelne Programmeinstellung.
5. Öffnen Sie am Computer eine beliebige Seite und tippen Sie auf dem Android-Handy auf **Ja, zulassen**.

Nur Apps, die den Proxy nutzen, schicken TCP-Verkehr über das Handy. Spiele per UDP und Apps ohne Proxy können Ihre Adresse zeigen. Stellen Sie danach die vorherige Proxy-Einstellung wieder her. Stoppt das Teilen, versucht das Handy es fortzusetzen, sobald das VPN zurück ist. Eine neue Hotspot-Adresse braucht eventuell eine neue Freigabe.

## Drei Wege mit einem iPhone

Der iOS-[Persönliche Hotspot](https://support.apple.com/en-us/111785) teilt mobile Daten direkt und reicht VPN-Apps von Drittanbietern nicht an andere Geräte weiter. Nutzen Sie stattdessen einen dieser drei Wege:

1. Schalten Sie den Persönlichen Hotspot auf dem iPhone nur für das Internet ein und starten Sie [Proxy Workbench am Computer](connect.de.md) oder [Workbench VPN auf Android](phone-android.de.md).
2. Starten Sie [Proxy Workbench auf einem Computer](phone-iphone.de.md) im selben WLAN und teilen Sie das VPN mit dem iPhone und anderen Geräten (oder nutzen Sie ein [Heim-Gateway auf Linux](home-gateway.de.md)).
3. Richten Sie eine Verbindung zu [Ihrem eigenen Server](i-have-a-key.de.md) auf einem [Router](home-router.de.md) ein und prüfen Sie die Verbindung auf jedem Gerät.

## Wenn es nicht geklappt hat

- Das Android-Handy fragt nicht nach Erlaubnis. Schalten Sie USB-Tethering oder Hotspot ein, bevor Sie auf **Teilen einschalten** tippen, und meiden Sie Gast-WLANs, die Geräte isolieren.
- Kein Internet nach dem Stoppen. Stellen Sie den Proxy auf dem zweiten Handy oder Computer wieder auf Aus.
- Hinweis zum Datenschutz. Geben Sie keine Passwörter ein und öffnen Sie kein Online-Banking über kostenlose Server von Fremden ([Wie sicher ist das?](is-it-safe.de.md)).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
