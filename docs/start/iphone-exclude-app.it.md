---
layout: guide
lang: it
title: "Disattivare la VPN per una sola app su iPhone"
description: "Perché iOS di solito non permette di escludere una singola app dalla VPN e quali alternative pratiche esistono su iPhone."
entrance: open
order: 14.4
---

# Disattivare la VPN per una sola app su iPhone

[English](iphone-exclude-app.md)

Di solito iOS non permette a una normale app VPN di escludere un’altra app per nome. Apple limita le regole VPN per singola app ai dispositivi gestiti da un’organizzazione tramite MDM ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). Ecco perché né [Hiddify](https://apps.apple.com/app/id6596777532) né [Karing](https://apps.apple.com/app/id6472431552) hanno un elenco di app escluse come su Android.

## Cosa usare al suo posto

### 1. Regola per nome del sito (dominio)

Se un servizio rifiuta la VPN, aggiungi il suo dominio (per esempio quello della tua banca) alle regole di connessione diretta in [Karing](https://apps.apple.com/app/id6472431552) o [Streisand](https://apps.apple.com/app/id6450534064). Le richieste verso quel dominio passano direttamente mentre il resto del traffico resta nella VPN.

### 2. Disattivare la VPN mentre quell’app è aperta

Con l’app **Comandi Rapidi** di Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) e **Karing**, crea due automazioni:

1. **Automazione → + → App**: scegli l’app, seleziona **Viene aperta**, scegli **Esegui immediatamente** e aggiungi l’azione di **Karing** per disattivare la VPN.
2. Crea una seconda automazione con **Viene chiusa** che riattiva **Karing**.

Vedi i passaggi completi in [Avvio automatico VPN su iPhone](iphone-auto-vpn.it.md). Ricorda che mentre quell’app è aperta, tutto il traffico dell’iPhone passa direttamente senza VPN.

### 3. Regole regionali dentro l’app

Scegli il paese in cui ti trovi durante la configurazione: **Regione** (Region) in [Hiddify](https://apps.apple.com/app/id6596777532) o **Paese o Regione** (Country Or Region) in [Karing](https://apps.apple.com/app/id6472431552). Così molti siti locali passano direttamente senza dover creare un elenco a mano.

### 4. Tramite un computer a casa

Quando l’iPhone si collega tramite Proxy Workbench con **Senza app, con questo Wi‑Fi** ([guida](phone-iphone.it.md#2-senza-app-con-questa-rete-wi-fi)), sul computer apri **Tutti i metodi e le impostazioni → Scegliere quali siti passano dalla connessione → Tutti tranne**, aggiungi i domini e premi **Salva**.

Su Android e sui computer desktop, escludere una singola app per nome funziona direttamente ([Fai passare un programma dalla VPN](one-program.it.md)).

## Da ricordare

Qualsiasi sito o app che passa direttamente vede il tuo vero indirizzo IP, e il tuo provider internet vede che lo apri. Per banca, password e pagamenti, passare direttamente è di solito più sicuro che usare server gratuiti gestiti da sconosciuti.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
