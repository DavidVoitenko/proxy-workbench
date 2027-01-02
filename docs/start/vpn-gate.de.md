---
layout: guide
lang: de
title: "VPN Gate und kostenlose öffentliche Server"
description: "Proxy Workbench enthält keine VPN-Gate-Relays. So verbinden Sie sich stattdessen mit unserer eigenen kostenlosen Serverliste."
entrance: open
order: 42
---

# VPN Gate und kostenlose öffentliche Server

[English](vpn-gate.md)

Sie suchen kostenlose Freiwilligen-Server wie [VPN Gate](https://www.vpngate.net/) (das Projekt der Universität Tsukuba) oder versuchen, eine `.ovpn`-Datei von VPN Gate in Proxy Workbench zu öffnen.

Proxy Workbench enthält **keine** VPN-Gate-Server und kann keine `.ovpn`-, SoftEther-, L2TP/IPsec- oder MS-SSTP-Profile öffnen. Stattdessen nutzt die App ihren eigenen Katalog kostenloser öffentlicher Server (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 und andere), der alle 3 Stunden auf der [aktuellen Serverseite](https://proxyworkbench.com/servers.de.html) aktualisiert wird.

1. Öffnen Sie Proxy Workbench, gehen Sie zu **Internet** und klicken Sie auf **Verbinden**. Erlauben Sie kostenlose Server einmalig mit **Verstanden, verbinden**.
2. Brauchen Sie Japan oder ein anderes Land? Klicken Sie auf **Land** (auf Android: **Länder**), geben Sie den Ländernamen oder `JP` ein und wählen Sie es aus ([Ein Land auswählen](choose-country.de.md)).
3. Welche Länder gerade antworten, sehen Sie auf der [Serverseite](https://proxyworkbench.com/servers.de.html).
4. Wenn Sie gezielt SoftEther-, OpenVPN- oder L2TP/IPsec-Relays von VPN Gate brauchen, laden Sie diese direkt von [vpngate.net](https://www.vpngate.net/) herunter und nutzen Sie einen Client, der diese Protokolle unterstützt.

Sowohl Freiwilligen-Relays von VPN Gate als auch unsere kostenlosen öffentlichen Server werden von fremden Personen betrieben, die sehen können, welche Websites Sie öffnen. Nutzen Sie sie niemals für Passwörter oder Online-Banking ([Wie sicher ist das?](is-it-safe.de.md)).

## Wenn es nicht geklappt hat

- **Eine `.ovpn`-Datei wird abgelehnt.** Proxy Workbench unterstützt weder OpenVPN noch SoftEther. Nutzen Sie unsere integrierten kostenlosen Server oder öffnen Sie VPN-Gate-Konfigurationen in dem von VPN Gate empfohlenen Client.
- **Kein funktionierender Server im gewünschten Land.** Klicken Sie auf **Weitere suchen** (auf Android: **Weiter suchen**) oder wählen Sie ein Nachbarland, das gerade antwortet.
- **Sie brauchen jeden Tag einen stabilen Server.** Kostenlose öffentliche Server kommen und gehen. Denken Sie über [einen eigenen Server](own-server.de.md) nach.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
