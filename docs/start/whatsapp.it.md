---
layout: guide
lang: it
title: "Messaggi e chiamate su WhatsApp"
description: "Risolvi le chiamate di WhatsApp su VPN con UDP oppure avvia il proxy ufficiale di WhatsApp per i messaggi."
entrance: open
order: 30
---

# Messaggi e chiamate su WhatsApp

[English](whatsapp.md)

I messaggi di WhatsApp non partono oppure le chiamate vocali e video restano in riconnessione e cadono.

## Chiamate e messaggi su un telefono Android

1. Apri [Workbench VPN](phone-android.it.md), tocca **Per tutto** e scegli **Chiamate**, così l’app sceglie server che lasciano passare UDP con ritardo ridotto e costante.
2. Tocca **Connetti** e assicurati che si connetta tramite un server e non con **Senza server**.
3. Se le chiamate scattano ancora, apri **Altro** → **Giochi e chiamate** e tocca **Trova server per giocare** per confrontare i tempi di risposta UDP.

## Chiamate e messaggi su un computer

1. Apri Proxy Workbench, scegli **Internet**, premi **Connetti** e attiva **Tutto il computer** ([Scegliere cosa passa dalla VPN](whole-computer.it.md)).
2. Le chiamate di WhatsApp richiedono le porte UDP e TCP 3478, 3480 e 3484 ([FAQ chiamate di WhatsApp](https://faq.whatsapp.com/1318057905455179)). Un proxy solo per il browser non trasporta le chiamate.

## Proxy per i messaggi senza VPN sul telefono

1. Su un computer Linux con Docker, usa `proxy-workbench whatsapp-proxy`. Controlla il piano (`plan`), verifica l’immagine, poi avvia il proxy (`start`) e ottieni le istruzioni di configurazione (`guide`) ([guida proxy WhatsApp](../gateway/whatsapp-proxy.md)).
2. Usa una rete fidata. Chiunque raggiunga le porte aperte può usare il proxy. Sul telefono apri Impostazioni di WhatsApp → Spazio e dati → Proxy e inserisci l’indirizzo ([FAQ proxy di WhatsApp](https://faq.whatsapp.com/520504143274092)).

Il proxy chat integrato di WhatsApp trasporta testo e file multimediali, non chiamate vocali o video. I messaggi restano cifrati end-to-end da WhatsApp.

## Se non ha funzionato

- Le chiamate continuano a riconnettersi. Alcuni server gratuiti bloccano o perdono i pacchetti UDP. Premi **Un altro server** o scegli un paese più vicino. Per chiamate regolari, [il tuo server](own-server.it.md) è più stabile.
- WhatsApp Web funziona, l’app desktop no. Controlla che **Tutto il computer** sia attivo.
- I messaggi si fermano dopo aver spento il proxy Docker. Disattiva l’impostazione proxy in WhatsApp.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
