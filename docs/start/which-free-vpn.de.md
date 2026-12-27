---
layout: guide
lang: de
title: "Welches kostenlose VPN wählen: ein ehrlicher Vergleich"
description: "Vergleichen Sie offene Serverlisten, kostenlose Tarife bekannter VPNs, Tor, Psiphon und Ihren eigenen Server mit offiziellen Links und klaren Vor- und Nachteilen."
entrance: open
order: 69
---

# Welches kostenlose VPN wählen: ein ehrlicher Vergleich

[English](which-free-vpn.md)

Kein einzelnes kostenloses VPN passt für jede Aufgabe, weil Server Geld kosten und jede kostenlose Option Datenschutz, Grenzen oder Stabilität gegen den Preis abwägt. Wählen Sie unten die Art, die wirklich zu Ihrem Bedarf passt.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.de.html">Proxy Workbench herunterladen</a></p>

| Art | Stärken | Grenzen und Risiken | Am besten geeignet für |
| --- | --- | --- | --- |
| **Offene öffentliche Server** (Proxy Workbench, [VPN Gate](https://www.vpngate.net/)) | Kostenlos, kein Konto, Open-Source-Clients ([Verbinden](connect.de.md), [Hinweis zu VPN Gate](vpn-gate.de.md)) | Betrieben von Fremden, die Ihre IP und Website-Namen sehen; Server kommen und gehen | Freies Lesen und Videos ohne Anmeldung |
| **Kostenlose Tarife bekannter Dienste** ([Proton VPN Free](https://protonvpn.com/free-vpn), [Windscribe Free](https://windscribe.com/features/use-for-free), [Cloudflare WARP](https://www.cloudflare.com/application/terms/)) | Veröffentlichte Richtlinien und verwaltete Server; Proton Free bietet unbegrenzte Daten auf 1 Gerät ohne Werbung und mit Open-Source-Apps; Windscribe Free bietet 10 GB/Monat mit E-Mail (2 GB ohne) in 10 Ländern | Für VPN-Tarife ist ein Konto nötig, Geräte-, Daten- und Ländergrenzen; Cloudflare WARP ist kein Länderwechsler und sieht bei alleiniger Nutzung Ihre echte IP | Tägliche Nutzung in diesen Grenzen, wenn Sie der Firma vertrauen |
| **[Tor](https://www.torproject.org/)** ([Handbuch](https://tb-manual.torproject.org/)) | Kostenlos, Open Source, mehrstufiges Freiwilligen-Netz, sodass kein einzelner Server sowohl Ihre IP als auch die Website sieht; [Brücken](https://tb-manual.torproject.org/bridges/) helfen in strengen Netzen | Bauartbedingt höhere Verzögerung, ungeeignet für Spiele oder Anrufe, häufige Website-Prüfungen (CAPTCHAs) | Datenschutzsensibles Surfen im Web |
| **[Psiphon](https://psiphon.ca/)** | Kostenlos, Open Source, kein Konto; wechselt automatisch zwischen VPN-, SSH- und HTTP-Proxy-Transporten | Kostenlose Version zeigt Werbung und setzt auf Zugang statt auf Anonymität | Schneller Zugang, wenn normale VPN-Protokolle blockiert sind |
| **Ihr eigener Server (VPS)** ([Anleitung](buy-own-vpn.de.md), [Einrichtung](own-server.de.md)) | Eigene IP, stabilere Verbindung, geeignet für Konten und E-Mail; kein Fremder sieht Ihren Verkehr (der Hoster sieht Abrechnung und Verkehr) | Kostet etwa 2 bis 7 $ bzw. 2 bis 7 € pro Monat, kurze Einrichtung nötig, ein Land pro Server | Tägliche Arbeit, vorsichtige Banknutzung und private Konten |

Proxy Workbench kann in einer einzigen Open-Source-App mit offenen öffentlichen Servern, Tor, Cloudflare WARP, Ihrer eigenen Kopie von Psiphon und Ihrem eigenen Server arbeiten ([Tor und WARP](../vpn/tor-and-warp.md)).

## So wählen Sie sicher

1. Überlegen Sie, ob Sie nur offene Seiten und Videos brauchen oder auch Konten, E-Mail und Arbeit.
2. Ordnen Sie diesen Bedarf einer Zeile oben zu: Nutzen Sie offene Server von Fremden nicht für Passwörter oder Bankgeschäfte ([Wie sicher ist das?](is-it-safe.de.md)).
3. Laden Sie nur von der offiziellen Website herunter und prüfen Sie SHA-256-Prüfsummen, falls vorhanden ([Download-Warnungen](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Prüfen Sie nach dem Verbinden auf [vpn-check](https://proxyworkbench.com/vpn-check.de.html), was Websites tatsächlich sehen, und lesen Sie [Proxy, VPN, Tor oder DNS](vpn-proxy-tor-dns.de.md).

## Warum sind manche kostenlose VPNs riskant?

Server zu betreiben kostet Geld. Wenn ein Dienst nicht erklärt, wie er sich finanziert (Bezahltarife, Förderungen, Werbung oder freiwillige Relays), seien Sie bei Datenschutzrichtlinie, Berechtigungen und Tracking vorsichtig.

## Ist Tor dasselbe wie ein VPN?

Nein. Tor leitet den Browser-Verkehr über mehrere Freiwilligen-Relays, damit kein einzelnes Relay sowohl weiß, wer Sie sind, als auch welche Seite Sie öffnen. Ein normales VPN schickt den Verkehr dagegen durch einen einzelnen Server, dem Sie vertrauen.

## Wann ist ein eigener gemieteter Server besser als jedes kostenlose VPN?

Wenn Sie jeden Tag dasselbe Land, stabile Videos oder Anrufe brauchen oder auf Konten und E-Mail zugreifen möchten, ohne eine IP-Adresse mit Fremden zu teilen.

## Wenn es nicht geklappt hat

- **In einem strengen Netz verbindet sich nichts.** Probieren Sie Tor-Brücken ([Details](../vpn/tor-and-warp.md)) oder lesen Sie [Nur erlaubte Seiten öffnen sich](allowed-sites-only.de.md).
- **Websites zeigen ständig CAPTCHAs.** Geteilte Ausgangsadressen lösen zusätzliche Prüfungen aus; wechseln Sie den Server oder nutzen Sie [Ihren eigenen Server](own-server.de.md).
- **Unsicher, wer Ihren Verkehr sieht.** Vergleichen Sie alle Wege unter [Proxy, VPN, Tor oder DNS](vpn-proxy-tor-dns.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
