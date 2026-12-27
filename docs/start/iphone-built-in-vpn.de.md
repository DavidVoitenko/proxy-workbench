---
layout: guide
lang: de
title: "Integriertes iPhone-VPN: was es kann und was nicht"
description: "Warum die iPhone-Einstellungen Ihren eigenen IKEv2-Server unterstützen, aber nicht VLESS, WireGuard oder offene Serverlisten."
entrance: open
order: 14.9
---

# Integriertes iPhone-VPN: was es kann und was nicht

[English](iphone-built-in-vpn.md)

Sie möchten auf Ihrem iPhone ein VPN nur über Apples integrierte **Einstellungen → VPN** oder ein `.mobileconfig`-Profil nutzen, ohne eine App aus dem App Store zu installieren.

## VPN Gate

Fremde betreiben diese Server. Sie können Webadressen sehen und protokollieren. L2TP/IPsec nutzt eine ältere Verschlüsselung und einen öffentlich bekannten gemeinsamen Schlüssel.

[Ohne Apps und App Store](https://proxyworkbench.com/iphone.de.html#builtin) · Letzte Prüfung anzeigen

Prüfen Sie das Datum. Die Liste aktualisiert sich nicht selbst. Laden Sie das Profil in Safari, öffnen Sie es und tippen Sie auf „Erlauben“. Öffnen Sie in den Einstellungen „Profil geladen“. Das Profil ist unsigniert. Prüfen Sie vor der Installation, ob es nur VPN-Gate-Verbindungen enthält, keine Zertifikate oder Geräteverwaltung.

Wählen Sie unter „Allgemein → VPN und Geräteverwaltung → VPN“ einen Server und schalten Sie VPN ein. Bei einem Abbruch können Daten am VPN vorbeigehen. Wählen Sie von Hand einen anderen Server. Um alle Einträge zu löschen, öffnen Sie „Proxy Workbench · VPN Gate“ und tippen Sie auf „Profil entfernen“.

Wählen Sie bei [VPN Gate](https://www.vpngate.net/en/) einen L2TP/IPsec-Server und lesen Sie die Bedingungen des Betreibers. Fügen Sie in der VPN-Liste eine L2TP-Konfiguration hinzu. Geben Sie die Serveradresse und die [Zugangsdaten](https://www.vpngate.net/en/howto_l2tp.aspx) ein. Wählen Sie, ob der gesamte Datenverkehr über das VPN laufen soll, und speichern Sie die Einstellungen.

## IKEv2

[Eigener IKEv2-Server für Apple-Geräte](iphone-own-server.de.md)

**Telefon und andere Geräte → iPhone und Apple TV → Integriertes VPN**

Für Ihren eigenen Server empfehlen wir das integrierte VPN. Nach der Einrichtung brauchen Sie diesen Computer nicht mehr. Verwenden Sie nur ein Profil von Ihrem eigenen Server. Prüfen Sie vor der Installation die Adresse und die Zertifikate. Wählen Sie ein IKEv2-Profil im XML-Format mit höchstens 256 KB.

**QR-Code zeigen** · Ein Download im Heimnetzwerk innerhalb von 5 Minuten. Zeigen Sie den Code niemandem. Öffnen Sie den Link aus dem Code im selben Netzwerk in Safari. Vergleichen Sie bei einer Warnung die Adresse und den Fingerabdruck des Zertifikats. Erlauben Sie den Download. Wählen Sie innerhalb von 8 Minuten „Einstellungen“ → „Profil geladen“ → „Installieren“.

**Download abbrechen** · [sing-box](iphone-auto-switch.de.md)

- **Was es kann:** sich mit **Ihrem eigenen IKEv2-Server** (zum Beispiel strongSwan) verbinden, manuell oder über ein `.mobileconfig`-Profil, mit moderner Verschlüsselung (etwa AES-256-GCM und SHA2-256), Benutzername und Passwort (EAP), Zertifikat oder gemeinsamem Schlüssel, MOBIKE und On-Demand-Regeln. Das iPhone akzeptiert außerdem ein `.mobileconfig`-Profil für verschlüsseltes DNS (`proxy-workbench unblock share --dns`), wobei DNS allein kein VPN ist.
- **Was es nicht kann:** Apples integrierter Client unterstützt weder `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` noch `WireGuard`.

1. Wenn Sie bereits einen eigenen IKEv2-Server betreiben, öffnen Sie **Einstellungen → Allgemein → VPN und Geräteverwaltung → VPN → VPN-Konfiguration hinzufügen**, wählen **IKEv2**, geben Server, Entfernte ID, Lokale ID sowie Ihre Zugangsdaten oder Ihr Zertifikat ein und schalten die Verbindung ein.
2. Wenn Ihnen Ihr IKEv2-Server eine `.mobileconfig`-Datei gibt, öffnen Sie sie in **Safari** (andere Browser speichern die Datei nur), tippen auf **Erlauben** und öffnen innerhalb von 8 Minuten **Einstellungen → Profil geladen → Installieren** ([Apple](https://support.apple.com/102400)).
3. Um unsere offene Serverliste oder einen VLESS-, Trojan-, Shadowsocks- oder WireGuard-Schlüssel auf dem iPhone ohne Computer zu nutzen, installieren Sie stattdessen eine kostenlose App aus dem App Store: siehe [Ihr iPhone: ein Weg, der passt](iphone.de.md) und [Fünf kostenlose Apps für das iPhone](iphone-apps.de.md).
4. Wenn Sie keine Apps installieren können und einen Computer im selben WLAN haben, nutzen Sie den WLAN-Proxy oder das Profil für verschlüsseltes DNS: siehe [Verschlüsseltes DNS und WLAN-Proxy](iphone-dns-proxy.de.md).

## Wenn es nicht geklappt hat

- **Integriertes IKEv2 bleibt bei „Verbinden“ stehen oder bricht ab.** Das Netz sperrt vielleicht IKEv2 (UDP 500/4500), oder der Server nutzt ältere Verfahren, die neuere iOS-Versionen nicht mehr zulassen. Wechseln Sie zu einem verschleierten Protokoll in [Hiddify oder Karing](iphone.de.md).
- **Die geladene `.mobileconfig`-Datei ist verschwunden.** Installieren Sie sie innerhalb von 8 Minuten unter **Einstellungen → Profil geladen**. Alte Profile entfernen Sie unter **Einstellungen → Allgemein → VPN und Geräteverwaltung**.
- **Sie wissen nicht, welche Option zu Ihrem iPhone passt.** Beantworten Sie drei kurze Fragen in [Ihr iPhone: ein Weg, der passt](iphone.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
