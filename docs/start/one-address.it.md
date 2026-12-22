---
layout: guide
lang: it
title: "Un solo indirizzo per il mio programma"
description: "Inserisci un indirizzo nel programma: l’app cambia i proxy che ci sono dietro."
entrance: proxies
order: 22
---

# Un solo indirizzo per il mio programma

[English](one-address.md)

Non devi cambiare proxy a mano. Inserisci una volta sola un indirizzo nel programma. Ogni nuova connessione passa dal proxy funzionante successivo e l’app salta quelli che non vanno.

Prima [trova proxy gratuiti](find-free-proxies.it.md) o [verifica il tuo elenco](check-my-list.it.md): all’app ne serve almeno uno funzionante.

**Il pulsante che ti serve: Copia indirizzo**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Gateway rotante**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download). In alto vedrai **Online** e un indirizzo, di solito `127.0.0.1:8899`.
2. Vedi **Offline**? Premi **Avvia il proxy rotante**.
3. Premi **Copia indirizzo**.
4. Apri le impostazioni proxy del programma e scegli **SOCKS5** o **HTTP**.
5. Inserisci `127.0.0.1` come indirizzo e `8899` come porta, oppure i valori mostrati dall’app. Se il programma chiede nome utente e password, copiali dalla stessa pagina.
6. Nel programma apri una pagina qualsiasi che mostra il tuo indirizzo IP. Non dovrebbe essere il tuo.

![Pagina Gateway rotante prima dell’avvio, con il pulsante Avvia il proxy rotante](../assets/screenshots/gateway-dark.png)

Lascia Proxy Workbench in funzione mentre usi il programma. Puoi chiudere la pagina nel browser. L’indirizzo è accessibile solo da questo computer.

**Da sapere.** I proxy gratuiti sono gestiti da sconosciuti. Non impostare questo indirizzo nel browser che usi tutti i giorni e non aprire la posta o la banca tramite questo proxy.

## Quando ti serve di più

- **Un altro indirizzo quando un sito rifiuta la connessione o ogni pochi minuti.** Vedi [Cambia automaticamente l’uscita](../exit-rotation.md).
- **Lo stesso indirizzo per un po’.** Inserisci un nome di sessione nel campo del nome utente. Vedi [il manuale](../manual.en.md#gateway) (in inglese).
- **Una porta per ogni paese o attività.** Vedi [Porte per gruppi](../group-ports.md) (in inglese).
- **Aggiungere anche proxy tuoi o a pagamento.** Aggiungili in [I miei proxy](../personal.md) e attivali [nelle stesse impostazioni](../exit-rotation.md).

## Se non ha funzionato

- **«Proxy nel pool» indica 0.** Al momento non funziona nessun proxy. Ripeti la ricerca o la verifica.
- **Il programma non riesce proprio a connettersi.** Confronta l’indirizzo e la porta con quelli mostrati nell’app. Prova l’altro tipo, HTTP o SOCKS5.
- **Alcuni siti si aprono e altri no.** Un proxy che apre un sito potrebbe essere bloccato da un altro. Verifica i proxy sul sito che ti serve.
- **Il tuo programma è uno script.** Vedi gli esempi pronti per [diversi linguaggi](../clients-other-languages.md) (in inglese) o [collegalo all’API](api-mcp-n8n.it.md).
- **Vuoi tornare alla situazione di prima.** Disattiva il proxy nelle impostazioni del programma.
