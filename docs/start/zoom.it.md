---
layout: guide
lang: it
title: "Zoom e riunioni video"
description: "Risolvi le chiamate Zoom che si bloccano o non si connettono e scegli un server adatto alle riunioni video."
entrance: open
order: 32
---

# Zoom e riunioni video

[English](zoom.md)

Le riunioni Zoom si bloccano, perdono l’audio oppure non si connettono sulla tua rete.

## Cosa fare

1. La [guida di rete di Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) consiglia di evitare i proxy web per audio e video in tempo reale, perché i proxy aggiungono ritardo. Se accetti che Zoom veda il tuo indirizzo IP, puoi escluderlo con [Un solo programma tramite la VPN](one-program.it.md).
2. Se la tua rete blocca Zoom, apri Proxy Workbench, scegli **Internet**, premi **Connetti** e attiva **Tutto il computer** ([Scegliere cosa passa dalla VPN](whole-computer.it.md)) così i flussi multimediali UDP di Zoom (porte 3478, 3479 e da 8801 a 8810 secondo il [Supporto Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)) passano dalla VPN.
3. Scegli un paese vicino in **Paese** ([Scegli un paese](choose-country.it.md)).
4. Premi **Velocità e pulizia** prima della riunione per controllare velocità e stabilità ([Controlla la velocità e l’indirizzo](check-connection.it.md)).
5. Partecipa a una breve chiamata di prova per controllare microfono e videocamera.

## Su un telefono Android

1. Apri [Workbench VPN](phone-android.it.md), tocca **Per tutto** e scegli **Chiamate**.
2. Tocca **Connetti**, poi controlla il ritardo UDP in **Altro** → **Giochi e chiamate** se l’audio arriva in ritardo.

I server pubblici gratuiti possono rallentare o scollegarsi a metà chiamata. Per chiamate di lavoro o riunioni lunghe, [un tuo server](own-server.it.md) è più stabile.

## Se non ha funzionato

- Audio o video a scatti. Scegli un paese più vicino oppure premi **Un altro server** e disattiva il video HD durante la chiamata.
- Zoom mostra un errore di rete. Verifica che **Tutto il computer** sia attivo. Nelle reti di lavoro o di scuola, firewall restrittivi possono bloccare del tutto UDP.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
