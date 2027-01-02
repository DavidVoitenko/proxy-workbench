---
layout: guide
lang: it
title: "È sicuro?"
description: "Chi vede i siti che apri, cosa puoi fare con il server di uno sconosciuto e cosa no, e come comportarti se hai già inserito una password."
entrance: open
order: 4
---

# È sicuro?

[English](is-it-safe.md)

Il server di uno sconosciuto va bene per visitare siti e guardare video. Non usarlo per password, banca, lavoro o documenti.

I server e i proxy gratuiti sono gestiti da sconosciuti. Non li conosciamo e non possiamo garantire che siano affidabili. L’app prende i loro indirizzi da elenchi pubblici su internet. Non sappiamo perché qualcuno abbia aperto un server a tutti: potrebbe essere rimasto aperto per errore.

## Chi vede cosa

<!-- who-sees -->

| Metodo | Chi vede i siti che apri | Va bene per | Non usarlo per |
| --- | --- | --- | --- |
| **Server gratuito** | Il proprietario, uno sconosciuto. Vede anche il tuo indirizzo. | Siti e video senza accedere | Password, banca, lavoro, documenti, torrent |
| **Proxy gratuito** | Il proprietario, uno sconosciuto, che vede anche il tuo indirizzo. Anche il tuo operatore: il collegamento al proxy di solito non è cifrato. | Pagine pubbliche e vedere come appare un sito da un altro paese | Password, banca, lavoro, documenti, torrent |
| **Proxy o VPN a pagamento** | Il venditore, che vede anche il tuo indirizzo e di solito sa chi ha pagato. Se il proxy non cifra la connessione, anche il tuo operatore. | Tutto quello che affideresti al venditore | Banca e documenti, se non sei sicuro del venditore |
| [**Il tuo server**](own-server.it.md) | Il fornitore di hosting vede dove va il traffico del server e di solito sa chi paga. Non ci sono sconosciuti. | Account, posta e attività quotidiane. Una banca può rifiutare l’indirizzo del server. | Condividerlo con sconosciuti: quello che fanno sembrerà fatto da te |
| **Senza server** | Il tuo operatore, come sempre. | Tutto quello che fai su internet normalmente, banca compresa | Nascondere il tuo indirizzo: i siti lo vedono |

Anche una chiave pubblicata per tutti in una chat o in un canale è un server gratuito: lo gestisce uno sconosciuto. L’app non distingue una chiave così dalla tua e la considera tua.

Una chiave WARP gratuita è diversa: al posto del proprietario c’è Cloudflare, un’azienda che vede anche il tuo indirizzo.

Perché evitare i torrent? Chi condivide lo stesso file vede l’indirizzo del server e il proprietario riceve eventuali reclami. Inoltre, un programma torrent può ignorare la connessione e mostrare il tuo indirizzo.

## Cosa ti protegge

- **Cifratura dei siti: `https://`.** Il proprietario del server vede il nome del sito, ma non quello che leggi o scrivi. Una pagina che il browser indica come “Non sicuro” può essere letta e modificata. Se il browser segnala un problema con il certificato, chiudi la pagina.
- **Controllo dei certificati.** Prima di connettersi, l’app apre un sito autentico tramite il server e ne controlla il certificato. Non usa i server che lo sostituiscono.
- **Pagine senza cifratura.** L’app non lascia passare le normali pagine `http://` tramite i server e i proxy gratuiti che trova: il proprietario potrebbe leggerle e modificarle. Sul telefono puoi consentirle fino alla disconnessione: **Altro → Per chi se ne intende → Cosa è protetto ora**. Si aprono anche tramite una chiave che aggiungi tu.
- **Due server.** La connessione può passare da due server in fila. Il primo vede il tuo indirizzo ma non i siti; il secondo vede i siti ma non il tuo indirizzo. È più lento. Non serve se entrambi appartengono alla stessa persona o se il secondo è un proxy senza cifratura. C’è anche **Sigillata**, su computer in **Tutti i metodi e le impostazioni → Protezione: normale, sigillata o doppia** e su Android in **Altro → Protezione**: un server con Cloudflare WARP alle sue spalle, così il proprietario del server non vede i siti che visiti e Cloudflare non vede il tuo indirizzo. [Altre informazioni](../vpn/double-protection.md)

## Cosa non può fare l’app

- Scoprire chi gestisce un server gratuito e cosa registra. Il controllo dice che il server funziona, non che sia affidabile.
- Controllare ogni sito. Un server potrebbe falsificarne uno non verificato; in quel caso può avvisarti solo il browser.
- Controllare un proxy che hai copiato in un altro programma. Lì questi controlli non funzionano.
- Nasconderti da un sito a cui hai effettuato l’accesso.
- Proteggerti dai virus nei file o dai siti falsi.
- Nascondere al tuo operatore che usi una VPN.

## Se hai già inserito qualcosa passando da un server sconosciuto

1. Disconnettiti. Fai il resto con la normale connessione. Se il sito non si apre, usa un tuo server o una VPN di cui ti fidi.
2. Cambia la password su quel sito e su tutti gli altri dove usi la stessa.
3. Attiva l’accesso in due passaggi: password e codice.
4. Nelle impostazioni dell’account, disconnetti tutti gli altri dispositivi.
5. Hai inserito i dati della carta? Chiama la banca al numero stampato sulla carta.

Se l’indirizzo del sito era corretto e il browser non lo indicava come “Non sicuro” né mostrava avvisi, probabilmente nessuno ha visto la password. Vale comunque la pena cambiarla.

## Cosa dipende da te

- **La legge.** Le leggi su VPN e proxy cambiano da un paese all’altro. Informati su quelle del tuo: sei responsabile di come usi l’app ([Una VPN è legale dove vivi?](is-vpn-legal.it.md)).
- **Al lavoro.** L’uso commerciale e interno è consentito dalle nostre licenze; chiedi prima al tuo amministratore IT ([Posso usare Proxy Workbench al lavoro?](use-at-work.it.md)).
- **Nessun account e nessuna pubblicità.** L’app non richiede registrazione né documenti e non mostra pubblicità ([VPN senza registrazione, pubblicità o documenti](no-account-no-ads.it.md)).
- **I server degli altri.** Non usarli per attacchi, spam, intrusioni o download molto grandi. Li usano anche altre persone.
- **Nessuna garanzia.** L’app è gratuita e senza garanzia, come indicato nelle licenze: [per computer](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) e [per Android](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Questa pagina non è una consulenza legale. [Condizioni d’uso](../terms.md)

## Dove trovare queste informazioni nell’app

- **Sul computer:** **Internet → Tutti i metodi e le impostazioni → Quanto è sicuro?** Trovi lo stesso collegamento nella domanda prima dei server gratuiti e sotto l’elenco dei proxy.
- **Su un telefono Android:** **Altro → Aiuto → Quanto è sicuro?**

## Se usare una VPN sul telefono ti mette a rischio

Su Android, apri **Altro → Un’app che non attira l’attenzione**:

- **Nome e icona nella schermata Home.** Scegli Calcolatrice, Note, Meteo o Orologio per la schermata Home e Android TV. Le notifiche diventano neutre e restano nascoste nella schermata di blocco. Anche il pulsante nelle impostazioni rapide e il widget della schermata Home restano neutri, oppure puoi rimuoverli. Android continua a mostrare il nome reale nelle impostazioni Android, l’icona VPN nella barra di stato mentre sei connesso e la notifica di sistema richiesta da Android.
- **Blocco dell’app.** Richiedi l’impronta digitale, il riconoscimento facciale, il PIN o la sequenza del telefono per aprire l’app, subito oppure dopo 1 o 5 minuti in background. Le pagine non compaiono mai nell’elenco delle app recenti. La connessione, il pulsante nelle impostazioni rapide e i pulsanti delle notifiche continuano a funzionare, così puoi sempre disattivare la connessione.
- **Cancella tutto.** Dopo una conferma, elimina dal telefono tutte le connessioni, le impostazioni, gli elenchi e i rapporti salvati, poi chiude l’app come appena installata.

Non sai cosa ti serve? [Proxy, VPN, Tor o DNS](vpn-proxy-tor-dns.it.md). Vuoi liberarti di una VPN? [Disattivala o rimuovila](turn-off-vpn.it.md) e [annulla il pagamento](cancel-vpn-subscription.it.md).

Preferisci evitare del tutto gli sconosciuti? Scegli [un proxy o una VPN di cui ti fidi](i-have-a-key.it.md), oppure configura [un tuo server](own-server.it.md). La pagina [Privacy](../privacy.md) spiega quali indirizzi controlla l’app.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
