---
layout: guide
lang: de
title: "Von einer anderen VPN-App wechseln"
description: "Übernehmen Sie kompatible Server-Links, Abonnements und Website-Ausnahmen in Proxy Workbench."
entrance: both
order: 4.5
---

# Von einer anderen VPN-App wechseln

[English](move-from-another-app.md)

Sie wechseln von einer anderen VPN- oder Proxy-App zu Proxy Workbench und möchten Ihre Server und Website-Listen übernehmen, ohne Ihre Verbindung zu unterbrechen.

**Was übernommen wird:** Links (`vless://`, `vmess://`, `ss://` inklusive Outline, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, `vpn://` von AmneziaVPN), `https://`-Abonnements, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, WireGuard/AmneziaWG `.conf`, Base64-Listen und `.pwopen`.

**Was nicht übernommen wird:** OpenVPN (`.ovpn`), IKEv2, SoftEther und geschlossene Bezahl-VPN-Apps, bei denen man sich nur mit E-Mail und Passwort anmeldet. Wenn ein Anbieter im Kundenkonto eine WireGuard-`.conf`-Datei bereitstellt, können Sie stattdessen diese Datei importieren.

1. Kopieren Sie in Ihrer alten App (etwa Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard oder AmneziaVPN) Ihre Server-Links oder die Abonnement-URL oder exportieren Sie die Konfigurationsdatei. Halten Sie Ihre Schlüssel geheim.
2. Trennen und schließen Sie die alte VPN-App, damit sich beide Apps nicht stören ([Wie Sie jedes VPN ausschalten oder entfernen](turn-off-vpn.de.md)).
3. Öffnen Sie Proxy Workbench, gehen Sie zu **Internet** und klicken Sie auf **Ich habe einen eigenen Proxy**.
4. Fügen Sie Ihre Links oder Ihr `https://`-Abonnement ein, oder klicken Sie auf **Was passt noch? → Datei öffnen**, um eine `.conf`-, YAML- oder JSON-Datei zu laden. Auf Android öffnen Sie **Mehr → Eigener Server oder Proxy**, fügen die Daten ein oder tippen auf **QR-Code scannen** oder **Datei öffnen**.
5. Klicken Sie auf **Prüfen und verbinden**. Wenn Sie Ausnahmen für Websites hatten, die direkt ohne VPN geöffnet werden sollen (etwa Ihre Bank), fügen Sie sie unter **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen → Alle außer** hinzu ([Wählen, was über das VPN läuft](whole-computer.de.md)).

## Wenn es nicht geklappt hat

- **Die App erkennt die Datei nicht.** `.ovpn`-, IKEv2- und SoftEther-Konfigurationen werden von der App nicht unterstützt. Prüfen Sie, ob Ihr Anbieter einen Export für VLESS, Shadowsocks oder WireGuard bietet.
- **Kein Server antwortet.** Prüfen Sie, ob das alte VPN vollständig ausgeschaltet ist und ob Ihr Schlüssel noch gültig ist ([Eigenen Server verbinden](i-have-a-key.de.md)).
- **Sie möchten mit Proxy Workbench selbst auf einen anderen Computer umziehen.** Nutzen Sie stattdessen [Auf einen neuen Computer umziehen](new-computer.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
