---
layout: guide
lang: de
title: "Integriertes iPhone-VPN: was es kann und was nicht"
description: "Warum die iPhone-Einstellungen Ihren eigenen IKEv2-Server unterstützen, aber nicht VLESS, WireGuard oder offene Serverlisten."
entrance: open
order: 14.8
---

# Integriertes iPhone-VPN: was es kann und was nicht

[English](iphone-built-in-vpn.md)

Sie möchten auf Ihrem iPhone ein VPN nur über Apples integrierte **Einstellungen → VPN** oder ein `.mobileconfig`-Profil nutzen, ohne eine App aus dem App Store zu installieren.

- **Was es kann:** sich mit **Ihrem eigenen IKEv2-Server** (zum Beispiel strongSwan) verbinden, manuell oder über ein `.mobileconfig`-Profil, mit moderner Verschlüsselung (etwa AES-256-GCM und SHA2-256), Benutzername und Passwort (EAP), Zertifikat oder gemeinsamem Schlüssel, MOBIKE und On-Demand-Regeln. Das iPhone akzeptiert außerdem ein `.mobileconfig`-Profil für verschlüsseltes DNS (`proxy-workbench unblock share --dns`), wobei DNS allein kein VPN ist.
- **Was es nicht kann:** Apples integrierter Client unterstützt weder `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` noch `WireGuard`. Offene Serverlisten können sich nicht über die integrierten VPN-Einstellungen verbinden. Die Einrichtung eines eigenen Servers in Proxy Workbench installiert Mihomo statt IKEv2, daher erzeugt die App kein fertiges `.mobileconfig`-VPN-Profil. Außerdem hat IKEv2 keine Verschleierung des Datenverkehrs und wird in Netzen, die VPN-Protokolle filtern, leicht gesperrt.

1. Wenn Sie bereits einen eigenen IKEv2-Server betreiben, öffnen Sie **Einstellungen → Allgemein → VPN und Geräteverwaltung → VPN → VPN-Konfiguration hinzufügen**, wählen **IKEv2**, geben Server, Entfernte ID, Lokale ID sowie Ihre Zugangsdaten oder Ihr Zertifikat ein und schalten die Verbindung ein.
2. Wenn Ihnen Ihr IKEv2-Server eine `.mobileconfig`-Datei gibt, öffnen Sie sie in **Safari** (andere Browser speichern die Datei nur), tippen auf **Erlauben** und öffnen innerhalb von 8 Minuten **Einstellungen → Profil geladen → Installieren** ([Apple](https://support.apple.com/102400)).
3. Um unsere offene Serverliste oder einen VLESS-, Trojan-, Shadowsocks- oder WireGuard-Schlüssel auf dem iPhone ohne Computer zu nutzen, installieren Sie stattdessen eine kostenlose App aus dem App Store: siehe [Ihr iPhone: ein Weg, der passt](iphone.de.md) und [Fünf kostenlose Apps für das iPhone](iphone-apps.de.md).
4. Wenn Sie keine Apps installieren können und einen Computer im selben WLAN haben, nutzen Sie den WLAN-Proxy oder das Profil für verschlüsseltes DNS: siehe [Verschlüsseltes DNS und WLAN-Proxy](iphone-dns-proxy.de.md).

## Wenn es nicht geklappt hat

- **Integriertes IKEv2 bleibt bei „Verbinden“ stehen oder bricht ab.** Das Netz sperrt vielleicht IKEv2 (UDP 500/4500), oder der Server nutzt ältere Verfahren, die neuere iOS-Versionen nicht mehr zulassen. Wechseln Sie zu einem verschleierten Protokoll in [Hiddify oder Karing](iphone.de.md).
- **Die geladene `.mobileconfig`-Datei ist verschwunden.** Installieren Sie sie innerhalb von 8 Minuten unter **Einstellungen → Profil geladen**. Alte Profile entfernen Sie unter **Einstellungen → Allgemein → VPN und Geräteverwaltung**.
- **Sie wissen nicht, welche Option zu Ihrem iPhone passt.** Beantworten Sie drei kurze Fragen in [Ihr iPhone: ein Weg, der passt](iphone.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
