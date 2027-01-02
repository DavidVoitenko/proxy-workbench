---
layout: guide
lang: it
title: "Configurare la VPN su iPhone con Telegram"
description: "Ottieni un profilo o un codice QR da un bot, apri la pagina di configurazione in Safari o aggiungi un server condiviso da una persona che conosci."
entrance: open
order: 14.8
---

# Configurare la VPN su iPhone con Telegram

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

Apri la [Mini App](https://t.me/ProxyWorkbenchBot?startapp), oppure invia `/start` e tocca **iPhone**. Il comando `/iphone` apre subito la scheda. Se Telegram non è disponibile, apri la [pagina per iPhone](https://proxyworkbench.com/iphone.it.html) in Safari.

## VPN gratuita in tre passaggi

1. Tocca **1. Installa l’app**. Installa l’app gratuita **sing-box** dall’App Store.
2. Torna su Telegram e tocca **2. Aggiungi a sing-box**. Se la pagina resta dentro Telegram, apri il menu del browser e scegli **Apri in Safari**. Tocca **Aggiungi a sing-box**, consenti a Safari di aprire l’app e conferma l’importazione. In sing-box tocca **Import**, poi **Create**.
3. La prima volta tocca **Install Network Extension** in sing-box, poi **Consenti**, e inserisci il codice dell’iPhone. Seleziona il nuovo profilo e tocca ▶︎. L’app cambia server in automatico. Usa lo stesso interruttore per disattivare la VPN.

Nella Mini App tocca i numeri dei passaggi per segnarli come fatti. Il pulsante verde apre il passaggio successivo. Attiva la VPN in sing-box.

**Ti serve un paese specifico?** Prima del passaggio 2 tocca **Scegli un paese** oppure invia `/country`. In cima compaiono i paesi con i tempi di risposta più brevi all’ultimo controllo. Il numero accanto a ogni paese indica quanti server hanno risposto. Scrivi un nome o un codice paese. Seleziona il paese, poi tocca **Aggiungi a sing-box**. Per annullare la scelta, seleziona **Tutti i paesi**. Nella Mini App tocca la stella per salvare un preferito su questo dispositivo; toccala di nuovo per rimuoverlo.

Il bot mostra quanti server hanno risposto e quanto tempo fa sono stati controllati, usando l’ora UTC della verifica. Il [profilo](iphone-auto-switch.it.md) contiene una selezione di server. Se l’elenco ha più di un giorno, aggiornalo. Se un paese scompare, scegline un altro o riprova più tardi.

**Devi configurare un altro telefono?** Tocca **QR** sulla scheda dell’iPhone. Sul secondo telefono inquadra il codice con l’app Fotocamera, oppure in sing-box scegli **New Profile** → **Scan QR Code**. Puoi anche aggiungere l’indirizzo indicato nella didascalia come profilo remoto: il file è `iphone.json` per tutti i paesi oppure `servers/CC.json` per un singolo paese.

**Non riesci a connetterti?** Tocca **Non funziona?** oppure invia `/help` e prova un passaggio alla volta. Vedi la [guida](it-does-not-work.it.md) o prova [altre app per iPhone](iphone-without-computer.it.md).

Usa `/check` per confrontare gli indirizzi: tocca la prima riga prima di connetterti, attiva la VPN in sing-box e controlla la seconda riga. Un cambio di indirizzo da solo non dimostra che la VPN sia attiva. Il comando `/proxy` propone un proxy solo per Telegram: conferma in Telegram e, per disattivarlo, apri le impostazioni proxy di Telegram.

**Parlane a un amico** apre l’elenco delle chat. La scheda contiene solo un link pubblico al bot: scegli tu il destinatario e confermi prima di inviare. Per altri dispositivi usa `/android` e `/desktop`.

**Dov’è il canale?** Le novità e le nuove versioni sono nel canale Telegram [@ProxyWorkbench](https://t.me/ProxyWorkbench). Non è il bot: il bot serve per configurare, il canale pubblica solo le novità. Tocca **Novità nel canale** nella prima schermata del bot (accanto a **Sito web**) oppure vicino a **Parlane a un amico** dopo **Funziona**. Nella Mini App apri **Aiuto** e cerca **Siamo online**. Il comando `/links` mostra il canale, il [sito web](https://proxyworkbench.com/), GitHub, YouTube, TikTok e Instagram. Un link si apre solo quando lo tocchi.

## Usare il server di una persona che conosci

Il proprietario di un bot privato ti fornisce un invito monouso separato. In una chat privata scrivi `/start`, uno spazio e quel codice. Copia il link del server dalla risposta. In Karing scegli **Add Profile** e **Import From Clipboard**, oppure inquadra il codice QR dall’app su un altro schermo. Questo link contiene già la chiave: tienilo privato e non incollarlo su nessun sito web.

Il bot rimane attivo mentre il computer del proprietario è acceso, fino a otto ore. Invia `/stop` per rinunciare all’accesso: questo interrompe l’invio di altri server. Solo il proprietario del server può annullare una chiave che hai già ricevuto. Per avviare il tuo bot, vedi la [guida per il proprietario](../../packaging/community/telegram-bot.md).

## Privacy e aiuto

- I server gratuiti sono gestiti da sconosciuti che possono vedere quali siti apri. Evita password e operazioni bancarie tramite questi server.
- Questo bot funziona sui server di Telegram. Usa il numero della tua chat e la tua lingua per rispondere e mantiene un contatore delle richieste per un minuto. Dopo che tocchi **Funziona**, il menu della chat lo ricorda così non ti chiede di nuovo di mettere una stella. Il bot non conserva la cronologia delle chat.
- La Mini App carica lo script Telegram Web App da `telegram.org` e legge gli elenchi dei server da GitHub, che vede il tuo indirizzo IP. Cloudflare lo vede solo quando tocchi **Verifica**. I risultati restano solo nella memoria della finestra aperta. Il bot non chiede mai il tuo numero di telefono, la password o il codice di accesso.
- Se Telegram non si apre, usa [Safari](https://proxyworkbench.com/iphone.it.html) o la [guida al proxy gratuito per Telegram](free-telegram-proxy.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
