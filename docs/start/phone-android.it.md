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

**Il pulsante che ti serve: Connetti**

## Cosa fare

1. Sul telefono apri la [pagina di download](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e tocca il file Android, `.apk`. Scaricalo solo da lì, mai da una chat.
2. Apri il file. Android ti chiede se il browser può installare app. Dai il permesso e tocca **Installa**.
3. Apri **Workbench VPN**, tocca **Inizia**, poi **Connetti** e **Ho capito, connetti**. Per fare a meno dei server di altre persone, tocca **Senza server di altre persone**.
4. Android avvisa che l’app può controllare il tuo traffico. Lo dice per ogni app VPN, perché tutto il traffico passa da lì. Chi gestisce un server gratuito può vedere quali siti apri. Se per te va bene, acconsenti.
5. Quando vedi **Connesso**, apri il sito che prima non si apriva.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN sul telefono: Connesso, il paese e la velocità" width="260">

**Da sapere.** I server gratuiti appartengono a sconosciuti, che possono vedere quali siti apri. Per navigare e guardare video vanno bene; per password e banca è meglio non usarli. Se l’app usa un metodo senza server, il tuo provider internet continua a vedere quali siti apri.

## Cos’altro puoi fare con l’app

<p><img src="../assets/screenshots/open/android-countries.webp" alt="La pagina Paesi: Il più veloce e l’elenco, con barre che mostrano la velocità di risposta di ogni paese" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="La pagina Il mio server o proxy con il pulsante Verifica e connetti" width="260"></p>

- **Scegliere un altro paese.** Tocca **Paesi** in basso e scegli. All’inizio è selezionato **Il più veloce**. [Scopri di più](choose-country.it.md)
- **Questo server è valido?** Tocca **Velocità e indirizzo**, poi **Verifica**. [Significato delle parole](check-connection.it.md)
- **Cosa si apre con questo server.** Tocca **Velocità e indirizzo**, poi **Cosa si apre**. L’app verifica YouTube, Telegram, Instagram, i servizi di IA e altri. Tocca un servizio che non si è aperto per cercare un server che lo apra.
- **Reti in cui si aprono solo i siti consentiti.** Tocca **Altro**, poi **Reti chiuse**. Vedrai se ti trovi in una rete di questo tipo e se la riserva di server è pronta. [Scopri di più](allowed-sites-only.it.md)
- **Lasciare fuori la banca.** Tocca **Altro**, poi **App che usano la VPN** e disattiva la banca nell’elenco.
- **Giochi e chiamate.** Tocca **Altro**, poi **Giochi e chiamate**. Vedrai il tempo di risposta del server per giochi e chiamate, potrai cercare un server con meno ritardo e lasciare che solo un gioco scelto usi la VPN. Una VPN raramente riduce il ping; aiuta quando un gioco o i suoi server sono bloccati.
- **Il tuo proxy.** Tocca **Altro**, poi **Il mio server o proxy**. Incolla la riga del venditore e tocca **Verifica e connetti**. [Scopri di più](own-proxy.it.md).
- **ChatGPT e altri servizi di IA.** Tocca **Altro**, poi **Per i servizi di IA**. Scegli quelli che ti servono: l’app cerca un server che li accetti. [Scopri di più](ai-services.it.md)
- **Connetterti in automatico.** Tocca **Altro**, poi **Attiva automaticamente**.
- **Pausa e spegnimento automatico.** Mentre sei connesso, tocca **Pausa** per spegnere la VPN per 5 o 15 minuti oppure un’ora e riattivarla automaticamente. Puoi anche scegliere **Disattiva tra un’ora**.
- **Pulsanti nella notifica.** Mentre sei connesso, la notifica mostra **Disconnetti**, **Un altro server** e **Pausa** (15 minuti).
- **Widget nella schermata principale.** Aggiungi il pulsante 2×1 da **Altro → Attiva automaticamente → Aggiungi un pulsante alla schermata principale** per vedere lo stato e attivare o disattivare la VPN.
- **Paesi recenti.** Nella schermata principale, tocca una delle ultime tre bandiere per connetterti a quel Paese; tieni premuto per rimuoverla.
- **Dare l’app a qualcuno vicino.** Tocca **Altro**, poi **Condividi l'app**. Il codice richiede internet sull’altro telefono. Senza internet usa **Condividi via Wi-Fi** o **Invia come file**.
- **Nascondere sempre il tuo indirizzo.** Tocca **Altro**, poi **Quali siti usano la VPN** e attiva **Nascondi sempre il mio indirizzo**. I siti si apriranno solo tramite un server. Se Android chiude l’app da solo, vedranno di nuovo il tuo indirizzo. Per evitarlo, attiva **Blocca le connessioni senza VPN** nelle impostazioni VPN di Android.
- **Ricevere nuove versioni.** L’app si aggiorna da sola. A volte Android ti chiede di confermare. Trovi tutto in **Altro → Aggiornamento**.
- **Proxy gratuiti per un’altra app.** Tocca **Altro**, poi **Proxy gratuiti**. [Scopri di più](find-free-proxies.it.md#su-un-telefono-android)
- **La tua lingua.** L’app parla 24 lingue e segue quella del telefono. **Altro → Lingua** cambia solo la lingua dell’app.

**Dopo l’installazione.** Revoca il permesso del passaggio 2: nelle impostazioni del telefono cerca «app sconosciute», scegli il browser e disattivalo.

**Cosa può fare l’app.** Fotocamera: solo per leggere un codice, e Android chiede prima il permesso. Installare app: solo i propri aggiornamenti. Non chiede contatti, posizione, file o messaggi.

## Se non ha funzionato

- **Il telefono mostra un avviso sul file.** «Sviluppatore sconosciuto» è normale per un’app fuori dallo store. Se il telefono segnala un virus o dice che l’app è dannosa, fermati e non disattivare la protezione.
- **Il file non si installa.** Nelle impostazioni, in **Informazioni sul telefono**, controlla che ci sia Android 10 o successivo.
- **«Non è ancora riuscito a connettersi».** Tocca **Riprova**. Se c’è il pulsante **Scegli un’altra rete**, prova quello.
- **Un sito non si apre.** Tocca **Altro**, poi **Un sito non si apre?**. Scrivi il suo indirizzo.
- **È attiva un’altra VPN.** Android ne permette una sola. Disattiva l’altra.
- **Si aprono solo pochi siti, per esempio le banche.** Leggi [Si aprono solo i siti consentiti](allowed-sites-only.it.md).

## Per chi se ne intende

- **Cambio automatico dell’indirizzo.** In **Altro → Per chi se ne intende → Cambio automatico dell’indirizzo**, scegli ogni 10, 30 o 60 minuti. L’app cerca un altro server mentre sei connesso e passa a quello solo se funziona.
- **Il tuo server.** Il campo in **Altro → Il mio server o proxy** accetta anche link come `vless://…`. [Il tuo server](i-have-a-key.it.md).
- **I server del computer.** Sul computer premi **Tutti i metodi e le impostazioni**, poi **Connetti un telefono, una TV, una console o un router**, scegli **Android** e inquadra il codice: porta all’app. Premi **L’app è installata**. Scansiona il codice successivo, con i tuoi server, direttamente nell’app: **Altro → Il mio server o proxy → Inquadra un codice QR**.

Non ha funzionato? Chiedi a un’IA o scrivi all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
