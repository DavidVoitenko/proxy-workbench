---
layout: guide
lang: de
title: "Was wählen: Proxy, VPN, Tor oder DNS"
description: "Was ein VPN ist, was Ihr Anbieter sieht und was jede Methode vor dem Anbieter, der Website und dem Serverbetreiber verbirgt."
entrance: open
order: 4.5
---

# Was wählen: Proxy, VPN, Tor oder DNS

[English](vpn-proxy-tor-dns.md)

## Was ist ein VPN und was sieht der Anbieter

Ein VPN ist ein verschlüsselter Weg von Ihrem Gerät zu einem anderen Computer, dem Server. Websites werden von dort aus geöffnet. Ihr Internetanbieter sieht, dass Sie sich mit dem Server verbinden, wann und wie viele Daten fließen, aber nicht, welche Websites Sie öffnen. Das sieht stattdessen der Betreiber des Servers. Ein VPN macht Sie also nicht unsichtbar: Es verlagert Ihr Vertrauen vom Anbieter auf den Betreiber des Servers.

<!-- who-sees -->

## Was vor wem verborgen bleibt

| Weg | Vor dem Anbieter: welche Websites Sie öffnen | Vor der Website: Ihre Adresse | Vor dem Betreiber des Servers |
| --- | --- | --- | --- |
| Proxy | Meist nicht verborgen | Verborgen, in dem Programm, das ihn nutzt | Sieht Ihre Adresse und die Websites |
| VPN | Verborgen | Verborgen | Sieht Ihre Adresse und die Websites |
| Tor | Verborgen | Verborgen | Kein einzelner Betreiber sieht beides |
| Verschlüsseltes DNS | Nur die Anfragen: Der Anbieter erkennt die Website oft trotzdem | Nicht verborgen | Der DNS-Dienst sieht Ihre Adresse und die abgefragten Namen |

**Proxy.** Ein Vermittler für ein einzelnes Programm, zum Beispiel einen Browser. Die meisten kostenlosen Proxys nutzen keine Verschlüsselung, deshalb sieht Ihr Anbieter auch die Websites.

**VPN.** Leitet den Browser oder den ganzen Computer über einen Server. Anrufe im Browser und manche Programme können daran vorbeigehen, solange nicht [der ganze Computer](whole-computer.de.md) abgedeckt ist.

**Tor.** Leitet die Verbindung über mehrere Server verschiedener Personen. Das ist langsam. Ihr Anbieter kann erkennen, dass Sie Tor nutzen, und viele Websites sind bei diesen Adressen misstrauisch. Der letzte Server sieht die Website, aber nicht Ihre Adresse. [Tor in der App](../vpn/tor-and-warp.md).

**Verschlüsseltes DNS.** Verbirgt nur die Frage „Wie lautet die Adresse dieser Website?“ und verhindert, dass die Antwort ersetzt wird. Es hilft gegen einfache Sperren und ist kein VPN.

Bei jedem Weg erkennt die Website Sie, sobald Sie sich anmelden. Bei `https://` sieht ein Serverbetreiber nur den Namen der Website, nicht, was Sie lesen oder eintippen. Kostenlose Server gehören Fremden: darüber kein Online-Banking und keine Passwörter. Mehr: [Wie sicher ist das?](is-it-safe.de.md)

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
