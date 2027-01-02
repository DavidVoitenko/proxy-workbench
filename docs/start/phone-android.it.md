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

Sul telefono puoi usare l’app gratuita Workbench VPN. Non servono un computer né un account. È pensata per telefoni e [tablet](tablet.it.md) con Android 8 o successivo.

**Il pulsante che ti serve: Connetti**

## Cosa fare

1. Sul telefono apri la [pagina di download](https://proxyworkbench.com/download.it.html) e tocca il file Android, `.apk`. Scaricalo solo da lì, mai da una chat. Il file principale (`ARM64`) va bene su quasi tutti i telefoni. Non si installa? Guarda [cosa fare](#does-not-install).
2. Apri il file. Android ti chiede se il browser può installare app. Dai il permesso e tocca **Installa**.
3. Apri **Workbench VPN**, tocca **Inizia**, poi **Connetti**. L’app ti avvisa dei server di altre persone: tocca **Ho capito, connetti**. Se non vuoi che i tuoi siti passino da loro, tocca invece **Senza server di altre persone**.
4. Android avvisa che l’app può controllare il tuo traffico. Lo dice per ogni app VPN, perché tutto il traffico passa da lì. Chi gestisce un server gratuito può vedere quali siti apri. Se per te va bene, acconsenti.
5. Quando vedi **Connesso**, apri il sito che prima non si apriva.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN sul telefono: Connesso, il paese e la velocità" width="260">

**Da sapere.** I server gratuiti appartengono a sconosciuti, che possono vedere quali siti apri. Per navigare e guardare video vanno bene; per password e banca è meglio non usarli. Se l’app usa un metodo senza server, il tuo provider internet continua a vedere quali siti apri.

## Cos’altro puoi fare con l’app

<p><img src="../assets/screenshots/open/android-countries.webp" alt="La pagina Paesi: Il più veloce e l’elenco, con barre che mostrano la velocità di risposta di ogni paese" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="La pagina Il mio server o proxy con il pulsante Verifica e connetti" width="260"></p>

- **Un altro paese.** Tocca **Paesi** in basso e scegli. All’inizio è selezionato **Il più veloce**. [Scopri di più](choose-country.it.md)
- **A cosa serve.** Tocca **Per tutto** sotto il paese nella schermata principale e scegli **Tutto**, **Video** (prima i server più veloci), **Chiamate** (voce stabile), **Giochi** (risposta più rapida) o **IA** (i servizi indicati in **Per i servizi di IA**). L’app confronta diversi server. Con la rete mobile, il controllo della velocità per i video usa al massimo 1 MB per server e aspetta un tuo tocco. La tua scelta resta attiva quando l’app cambia server. Se nessun server è adatto, si connette come al solito e te lo comunica.
- **Questo server è valido?** Tocca **Altro → Velocità e indirizzo**, poi **Verifica**. [Significato delle parole](check-connection.it.md)
- **Cosa si apre con questo server.** Tocca **Altro**, poi **Cosa si apre**. L’app verifica YouTube, Telegram, Instagram, i servizi di IA e altri. Tocca un servizio che non si è aperto per cercare un server che lo apra.
- **Protezione.** Tocca **Altro**, poi **Protezione**. Scegli **Standard** (un server), **Sigillata** (un server con Cloudflare WARP dietro, così chi gestisce il server non vede i siti e Cloudflare non vede il tuo indirizzo) oppure **Doppia** (due server in due paesi). [Scopri di più](../vpn/double-protection.md)
- **Reti in cui si aprono solo i siti consentiti.** Tocca **Altro**, poi **Reti chiuse**. Vedrai se ti trovi in una rete di questo tipo e se la riserva di server è pronta. [Scopri di più](allowed-sites-only.it.md)
- **Condividere la VPN con una TV o una console.** Mentre sei connesso tramite un server, tocca **Condividi la VPN con una TV** nella schermata principale (oppure **Altro**, poi **Condividi la VPN**) per condividere via Wi-Fi o hotspot la VPN del telefono con una PlayStation, Switch, portatile, tablet o TV con un menu proxy. [Perché un normale hotspot aggira la VPN](android-hotspot-vpn.it.md) · [Scopri di più](tv-console-router.it.md)
- **Lasciare fuori la banca.** Tocca **Altro**, poi **App che usano la VPN** e disattiva la banca nell’elenco. Lì trovi tutte le app del telefono e la ricerca le individua per nome.
- **Android Auto, messaggi, chiamate Wi-Fi e pagamenti.** Con la VPN attiva spesso smettono di funzionare. Dopo la connessione, la schermata principale chiede una volta se lasciarli fuori dalla VPN: tocca **Lascia fuori dalla VPN**. Con **Solo quelli bloccati** escono dalla VPN da soli. [Cosa esattamente e quando](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **Giochi e chiamate.** Tocca **Altro**, poi **Giochi e chiamate**. Vedrai il tempo di risposta del server e i pacchetti persi per giochi e chiamate, potrai cercare un server con meno ritardo e meno perdite e lasciare che solo un gioco scelto usi la VPN. Una VPN raramente riduce il ping; aiuta quando un gioco o i suoi server sono bloccati.
- **Il tuo proxy.** Tocca **Altro**, poi **Il mio server o proxy**. Incolla la riga del venditore e tocca **Verifica e connetti**. [Scopri di più](own-proxy.it.md)
- **ChatGPT e altri servizi di IA.** Tocca **Altro**, poi **Per i servizi di IA**. Scegli quelli che ti servono: l’app cerca un server che li accetti. [Scopri di più](ai-services.it.md)
- **Connessione automatica.** Tocca **Altro**, poi **Attiva automaticamente**. La pagina mostra i tre passaggi nelle impostazioni di Android.
- **Attivare la VPN su una rete Wi-Fi sconosciuta.** In **Altro → Attiva automaticamente → Attiva su una rete Wi-Fi sconosciuta** (disattivato per impostazione predefinita), la VPN si connette da sola su ogni rete Wi-Fi che non hai contrassegnato con **Questa è casa**, usando l’ultimo paese, la protezione e i siti scelti. Le reti mobili hanno un interruttore a parte. Le reti vengono riconosciute senza il permesso di accedere alla posizione né ai nomi Wi-Fi, quindi se cambi router tocca di nuovo **Questa è casa**. Se disattivi la VPN manualmente, resta spenta finché non cambia la rete; una rete Wi-Fi con una pagina di accesso aspetta che tu acceda. Quando l’app è chiusa, la VPN sempre attiva di Android è più affidabile; senza restrizioni per la batteria può anche avviarsi in background e, se Android lo impedisce, appare una notifica con un solo pulsante **Connetti**.
- **Pausa e spegnimento automatico.** Mentre sei connesso, tocca **Pausa** per spegnere la VPN per 5 o 15 minuti oppure un’ora e riattivarla automaticamente. Puoi anche scegliere **Disattiva tra un’ora**.
- **Pulsanti nella notifica.** Mentre sei connesso, la notifica mostra **Disconnetti**, **Un altro server** e **Pausa** (15 minuti). Su un telefono bloccato, **Disconnetti** e **Pausa** richiedono il PIN o l’impronta digitale (Android 12 e successivi).
- **Widget nella schermata Home.** Aggiungi il pulsante 2×1 da **Altro → Attiva automaticamente → Aggiungi un pulsante alla schermata principale** per vedere lo stato e attivare o disattivare la VPN.
- **Paesi recenti.** Nella schermata principale, tocca una delle ultime tre bandiere per connetterti a quel paese; tieni premuto per rimuoverle.
- **Dare l’app a qualcuno vicino.** Tocca **Altro**, poi **Condividi l’app**. Il codice richiede internet sull’altro telefono. Senza internet, tocca **GitHub non si apre?** nella stessa pagina, poi **Condividi via Wi-Fi** o **Invia come file**.
- **Passare a un altro telefono.** Tocca **Altro**, poi **Passa a un altro telefono** (oppure **Ho già questa app** nella prima pagina dopo una nuova installazione). Vedi sotto.
- **Nascondere sempre il tuo indirizzo.** Tocca **Altro → Per chi se ne intende → Quali siti usano la VPN** e attiva **Nascondi sempre il mio indirizzo**. I siti si apriranno solo tramite un server. Se Android chiude l’app da solo, vedranno di nuovo il tuo indirizzo. Per evitarlo, attiva **Blocca le connessioni senza VPN** nelle impostazioni VPN di Android.
- **Va tutto bene?** Tocca **Altro → Aiuto → Va tutto bene?** per controllare il telefono, la rete e l’app con un solo tocco e copiare un rapporto senza dati personali. [Scopri di più](it-does-not-work.it.md#va-tutto-bene)
- **Ricevere nuove versioni.** L’app si aggiorna da sola. A volte Android ti chiede di confermare. Trovi tutto in **Altro → Per chi se ne intende → Aggiornamento** (e in **Altro → Aggiornamento** quando un aggiornamento è pronto).
- **Proxy gratuiti per un’altra app.** Tocca **Altro**, poi **Proxy gratuiti**. [Scopri di più](find-free-proxies.it.md#su-un-telefono-android)
- **Un’app che non attira l’attenzione.** In **Altro → Un’app che non attira l’attenzione** puoi scegliere un’icona e un nome neutri nella schermata Home (Calcolatrice, Note, Meteo o Orologio), attivare il blocco con PIN, sequenza, impronta o volto del telefono, oppure toccare **Cancella tutto** per eliminare i dati salvati e chiudere l’app. Android mantiene comunque il nome reale nelle impostazioni, l’icona VPN nella barra di stato mentre sei connesso e la notifica di sistema richiesta da Android.
- **La tua lingua.** L’app è disponibile in 24 lingue e segue quella del telefono. **Altro → Lingua e tema** cambia solo la lingua dell’app.

**Dopo l’installazione.** Revoca il permesso del passaggio 2: nelle impostazioni del telefono cerca «app sconosciute», scegli il browser e disattivalo.

**Cosa può fare l’app.** Fotocamera: solo per leggere un codice, e Android chiede prima il permesso. Blocco del telefono: solo quando attivi il blocco dell’app. Installare app: solo i propri aggiornamenti. Non chiede contatti, posizione, file o messaggi.

Apri **Altro → Telefono → Impostazioni telefono**. Qui puoi disattivare ogni opzione.

- **Vista semplice** lascia un solo pulsante grande. Tocca **Tutte le funzioni** per tornare.
- **Ricorda un server per ogni rete** prova prima l’ultimo server funzionante. Disattivandola cancelli le scelte salvate.
- Sotto **In viaggio**, controlla l’elenco prima di consentire **Mappe e musica fuori dalla VPN**. Queste app vedono il tuo IP. Lascia l’interruttore spento per mantenere le regole abituali. La protezione più forte ha la precedenza.
- **Risparmia dati mobili** rimanda gli aggiornamenti automatici al Wi-Fi. Tocca **Aggiorna elenchi server ora** per controllare subito.
- Per Tasker, autorizza prima l’accesso VPN in Android, poi attiva **Consenti a Tasker di controllare la VPN** e copia il codice prima di lasciare la schermata. Disattiva l’opzione per revocare l’accesso.

## Passare a un altro telefono

Con un solo passaggio trasferisci i tuoi server con i relativi nomi, il paese scelto e il livello di protezione, i server preferiti e nascosti, le regole per app e siti, la rotazione, la lingua e il tema. Gli elenchi pubblici, i risultati delle verifiche, i registri e le registrazioni dei dispositivi, compresa Cloudflare, restano sul vecchio telefono.

1. Sul vecchio telefono apri **Altro → Passa a un altro telefono** (anche in **Altro → Aiuto**), tocca **Invia da questo telefono** e scegli **Codice sullo schermo**, **File** oppure **Tramite Wi-Fi senza internet**. L’app genera una frase monouso e la mostra una sola volta.
2. Sul nuovo telefono tocca **Ho già questa app** nella prima pagina (oppure apri **Altro → Passa a un altro telefono → Trasferisci su questo telefono**), poi inquadra il codice o apri il file e inserisci la frase.
3. Leggi cosa verrà trasferito, poi scegli **Sostituisci tutto su questo telefono** oppure **Aggiungi a ciò che c’è**. Dopo il trasferimento non si connette nulla da solo.

Non inviare mai il file insieme alla frase. Una versione precedente dell’app sul telefono rifiuta senza problemi i codici di trasferimento più recenti. Lo stesso file `.pwopen` si può aprire anche nel programma per computer: importa i tuoi server e ignora le impostazioni del telefono senza segnalare errori.

<a id="does-not-install"></a>

## Il file non si installa

Guarda cosa scrive il telefono.

- **«Errore durante l'analisi del pacchetto».** Il più delle volte il telefono è troppo vecchio. Apri **Impostazioni**, poi **Informazioni sul telefono**: serve Android 8 o successivo. Su una versione più vecchia l’app non funziona, ma il telefono può [passare da un computer](tv-console-router.it.md). Se la versione di Android va bene, il file non si è scaricato del tutto: eliminalo e scaricalo di nuovo.
- **«App non installata poiché non compatibile con il tuo telefono».** È il file sbagliato. Nella [pagina di download](https://proxyworkbench.com/download.it.html#android) tocca il pulsante grande: quel file va bene su quasi tutti i telefoni. Se non si installa neanche quello, e il telefono è vecchio o è un TV box, apri gli altri file sotto il pulsante e prendi `ARMv7`. Per un Chromebook o un emulatore serve `x86-64`.
- **«App non installata poiché il pacchetto è in conflitto con un pacchetto esistente».** Sul telefono c’è già un’app Workbench VPN presa altrove. Disinstallala e installa il file dalla nostra pagina.
- **Un telefono Samsung non ti lascia installare o aggiornare.** C’è di mezzo la protezione Auto Blocker. Apri **Impostazioni**, poi **Sicurezza e privacy**, poi **Auto Blocker**. Disattivala, installa l’app e riattivala.
- **Il telefono dice che questa origine non può installare app.** Tocca **Impostazioni** in quel messaggio e permetti al browser di installare. Poi togli di nuovo il permesso.
- **Il telefono ti fa aspettare o blocca un’app fuori dallo store.** Puoi [installare sul telefono via cavo](#by-cable) da Proxy Workbench su un computer tramite USB.
- **Spazio esaurito.** Libera almeno 200 MB.

Non ha aiutato niente? [Scrivici](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose): modello del telefono, versione di Android e parole sullo schermo.

<a id="by-cable"></a>

## Installa sul telefono via cavo

Google ha introdotto [Android Developer Verification](https://developer.android.com/developer-verification) (avvio iniziale nel 2026 in alcuni paesi, estensione globale nel 2027). Quando Android chiede di verificare un file `.apk` scaricato fuori da Google Play, hai due scelte:

1. Se Android offre la procedura avanzata per le app non verificate, completa la configurazione unica nelle Opzioni sviluppatore (incluso il periodo di attesa) e installa il file `.apk` dalla nostra pagina di download. Controlla sempre lo SHA-256 lì indicato e non disattivare gli avvisi sui malware.
2. Per installare tramite cavo USB da un computer senza quel periodo di attesa, segui i passaggi qui sotto. Google mantiene disponibile come prima l’installazione USB tramite `adb`.

In Proxy Workbench sul computer, apri **Tutti i metodi e le impostazioni → Connetti un telefono, una TV, una console o un router → Telefono Android**, poi premi **Installa sul telefono via cavo**. La scheda controlla il telefono e mostra a che punto sei.

1. **Collega il telefono con il cavo.** Usa un cavo USB che trasporta dati, non solo corrente.
2. **Attiva il debug USB.**
   - **Android:** **Impostazioni → Informazioni sul telefono** → tocca 7 volte **Numero build** → torna a **Impostazioni → Sistema → Opzioni sviluppatore** → attiva **Debug USB**.
   - **Samsung:** **Impostazioni → Informazioni sul telefono → Informazioni software** → tocca 7 volte **Numero build**, poi **Opzioni sviluppatore → Debug USB** (se Samsung blocca l’installazione, disattiva **Auto Blocker** in **Sicurezza e privacy**).
   - **Xiaomi:** **Impostazioni → Informazioni sul telefono** → tocca 7 volte **Versione SO**, poi **Impostazioni aggiuntive → Opzioni sviluppatore** → attiva **Debug USB** e **Installa tramite USB**.
3. **Consenti questo computer sul telefono.** Sblocca lo schermo e tocca **Consenti** quando il telefono chiede del debug USB.
4. **Premi Installa.** Il programma chiede al telefono il tipo di processore, scarica l’APK di rilascio adatto solo dopo che premi il pulsante e controlla sia lo SHA-256 sia il certificato di firma del progetto.

Se il computer non ha Android Platform Tools (`adb`), la scheda mostra il link ufficiale di Google ([developer.android.com/tools/releases/platform-tools](https://developer.android.com/tools/releases/platform-tools)). Scarica lo ZIP, estrailo nella cartella **Download** così che `platform-tools` si trovi al suo interno e premi **Ricontrolla** (oppure metti `platform-tools` nella cartella standard dell’SDK Android: `%USERPROFILE%\AppData\Local\Android\Sdk\` su Windows, `~/Library/Android/sdk/` su macOS, `~/Android/Sdk/` su Linux). Il programma non scarica mai `adb` di nascosto.

Il telefono deve avere Android 8 o successivo. Se è già installata la stessa versione o una più recente, la scheda te lo indica. Una copia firmata da altri non viene mai rimossa automaticamente. Dopo aver installato e aperto l’app sul telefono, disattiva di nuovo il **Debug USB** nelle **Opzioni sviluppatore**.

## Se non ha funzionato

- **Il telefono mostra un avviso sul file.** «Sviluppatore sconosciuto» è normale per un’app fuori dallo store. Se il telefono segnala un virus o dice che l’app è dannosa, fermati e non disattivare la protezione.
- **«Connessione non riuscita».** Tocca **Riprova**. Se c’è il pulsante **Scegli un’altra rete**, prova quello.
- **Un sito non si apre.** Tocca **Altro**, poi **Un sito non si apre?**. Scrivi il suo indirizzo.
- **È attiva un’altra VPN.** Android ne permette una sola. Disattiva l’altra.
- **Android Auto non si avvia, oppure non arrivano le chat RCS e le chiamate Wi-Fi.** Tocca **Altro**, poi **App che usano la VPN**, e disattiva **Android Auto** o **SMS, chat RCS e chiamate Wi-Fi** sopra l’elenco. [Scopri di più](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **PayPal, eBay o una banca chiedono altre conferme o bloccano l’account.** Non accedere tramite un server gratuito. Attiva [**Banche, pagamenti e account venditore**](../phone/phone-extras.md#banks-payments-and-seller-accounts), e questi siti passeranno fuori dalla VPN.
- **Un’app non compare nell’elenco.** Attiva **Mostra app di sistema** sopra l’elenco oppure scrivi il nome. [Scopri di più](../phone/phone-extras.md#an-app-is-not-in-the-list)
- **Si aprono solo pochi siti, per esempio le banche.** Leggi [Si aprono solo i siti consentiti](allowed-sites-only.it.md).

## Per chi se ne intende

- **Cambio automatico dell’indirizzo.** In **Altro → Per chi se ne intende → Cambia indirizzo automaticamente**, scegli ogni 10, 30 o 60 minuti. L’app cerca un altro server mentre sei connesso e passa a quello solo se funziona.
- **Il tuo server.** Il campo in **Altro → Il mio server o proxy** accetta anche link come `vless://…`. [Il tuo server](i-have-a-key.it.md)
- **I server del computer.** Sul computer premi **Tutti i metodi e le impostazioni**, poi **Connetti un telefono, una TV, una console o un router**, scegli **Android** e inquadra il codice: porta all’app. Premi **L’app è installata**. Scansiona il codice successivo, con i tuoi server, direttamente nell’app: **Altro → Il mio server o proxy → Inquadra un codice QR**.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
