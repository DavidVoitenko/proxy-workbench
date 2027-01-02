---
layout: guide
lang: de
title: "Verschlüsseltes DNS in einer Datei und WLAN-Proxy mit einer Zeile"
description: "Was Proxy Workbench bereits für ein iPhone ohne App bietet: ein verschlüsseltes DNS-Profil und einen automatischen WLAN-Proxy mit einer Zeile."
entrance: open
order: 14.6
---

# Verschlüsseltes DNS in einer Datei und WLAN-Proxy mit einer Zeile

[English](iphone-dns-proxy.md)

Beide Möglichkeiten gibt es bereits in Proxy Workbench. Sie laufen über einen Computer im selben WLAN: Das verschlüsselte DNS-Profil wird über das Terminal bereitgestellt, und der einzeilige WLAN-Proxy ist direkt in der Desktop-App enthalten. Keine der beiden Möglichkeiten ersetzt ein vollständiges VPN außerhalb Ihres Heim-WLANs.

## Verschlüsseltes DNS in einer Datei (iOS 14 und neuer)

Eine `.mobileconfig`-Datei verschlüsselt DNS-Anfragen über Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) oder AdGuard (`adguard`). Das ist kein VPN: Es verbirgt nur DNS-Anfragen vor einfachen Sperren und ändert Ihre IP-Adresse nicht ([Proxy, VPN, Tor oder DNS](vpn-proxy-tor-dns.de.md)).

1. Führen Sie auf dem Computer im Terminal Folgendes aus:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   Sie können `cloudflare` durch `google`, `quad9` oder `adguard` ersetzen.
2. Scannen Sie den QR-Code mit der iPhone-Kamera im selben WLAN und öffnen Sie die Seite in **Safari** (andere Browser installieren das Profil nicht). Eine Warnung zum Zertifikat Ihres Computers ist normal: Fahren Sie nur fort, wenn die Adresse stimmt.
3. Tippen Sie auf **Einstellung laden** und auf **Erlauben**.
4. Öffnen Sie innerhalb von 8 Minuten **Einstellungen → Profil geladen** und tippen Sie auf **Installieren** ([Apple](https://support.apple.com/102400)).

Um das Profil später zu entfernen, öffnen Sie **Einstellungen → Allgemein → VPN und Geräteverwaltung** und tippen Sie auf **Profil entfernen** ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). Es gibt noch keine Taste in der Desktop-App und keinen direkten `.mobileconfig`-Download auf der Website: Derzeit funktioniert es nur über das Terminal. Mehr dazu: [Handys über den Computer verbinden](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## Einzeiliger Proxy im WLAN

Damit laufen Safari und die meisten iPhone-Apps über die Verbindung von Proxy Workbench auf Ihrem Computer, ohne dass eine App auf dem iPhone installiert ist ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

1. Öffnen Sie am Computer **Internet**, drücken Sie **Verbinden** und warten Sie auf **Sie sind verbunden**.
2. Drücken Sie **Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden → iPhone → Ohne App, über dieses WLAN**. (Terminal: `proxy-workbench unblock share --wifi`.)
3. Scannen Sie den QR-Code mit dem iPhone und tippen Sie auf **Adresse kopieren**.
4. Öffnen Sie **Einstellungen → WLAN**, tippen Sie neben Ihrem Netzwerk auf das „i“, öffnen Sie ganz unten **Proxy konfigurieren**, wählen Sie **Automatisch**, fügen Sie die Adresse in **URL** ein und tippen Sie auf **Sichern**.
5. Kehren Sie zur Seite auf dem Handy zurück und tippen Sie auf **Prüfen**.

**Grenzen:** Das funktioniert nur, solange der Computer im selben WLAN eingeschaltet bleibt (ohne Computer in der Nähe gibt es keinen einzeiligen Fernproxy). Anrufe, Spiele, E-Mails und manche Messenger laufen am Computer vorbei. Wenn Sie fertig sind, stellen Sie **Proxy konfigurieren** zurück auf **Aus**, sonst laden Websites sehr langsam oder gar nicht mehr, sobald der Computer aus ist. Mehr dazu: [Ein iPhone verbinden: drei Möglichkeiten](phone-iphone.de.md#2-ohne-apps-über-dieses-wlan).

Nutzt Ihr Computer kostenlose Server, werden diese von Fremden betrieben. Diese können sehen, welche Websites Sie öffnen. Geben Sie darüber keine Passwörter ein und nutzen Sie darüber kein Onlinebanking.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
