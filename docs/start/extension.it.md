---
layout: guide
lang: it
title: "Estensione per browser con un solo pulsante"
description: "Carica l’estensione in Chrome, Edge, Brave, Opera o Firefox per instradare solo questo browser tramite proxy gratuiti verificati, un tuo proxy o il gateway locale."
entrance: open
order: 3.5
---

# Estensione per browser con un solo pulsante

[English](extension.md)

L’estensione è pensata per un computer su cui non si può installare nulla. Cambia l’indirizzo solo per questo browser e non richiede i diritti di amministratore.

**Il pulsante che ti serve: Connetti**

## Scarica l’archivio

- Per Chrome, Edge, Brave e Opera: [proxy-workbench-extension-chrome.zip](https://davidvoitenko.github.io/proxy-workbench/assets/extension/proxy-workbench-extension-chrome.zip)
- Per Firefox 109 o versioni successive: [proxy-workbench-extension-firefox.zip](https://davidvoitenko.github.io/proxy-workbench/assets/extension/proxy-workbench-extension-firefox.zip)

Gli store dei browser non hanno ancora l’estensione, quindi devi caricarla a mano. Non servono Python né altri programmi. Se il download non parte, prendi gli stessi file [da GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## Installare in Chrome, Edge, Brave e Opera

1. Estrai l’archivio in una cartella che resterà al suo posto, per esempio nei tuoi documenti. Il browser legge l’estensione da lì, quindi non eliminare né spostare la cartella.
2. Apri la pagina delle estensioni: `chrome://extensions`, `edge://extensions`, `brave://extensions` o `opera://extensions`.
3. Attiva **Modalità sviluppatore**.
4. Fai clic su **Carica estensione non pacchettizzata** e seleziona la cartella che contiene `manifest.json`.
5. Fissa Proxy Workbench alla barra degli strumenti.

Una nuova versione non arriva da sola. Scarica di nuovo l’archivio, sostituisci i file nella stessa cartella e fai clic sulla freccia circolare nella scheda dell’estensione.

## Installare in Firefox

1. Estrai l’archivio in una cartella.
2. Apri `about:debugging#/runtime/this-firefox`.
3. Fai clic su **Carica componente aggiuntivo temporaneo…** e scegli `manifest.json` in quella cartella.

Firefox conserva un componente aggiuntivo caricato in questo modo solo finché non chiudi il browser. Dopo ogni avvio, carica di nuovo `manifest.json`. Sarà così finché l’estensione non sarà nello store.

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

Apri **Impostazioni** nel popup:

- **Tutti i siti** o **Solo siti nell’elenco** (con pulsanti rapidi per YouTube, Instagram, X, ChatGPT, Discord e Spotify, più un campo per i tuoi domini).
- **Escludi dal proxy**: domini come quelli delle banche, che devono collegarsi direttamente. `localhost` e gli intervalli IP privati si collegano sempre direttamente.

## Cosa sapere

- **Solo questo browser.** Non cambia la rete dell’intero computer e non è una VPN di sistema. Gli altri programmi si collegano direttamente.
- **Server di sconosciuti.** I proxy gratuiti appartengono a sconosciuti. Chi li gestisce vede quali siti apri. Non inserire password e non accedere alla banca tramite questi proxy.
- **Solo HTTPS.** Con un proxy gratuito passano solo gli indirizzi `https://` e `wss://`. Le pagine `http://` vengono bloccate invece di essere inviate senza cifratura.
- **WebRTC.** Durante la connessione, se il browser lo consente, l’estensione imposta `webRTCIPHandlingPolicy` su `disable_non_proxied_udp`. Se una regola del browser blocca questa impostazione, WebRTC può comunque mostrare il tuo indirizzo reale.
- **Etichette dei paesi.** Il file semplice `proxies.txt` non indica il paese per ogni riga. Se i metadati riportano solo il numero di proxy per paese, l’estensione lo dichiara.
- **Nessun dato raccolto.** Non viene raccolto né inviato nulla. Le impostazioni restano in questo browser.

## Se non ha funzionato

- **La modalità sviluppatore non può essere attivata.** Chi gestisce questo computer lo ha vietato e non è possibile caricare l’estensione.
- **Nessun proxy funzionante trovato.** L’estensione ha provato fino a 12 indirizzi e ha disattivato il proxy. Prova un altro paese, fai clic su **Aggiorna elenco** o riprova più tardi.
- **Impossibile caricare l’elenco dei proxy da GitHub o dai suoi mirror.** Questa rete blocca GitHub e i suoi mirror. Usa **Il mio proxy** o **Gateway locale**.
- **Un proxy ha smesso di funzionare durante l’uso.** Con i proxy gratuiti, l’estensione prova il candidato successivo e aggiorna il badge (`...` durante la ricerca, `ON` quando è connessa, `X` in caso di errore). Il tuo proxy e il gateway locale non passano mai a un server di sconosciuti.
- **La banca o un sito locale non funziona.** Aggiungi il dominio a **Escludi dal proxy** e fai clic su **Salva**.
- **Il tuo proxy con password non funziona.** Controlla nome utente e password e fai clic su **Consenti accesso al proxy**.
- **Serve una VPN per tutto il computer.** Usa l’app Proxy Workbench per computer: [Apri i siti bloccati con un pulsante](connect.it.md).

## Crealo da te

Gli archivi vengono creati dalla cartella [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser). Se vuoi crearli da te, prendi il codice sorgente ed esegui questo comando con Python 3.11 o versioni successive. Otterrai gli stessi file:

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Qualcosa non funziona? Chiedi a un’IA o [scrivi al progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
