---
layout: guide
lang: it
title: "La VPN non funziona più dopo l’aggiornamento di iPhone: controlla passo dopo passo"
description: "Sei controlli dal più semplice al più avanzato quando una VPN non si connette o non carica i siti dopo un aggiornamento di iOS."
entrance: open
order: 14.3
---

# La VPN non funziona più dopo l’aggiornamento di iPhone: controlla passo dopo passo

[English](iphone-after-update.md)

Dopo un aggiornamento di iOS, la VPN smette spesso di funzionare perché l’elenco dei server gratuiti è scaduto, l’app va aggiornata dall’App Store o la configurazione VPN salvata va ricreata. Segui i passaggi qui sotto dal più semplice al più avanzato e fermati appena i siti si aprono.

## 1. Prova internet normale e riavvia l’iPhone

Disattiva la VPN nell’app e apri un sito normale. Se non si carica nulla, controlla prima il Wi-Fi o i dati cellulare, poi riavvia l’iPhone.

## 2. Aggiorna l’elenco dei server

I server gratuiti durano poco.

- In [Hiddify](https://apps.apple.com/app/id6596777532), tocca il pulsante con due frecce sulla scheda del profilo.
- In [Karing](https://apps.apple.com/app/id6472431552), apri **I Miei Profili** e tocca la nuvola con la freccia.
- Se non aiuta, scegli un altro paese (tranne il tuo) dalla [pagina dei server](https://proxyworkbench.com/servers.it.html).

## 3. Aggiorna l’app nell’App Store

Apri l’App Store e installa gli aggiornamenti disponibili per [Hiddify](https://apps.apple.com/app/id6596777532), [Karing](https://apps.apple.com/app/id6472431552), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215), [Streisand](https://apps.apple.com/app/id6450534064) o [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690). Dopo un grande aggiornamento di iOS, gli sviluppatori pubblicano spesso correzioni per il tunnel.

## 4. Controlla una seconda VPN, proxy Wi-Fi, DNS e data

- Apri **Impostazioni → Generali → VPN e gestione dispositivo** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)). Disattiva eventuali altre VPN e controlla **DNS**: un vecchio profilo DNS può creare conflitto.
- Apri **Impostazioni → Wi-Fi**, tocca la “i” accanto alla tua rete e controlla **Configura proxy**. Se non stai condividendo dal computer, impostalo su **No**.
- Assicurati che data e ora siano impostate in automatico: un orologio sbagliato blocca le connessioni cifrate.

## 5. Elimina e ricrea la configurazione VPN

1. Apri **Impostazioni → Generali → VPN e gestione dispositivo → VPN** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).
2. Tocca la “i” accanto all’app, tocca **Elimina VPN** e conferma.
3. Riapri l’app, tocca Connetti, tocca **Consenti** e inserisci il codice dell’iPhone.

Se usi un profilo IKEv2, ricorda che da iOS 26 Apple ha rimosso i vecchi metodi di cifratura (DES, 3DES, SHA-1 e gruppi di chiavi deboli). Ti serve un profilo moderno con AES-256-GCM e SHA2-256.

## 6. Prova una seconda app o ripristina le impostazioni di rete

Se un’app continua a non funzionare, aggiungi lo stesso elenco in una seconda app dalla [tabella delle cinque app](iphone-apps.it.md). Come ultima risorsa, apri **Impostazioni → Generali → Trasferisci o inizializza iPhone → Ripristina → Ripristina impostazioni rete** ([Apple](https://support.apple.com/guide/iphone/iphea1c2fe48/ios)). Questo cancella le password Wi-Fi salvate e le VPN manuali, ma conserva foto, app e file.

Guide correlate: [Come disattivare o rimuovere qualsiasi VPN](turn-off-vpn.it.md) · [Connesso, ma non si apre nulla](connected-but-nothing-opens.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
