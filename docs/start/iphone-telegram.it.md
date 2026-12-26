---
layout: guide
lang: it
title: "VPN gratuita su iPhone tramite Telegram Mini App"
description: "Come funziona la nostra pagina iPhone con un tocco in Safari e dentro Telegram, perché Safari si apre prima dell’app VPN e cosa fare se Telegram è bloccato."
entrance: open
order: 14.8
---

# VPN gratuita su iPhone tramite Telegram Mini App

[English](iphone-telegram.md)

Telegram non può attivare una VPN su iPhone da solo: Apple lo permette soltanto alle app installate. Una Telegram Mini App non può nemmeno aprire direttamente un’altra app, perché Telegram consente solo normali link `http` e `https`.

La nostra [pagina VPN per iPhone](https://proxyworkbench.com/iphone.it.html) funziona sia direttamente in Safari sia come Telegram Mini App, senza bisogno di un server o di un backend per il bot.

## Come connettersi

1. Apri la [pagina VPN per iPhone](https://proxyworkbench.com/iphone.it.html) (oppure aprila dal bot del progetto dentro Telegram quando sarà pubblicato).
2. Scegli **Karing**, **Hiddify** o **Happ** e installala dall’App Store se non la hai ancora.
3. Scegli un paese (evita il tuo) oppure lascia **All countries**.
4. Tocca **Add to Karing** (o l’app che hai scelto).
   - In **Safari**, il browser chiede subito di aprire l’app.
   - In **Telegram**, prima si apre Safari con un solo pulsante. Tocca **Open** lì, poi conferma nella finestra di avviso.
5. Conferma l’aggiunta dell’abbonamento nell’app e premi il pulsante per connetterti. La prima volta iPhone chiede di consentire la configurazione VPN: tocca **Consenti** e inserisci il tuo codice.

Per gli screenshot passo dopo passo e le soluzioni ai problemi di ogni app, vedi [VPN gratuita su iPhone senza computer](iphone-without-computer.it.md), la [tabella delle cinque app gratuite](iphone-apps.it.md) e la [guida per scegliere il metodo su iPhone](iphone.it.md).

## Sicurezza e privacy

- I server gratuiti sono gestiti da sconosciuti, che vedono quali siti apri. Non inserire password e non aprire la tua banca tramite loro.
- **Le app sono create da altre persone.** Controlla il nome dello sviluppatore nell’App Store (Supernova Nebula LLC per Karing, Holistic Resilience per Hiddify, Flyfrog LLC per Happ).
- **Non viene letto nulla da Telegram.** La nostra pagina non carica alcuno script esterno da `telegram.org`. Quando viene aperta dentro Telegram, rimuove subito dall’indirizzo i dati di avvio di Telegram (nome, ID dell’account e lingua), non li legge mai e non invia nulla al progetto. GitHub vede il tuo indirizzo IP quando carica la pagina e l’elenco server, come qualsiasi altro sito web.

## Telegram non si apre?

Una Mini App non può caricarsi quando Telegram stesso è bloccato. Apri la [pagina VPN per iPhone](https://proxyworkbench.com/iphone.it.html) direttamente in Safari, oppure vedi [Proxy gratuito funzionante per Telegram](free-telegram-proxy.it.md) per i proxy SOCKS5 gratuiti e il ponte locale su computer.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
