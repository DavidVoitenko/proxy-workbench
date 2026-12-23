---
layout: guide
lang: it
title: "Apri i siti bloccati su un telefono Android"
description: "Installa un’app e premi un pulsante. Non servono un computer né un account."
entrance: open
order: 2
---

# Apri i siti bloccati su un telefono Android

[English](phone-android.md)

Sul telefono puoi usare l’app gratuita Workbench VPN. Non servono un computer né un account. È pensata per telefoni con Android 10 o successivo.

> **L’app è nuova.** È stata provata su un emulatore con Android 10 e 14 e ha funzionato su un telefono vero. Non è ancora stata provata su una rete con blocchi reali. Potrebbe non funzionare sul tuo telefono. Puoi eliminarla quando vuoi.

**Il pulsante che ti serve: Connetti**

## Cosa fare

1. Sul telefono apri la [pagina di download](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e tocca il file per Android. Il nome finisce con `.apk`. Scaricalo solo da lì, mai da una chat.
2. Apri il file scaricato. Android ti chiede se il browser può installare app. Dai il permesso e tocca **Installa**.
3. Apri **Workbench VPN** e tocca **Inizia**, poi **Connetti**.
4. L’app ti chiede dei server gratuiti. Tocca **Ho capito, connetti** oppure **Senza server di altri**.
5. Android avvisa che l’app può controllare il tuo traffico. Lo dice per ogni VPN. Accetta.
6. Quando vedi **Connesso**, apri il sito che prima non si apriva.
7. Togli il permesso dato al passaggio 2: nelle impostazioni del telefono cerca «app sconosciute», scegli il browser e disattivalo.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN sul telefono: Connesso, il paese e la velocità" width="260">

**Da sapere.** I server gratuiti appartengono a sconosciuti, che possono vedere quali siti apri. Per navigare e guardare video vanno bene; per password e banca è meglio non usarli. Se l’app usa un metodo senza server, il tuo provider internet continua a vedere quali siti apri.

## Cos’altro puoi fare con l’app

<p><img src="../assets/screenshots/open/android-countries.webp" alt="La pagina Paesi: Il più veloce e l’elenco, con barre che mostrano la velocità di risposta di ogni paese" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="La pagina Il mio proxy con il pulsante Verifica e connetti" width="260"></p>

- **Scegliere un altro paese.** Tocca **Paesi** in basso e scegli. All’inizio è selezionato **Il più veloce**.
- **Lasciare fuori la banca.** Tocca **Altro**, poi **App che usano la VPN** e disattiva la banca nell’elenco.
- **Il tuo proxy.** Tocca **Altro**, poi **Il mio proxy**. Incolla la riga del venditore e tocca **Verifica e connetti**. [Scopri di più](own-proxy.it.md).
- **ChatGPT e altri servizi di IA.** Tocca **Altro**, poi **AI services**. Scegli quelli che ti servono: l’app cerca un server che li accetti. [Scopri di più](ai-services.it.md)
- **Connetterti in automatico.** Tocca **Altro**, poi **Attiva automaticamente**.
- **Dare l’app a qualcuno vicino.** Tocca **Altro**, poi **Condividi l'app**. Il codice richiede internet sull’altro telefono. Senza internet usa **Condividi via Wi-Fi** o **Invia come file**.
- **Nascondere sempre il tuo indirizzo.** Tocca **Altro**, poi **Siti che usano la VPN** e attiva **Nascondi sempre il mio indirizzo**. I siti si apriranno solo tramite un server. Se Android chiude l’app da solo, vedranno di nuovo il tuo indirizzo. Per evitarlo, attiva **Blocca le connessioni senza VPN** nelle impostazioni VPN di Android.
- **Ricevere nuove versioni.** L’app si aggiorna da sola. A volte Android ti chiede di confermare. Trovi tutto in **Altro → Aggiornamento**.

L’app ti dà una connessione, non un elenco di proxy. Per trovare e copiare proxy, [usa un computer](find-free-proxies.it.md).

## Se non ha funzionato

- **Il telefono mostra un avviso sul file.** «Sviluppatore sconosciuto» è normale per un’app fuori dallo store. Se il telefono segnala un virus o dice che l’app è dannosa, fermati e non disattivare la protezione.
- **Il file non si installa.** Nelle impostazioni, in **Informazioni sul telefono**, controlla che ci sia Android 10 o successivo.
- **«Non è ancora riuscito a connettersi».** Tocca **Riprova**. Se c’è il pulsante **Scegli un’altra rete**, prova quello.
- **Un sito non si apre.** Tocca **Altro**, poi **Aiuto** e **Un sito non si apre?**. Scrivi il suo indirizzo.
- **È attiva un’altra VPN.** Android ne permette una sola. Disattiva l’altra.
- **Si aprono solo pochi siti, per esempio le banche.** Leggi [Si aprono solo i siti consentiti](allowed-sites-only.it.md).
- **L’app si comporta in modo strano.** [Segnalacelo](it-does-not-work.it.md#chiedere-aiuto). Così possiamo sistemarla anche per gli altri.

## Per chi se ne intende

- **Il tuo server.** Il campo in **Altro → Il mio proxy** accetta anche link come `vless://…`. [Il tuo server](i-have-a-key.it.md).
- **I server del computer.** Sul computer premi **Connetti un telefono**, scegli **Android** e inquadra il codice: porta all’app. Premi **L’app è installata**. Scansiona il codice successivo, con i tuoi server, direttamente nell’app: **Altro → Il mio proxy → Inquadra un codice QR**.

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
