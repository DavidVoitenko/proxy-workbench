---
layout: guide
lang: it
title: "Estensione per browser con un solo pulsante"
description: "Carica l’estensione in Chrome, Edge, Brave, Opera o Firefox per instradare solo questo browser tramite proxy gratuiti verificati, un tuo proxy o il gateway locale."
entrance: open
order: 12
---

# Estensione per browser con un solo pulsante

[English](extension.md)

L’estensione è pensata per un computer su cui non si può installare nulla. Cambia l’indirizzo solo per questo browser e non richiede i diritti di amministratore.

**Il pulsante che ti serve: Connetti**

## Scarica l’archivio

- Per Chrome, Edge, Brave e Opera: [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- Per Firefox 109 o versioni successive, incluso Firefox 115 ESR, scarica [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip).

Gli store dei browser non hanno ancora l’estensione, quindi devi caricarla a mano. Non servono Python né altri programmi. Se il download non parte, prendi gli stessi file [da GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## Installare in Chrome, Edge, Brave e Opera

1. Estrai l’archivio in una cartella che resterà al suo posto, per esempio nei tuoi documenti. Il browser legge l’estensione da lì, quindi non eliminare né spostare la cartella.
2. Apri la pagina delle estensioni: `chrome://extensions`, `edge://extensions`, `brave://extensions` o `opera://extensions`.
3. Attiva **Modalità sviluppatore**.
4. Fai clic su **Carica estensione non pacchettizzata** e seleziona la cartella che contiene `manifest.json`.
5. Fissa Proxy Workbench alla barra degli strumenti.

Una nuova versione non arriva da sola. Scarica di nuovo l’archivio, sostituisci i file nella stessa cartella e fai clic sulla freccia circolare nella scheda dell’estensione.

### Altri browser desktop

| Browser | Cosa serve |
| --- | --- |
| Edge | Archivio Chrome, modalità sviluppatore su `edge://extensions`. |
| Opera | Archivio Chrome, `opera://extensions`. Controlla l’accesso ai siti che ti servono. Gli strumenti VPN o proxy integrati possono bloccare il controllo del proxy. |
| Brave | Archivio Chrome, `brave://extensions`. Controlla quale estensione gestisce il proxy. |
| Yandex Browser | Prova l’archivio Chrome su `browser://extensions` se è disponibile il caricamento da una cartella. |
| Vivaldi | Archivio Chrome, `vivaldi://extensions`. |
| Safari | Nessuno dei due archivi è compatibile. Safari richiede una build separata con un altro modo di gestire la rete e la firma Apple. |

Le varianti di Chrome richiedono Manifest V3 e il permesso di gestire il proxy. L’accesso con password richiede Chrome 108 o un browser compatibile con `webRequestAuthProvider`. Mantieni attive le protezioni del browser e dell’amministratore se lo impediscono.

## Installare in Firefox

Lo stesso archivio supporta Firefox 115 ESR su Windows 7, 8 e 8.1 e sui Mac meno recenti. Firefox concede l’accesso a tutti i siti al momento dell’installazione, così l’estensione può instradare le richieste. Non devi attivare l’accesso sito per sito. Il proxy resta disattivato finché non fai clic su **Connetti**.

1. Estrai l’archivio in una cartella.
2. Apri `about:debugging#/runtime/this-firefox`.
3. Fai clic su **Carica componente aggiuntivo temporaneo…** e scegli `manifest.json` in quella cartella.

Firefox conserva un componente aggiuntivo caricato in questo modo solo finché non chiudi il browser. Dopo ogni avvio, carica di nuovo `manifest.json`. Sarà così finché l’estensione non sarà nello store.

Per aggiornare, disconnettiti, sostituisci i file nella stessa cartella e fai clic su **Ricarica** nella scheda dell’estensione in `about:debugging#/runtime/this-firefox`. Mantieni lo stesso profilo del browser e lascia installato il componente aggiuntivo per conservare impostazioni ed elenchi dei siti.

## Come usarla

1. Fai clic sull’icona dell’estensione e scegli una sorgente:
   - **Gratuiti verificati**: proxy HTTP e SOCKS5 verificati ogni tre ore da GitHub Actions per questo progetto, con mirror di riserva.
   - **Il mio proxy**: host, porta e, se necessario, nome utente e password. Per un proxy con accesso, fai clic su **Consenti accesso al proxy**.
   - **Gateway locale**: Proxy Workbench in esecuzione su questo computer (`127.0.0.1:8899` per impostazione predefinita).
2. Per i proxy gratuiti, scegli **Paese** (inizialmente **Il più veloce**) e fai clic su **Connetti**.
3. Prima di usare un proxy gratuito, l’estensione mostra un avviso. Leggilo e fai clic su **Capito, connetti**.
4. L’estensione verifica i candidati in ordine, fino a 12 indirizzi con un limite di 6 s ciascuno, e mostra l’avanzamento: **Verifica proxy 3 di 12**.
5. Quando il badge mostra **ON**, apri il sito. Quando hai finito, fai clic su **Disconnetti**.

## Quali siti passano dal proxy

**Tutti i siti** è l’opzione predefinita. Localhost, gli indirizzi privati e le voci in **Escludi dal proxy** passano direttamente. Le regole di dominio valgono anche per i sottodomini.

**Quando scegli un sito, un elenco o una scheda, il resto del traffico passa direttamente senza la protezione di questo proxy.** Immagini e video possono usare altri domini. Il controllo della connessione usa comunque il proxy. In Chrome questo include tutte le richieste HTTPS verso `www.gstatic.com`, perché il browser nasconde il percorso della pagina.

1. Apri una normale pagina web e fai clic sull’icona dell’estensione. Scegli **Solo questo sito** per instradare il dominio mostrato in tutte le schede. In Chrome, `activeTab` permette all’estensione di leggere l’indirizzo della pagina corrente quando apri il popup.
2. In Firefox, **Solo questa scheda** segue la navigazione in quella scheda. Le altre schede e le richieste senza ID scheda passano direttamente.
3. Controlla la scelta, fai clic su **Connetti** e ricarica la pagina. Fai clic di nuovo su una selezione prima di connetterti per annullarla. **Disconnetti** ripristina le impostazioni precedenti del browser. Anche chiudere una scheda selezionata disconnette il proxy.
4. Per un elenco salvato, apri **Impostazioni → Solo siti nell’elenco**. Scegli **Video**, **IA**, **Social** o i singoli servizi. Aggiungi i tuoi domini uno per riga e fai clic su **Salva**. Le modifiche valgono dalla connessione successiva. Per tornare alla normalità, scegli **Tutti i siti** e controlla le eccezioni.

## Scegliere un paese per un sito o una scheda

Sotto **Gratuiti verificati**, fai clic su **Aggiorna elenco**. Il menu **Paese** mostra i codici di due lettere accanto ai nomi. Il paese rispecchia l’ultimo controllo dell’elenco; il punto di uscita potrebbe essere cambiato nel frattempo.

1. Apri **Impostazioni → Paese per sito**. Inserisci un dominio, uno spazio e un codice paese. Usa una riga per dominio, fino a 20 domini.
2. Fai clic su **Salva**. Le regole valgono dalla connessione successiva e includono i sottodomini. Un sottodominio più specifico ha la precedenza. **Escludi dal proxy** ha la precedenza su entrambi.
3. In **Solo siti nell’elenco**, anche i domini con un paese usano il proxy. **Solo questo sito** e **Solo questa scheda** usano la scelta principale del paese. Per rimuovere una regola, elimina la sua riga e salva.
4. Chrome ed Edge applicano una regola di dominio a tutte le schede. In Firefox, connettiti in modalità **Tutti i siti**, apri una scheda e fai clic sull’icona dell’estensione. Scegli **Paese per questa scheda** e ricarica la pagina. Puoi usare paesi diversi per lo stesso sito in due schede.

In Firefox il badge mostra il codice paese scelto per la scheda. Le richieste con quell’ID scheda usano quel paese prima di qualsiasi regola del sito. Le eccezioni restano valide. Le richieste senza ID scheda seguono le regole generali. Scegli **Usa le impostazioni del sito e del browser** per annullare la modifica. Anche chiudere la scheda o disconnettersi azzera la scelta. Puoi impostare fino a 20 schede alla volta.

Il browser riceve fino a quattro indirizzi nello stesso paese per un sito o una scheda. Se falliscono, la pagina può smettere di caricarsi. Per quella regola l’estensione non passa a una connessione diretta né a un altro paese. Se una nuova scelta per la scheda non ha indirizzi, l’estensione segnala il problema e mantiene la scelta precedente.

## Usare il gateway desktop

Se il gateway HTTP è già in esecuzione in Proxy Workbench, scegli **Gateway locale**, controlla host e porta rispetto all’app desktop e fai clic su **Connetti** nell’estensione. L’estensione non cerca l’app né la avvia. Cambia il punto di uscita nelle impostazioni del gateway. Fai clic su **Disconnetti** per ripristinare le impostazioni del browser.

## Spostare le regole da SwitchyOmega o ZeroOmega

1. Nella vecchia estensione scegli «Import/Export -> Make backup». Tieni questo file privato.
2. In Proxy Workbench scegli **Impostazioni → Importa regole** e seleziona un file `.bak` (JSON schema 2) oppure un elenco AutoProxy in UTF-8 o Base64. I limiti sono 1 MiB, 256 profili e 4096 regole incluso l’elenco esistente.
3. Controlla la modalità proposta, i domini proxy e le eccezioni. Le voci saltate mostrano i numeri di riga o i numeri di profilo e regola, come `#2/3`. Sono supportati domini semplici, tra cui `*.example.org`, `||example.org^` ed eccezioni come `@@||example.org^`. I domini di profili diversi usano tutti l’unico proxy selezionato. Percorsi, schemi complessi, server, password, abbonamenti e script restano fuori dall’importazione.
4. Fai clic su **Aggiungi alla lista**, controlla i campi e fai clic su **Salva**. L’aggiunta di domini proxy seleziona **Solo siti nell’elenco**. Le voci esistenti restano al loro posto. **Annulla** nell’anteprima lascia tutto invariato. Dopo aver salvato, rimuovi le righe aggiunte e ripristina la vecchia modalità per annullare la modifica.

## Usare un proxy di Workbench in Omega

Fai prima un backup di Omega. Nell’app desktop controlla l’indirizzo e la porta del gateway HTTP attivo. In SwitchyOmega o ZeroOmega crea un profilo «Proxy», inserisci HTTP, `127.0.0.1` e quella porta, applica le modifiche e seleziona il profilo. Solo un’estensione deve gestire il proxy.

Per ZeroOmega puoi [scaricare un profilo gateway](../gateway/omega-profile.md#download-from-desktop) in «Gateway -> Developer tools -> ZeroOmega». Scegli di mantenere le impostazioni esistenti, controlla le modifiche e carica il nuovo file con «Import/Export -> Restore from file». Il ripristino sostituisce le impostazioni. Per tornare indietro, ripristina il backup originale e seleziona il profilo precedente.

## Password dei proxy in Chrome

Sotto **Il mio proxy**, seleziona HTTP e inserisci host, porta, nome utente e password. Fai clic su **Consenti accesso al proxy**. L’accesso a tutti i siti permette al browser di segnalare le richieste di accesso al proxy per qualsiasi destinazione. L’estensione risponde solo all’host e alla porta del proxy selezionati, una volta per richiesta. Controlla i dati se viene rifiutata. Chrome non supporta questo metodo di accesso per SOCKS5.

Il profilo del browser salva questi dati. Per tenere la password nell’app desktop, usa **Gateway locale** con una porta locale privata che non richiede password. Tieni quella porta chiusa agli altri dispositivi.

## Cosa vedono i siti

Apri **Cosa vedono i siti** per vedere fuso orario e lingue del browser. L’estensione non li modifica. **Verifica IP e WebRTC** contatta `api64.ipify.org`. Il servizio vede l’IP della richiesta partita dalla pagina dell’estensione. In modalità sito, elenco o scheda questa richiesta può passare direttamente, quindi la pagina scelta può mostrare un indirizzo diverso.

Il controllo WebRTC cerca gli indirizzi locali senza server esterni. Il browser può mostrare un nome `.local` o nascondere gli indirizzi. Un risultato vuoto non garantisce protezione. **Limita WebRTC durante la connessione** controlla l’impostazione del browser per tutte le schede. Deseleziona la casella per rimuovere la limitazione dell’estensione.

Firefox offre anche **Disattiva WebRTC durante la connessione. Le chiamate potrebbero interrompersi.** Questo vale per tutte le schede, comprese le eccezioni. All’inizio non è selezionata. Deselezionala o disconnettiti per ripristinare l’impostazione precedente. Chrome ed Edge permettono all’estensione di limitare il traffico WebRTC su UDP.

Se il browser non dispone di un controllo WebRTC, l’estensione sostituisce la casella con una breve spiegazione.

## Cosa sapere

- **Solo questo browser.** Non cambia la rete dell’intero computer e non è una VPN di sistema. Gli altri programmi si collegano direttamente.
- **Server di sconosciuti.** I proxy gratuiti appartengono a sconosciuti. Chi li gestisce vede quali siti apri. Non inserire password e non accedere alla banca tramite questi proxy.
- **Solo HTTPS.** Con un proxy gratuito passano solo gli indirizzi `https://` e `wss://`. Per i siti selezionati le pagine `http://` normali vengono bloccate.
- **WebRTC.** Con la casella selezionata, se il browser lo consente, l’estensione imposta `webRTCIPHandlingPolicy` su `disable_non_proxied_udp`. Se una regola del browser blocca questa impostazione, WebRTC può comunque mostrare il tuo indirizzo reale.
- **Etichette dei paesi.** I paesi arrivano da `proxies/countries.json` o dalle etichette dei singoli indirizzi. I soli totali per paese non bastano a identificare un proxy nel paese scelto.
- **Archiviazione locale.** Impostazioni e regole restano nel browser. Elenchi e controlli usano servizi esterni.

## Se non ha funzionato

- **La modalità sviluppatore non può essere attivata.** Chi gestisce questo computer lo ha vietato e non è possibile caricare l’estensione.
- **Nessun proxy funzionante trovato.** L’estensione ha provato fino a 12 indirizzi e ha disattivato il proxy. Prova un altro paese, fai clic su **Aggiorna elenco** o riprova più tardi.
- **Impossibile caricare l’elenco dei proxy da GitHub o dai suoi mirror.** Questa rete blocca GitHub e i suoi mirror. Usa **Il mio proxy** o **Gateway locale**.
- **Un proxy ha smesso di funzionare durante l’uso.** L’estensione cerca un proxy gratuito sostitutivo. Il badge mostra `...` durante la ricerca, `ON` quando è connessa e `X` se la connessione iniziale non riesce. Se nessun sostituto funziona, `STOP` indica che il traffico per il proxy principale è in pausa. L’estensione riprova ogni minuto. Le regole per paese e le eccezioni restano valide. Fai clic su **Disconnetti** per ripristinare le impostazioni del browser. Il tuo proxy e il gateway locale non passano mai a un server di sconosciuti.
- **La banca o un sito locale non funziona.** Aggiungi il dominio a **Escludi dal proxy** e fai clic su **Salva**.
- **Il tuo proxy con password non funziona.** Controlla nome utente e password e fai clic su **Consenti accesso al proxy**.
- **Serve una VPN per tutto il computer.** Usa l’app Proxy Workbench per computer: [Apri i siti bloccati con un pulsante](connect.it.md).

## Crealo da te

Gli archivi vengono creati dalla cartella [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser). Se vuoi crearli da te, prendi il codice sorgente ed esegui questo comando con Python 3.11 o versioni successive. Se nell’archivio mancano i nuovi pulsanti, compila dai sorgenti attuali.

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
