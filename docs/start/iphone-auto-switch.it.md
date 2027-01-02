---
layout: guide
lang: it
title: "Una VPN su iPhone che cambia server da sola"
description: "Aggiungi un profilo una sola volta a un’app gratuita. Da quel momento l’app aggiorna l’elenco e passa automaticamente a un server disponibile."
entrance: open
order: 14.05
---

# Una VPN su iPhone che cambia server da sola

[English](iphone-auto-switch.md)

Un server gratuito può smettere di rispondere in qualsiasi momento. Con il nostro profilo l’app ha a disposizione fino a 48 server verificati. Li controlla e passa a uno che risponde. Il profilo si aggiorna da solo.

## Da un computer

Apri **Telefono e altri dispositivi → iPhone e Apple TV → VPN con cambio automatico del server**. Installa l’app gratuita sing-box su iPhone o iPad. La prima volta aprila e tocca **Install Network Extension**. Poi scegli **New Profile → Scan QR Code**. [Inquadra il codice su iPhone o iPad](phone-iphone.it.md), salva il profilo e, se vuoi, [trasferiscilo su Apple TV](apple-tv.it.md). Sul Mac, premi **Copia link** e incollalo in un profilo di tipo Remote. Dopo la configurazione puoi anche spegnere il computer.

## Come procedere

Apri la [pagina della VPN per iPhone](https://proxyworkbench.com/iphone.it.html) in Safari.

1. Tocca **Installa sing-box dall’App Store**. Se hai già l’app, passa al punto successivo.
2. Lascia selezionata l’opzione **Tutti i paesi** o tocca **Scegli un paese**. Tocca **Aggiungi a sing-box**, poi **Apri** e conferma l’importazione. In sing-box tocca **Import**, poi **Create**.
3. La prima volta tocca **Install Network Extension** in sing-box, poi **Consenti**, e inserisci il codice dell’iPhone. Seleziona il nuovo profilo e tocca ▶︎. Sulla pagina di configurazione tocca **Verifica VPN**.

Vuoi scegliere un paese per singoli siti o bloccare la pubblicità? Al punto 2 mantieni l’opzione **Tutti i paesi** e spunta la casella **Profilo con opzioni**. La casella è deselezionata per impostazione predefinita. La pagina controlla l’elenco su GitHub. Se il profilo non c’è, resta selezionato quello standard. Togli la spunta per tornare al profilo standard.

Puoi anche scegliere Karing, Hiddify o Clash Mi. Sul pulsante vedrai il nome dell’app. Il profilo con opzioni è disponibile per sing-box e Clash Mi.

## Cambiare le impostazioni senza cambiare profilo

In sing-box 1.14 apri **Groups**. In Clash Mi apri i gruppi di proxy. Il profilo standard al vecchio indirizzo resta invariato. Se usi il profilo con opzioni, l’app controlla altri server e scarica da GitHub un elenco di indirizzi pubblicitari tramite la VPN. Se l’elenco non è disponibile, il primo avvio può non riuscire.

- **Paese**. L’opzione iniziale è **Più veloce**. Ogni bandiera indica almeno due server in quel paese. L’app sceglie quale usare. Ora i nomi dei paesi sono nella lingua del profilo. Se dopo un aggiornamento vedi **Più veloce** al posto del vecchio codice, scegli il paese per nome. I gruppi di siti possono tornare a **Come gli altri**.
- **Siti**. Ci sono gruppi separati per YouTube, Instagram e Facebook, TikTok, X, Telegram, ChatGPT e altre IA, film e video, musica e giochi. Scegli un paese o torna a **Come gli altri**.
- **Pubblicità e tracciamento**. L’opzione iniziale è **Mostra**. Scegli **Blocca** per impedire le connessioni agli indirizzi dell’elenco. Gli annunci inseriti nei video possono ancora comparire.
- **Banche e negozi**. L’opzione iniziale è **Tramite VPN**. Se scegli **Diretto** qui o in un gruppo di siti, quei siti vedranno il tuo indirizzo IP. Gli elenchi comprendono solo i nomi di sito noti. Gli altri indirizzi e le app che si collegano tramite indirizzo IP continuano a usare la VPN.
- **Doppia protezione**. All’inizio è disattivata. Apri **Mode** nella schermata principale di sing-box o il gruppo **Doppia protezione** in Clash Mi. Quando la attivi, le nuove connessioni passano per due server in paesi diversi. La scelta del paese e le eccezioni per l’accesso diretto vengono sospese. In sing-box si sospende anche il blocco della pubblicità. Se non è disponibile una coppia di server, i siti restano in attesa. Cerchiamo di capire se i due server abbiano lo stesso proprietario, ma non possiamo stabilire con certezza a chi appartenga ciascuno.

Dopo aver cambiato modalità, chiudi le connessioni in corso e riapri il sito. Per ripristinare le impostazioni iniziali, disattiva la doppia protezione e scegli la prima voce di ogni gruppo. Per interrompere i controlli aggiuntivi e il download dell’elenco, torna al profilo standard.

## Attivare la VPN automaticamente

In sing-box apri **Settings** → **On Demand Rules** e scegli **Always On**. L’iPhone riattiva la VPN quando esce dallo stato di stop e quando cambi rete. Vedi [come avviare la VPN automaticamente](iphone-auto-vpn.it.md).

## Da sapere

- Se il server smette di rispondere mentre la VPN è attiva, i siti restano in attesa. Fanno eccezione quelli per cui hai scelto esplicitamente **Diretto**.
- La stampante e il televisore sulla tua rete Wi-Fi restano raggiungibili.
- I server sono gestiti da sconosciuti che vedono quali siti visiti. Quando usi questi server, non inserire password e non accedere al tuo conto bancario. Le app sono di altri sviluppatori.

## Se non funziona

- **Stesso paese?** Il server potrebbe trovarsi nel tuo paese. Controlla il profilo e l’interruttore della VPN in sing-box. Scegli un altro paese e tocca di nuovo **Verifica VPN**.
- **Sei offline?** Collegati al Wi-Fi o attiva la rete dati cellulare e tocca **Verifica VPN**.
- **L’elenco risale a più di un giorno fa?** Tocca **Aggiorna elenco** e aggiorna il profilo in sing-box.
- **Tocchi il pulsante e non si apre nulla.** Prima installa l’app, poi riprova.
- **La pagina non carica l’elenco.** In fondo alla pagina apri la sezione **Il pulsante non funziona?** e copia l’indirizzo del profilo nell’app.
- **Nell’app restano i vecchi server.** Apri il profilo in sing-box e attiva **Auto Update**.

Questi indirizzi valgono solo per il profilo standard con tutti i paesi. Per un singolo paese o per il profilo con opzioni, fai prima la tua scelta e poi copia il link dalla pagina di configurazione.

L’indirizzo del profilo per sing-box, Karing e Hiddify è `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`, per Clash Mi è `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

Vedi anche [VPN su iPhone senza computer](iphone-without-computer.it.md) · [app gratuite per iPhone](iphone-apps.it.md).

Per fermarla, disattiva la VPN in sing-box. Se si riconnette, disattiva **Connetti su richiesta** nelle impostazioni VPN.

[Aggiungi Proxy Workbench alla schermata Home](iphone-home-screen.it.md) · [Senza app né App Store](iphone-built-in-vpn.it.md) · [Telegram](iphone-telegram.it.md)

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
