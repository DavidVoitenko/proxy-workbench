---
layout: guide
lang: it
title: "Un solo indirizzo per il mio programma"
description: "Scrivi un solo indirizzo nel tuo programma: a cambiare i proxy ci pensa l’app."
entrance: proxies
order: 14
---

# Un solo indirizzo per il mio programma

[English](one-address.md)

Non devi cambiare i proxy a mano. Scrivi un solo indirizzo nel tuo programma, una volta sola. Ogni nuova connessione passa dal proxy successivo che funziona, e l’app salta quelli che non rispondono.

Prima [trova dei proxy gratuiti](find-free-proxies.it.md) o [verifica il tuo elenco](check-my-list.it.md): all’app ne serve almeno uno che funziona.

> **Non impostare questo indirizzo nel browser che usi tutti i giorni.** I proxy gratuiti li gestiscono degli sconosciuti. Quando li usi, non aprire mai la posta, la banca o i servizi pubblici.

**Il pulsante che ti serve: Copia indirizzo**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Gateway rotante**. In alto vedi **Online** e un indirizzo, di solito `127.0.0.1:8899`.
2. C’è scritto **Offline**? Premi **Avvia il proxy rotante**.
3. Premi **Copia indirizzo**.
4. Apri le impostazioni proxy del tuo programma. Scegli il tipo **SOCKS5** o **HTTP**. Scrivi `127.0.0.1` come indirizzo e `8899` come porta, oppure quello che mostra l’app.
5. In quel programma apri una pagina qualsiasi che mostra l’indirizzo IP. Non deve comparire il tuo.

![La pagina Gateway rotante prima dell’avvio, con il pulsante Avvia il proxy rotante](../assets/screenshots/gateway-dark.png)

Lascia Proxy Workbench in funzione mentre il tuo programma lavora. Puoi chiudere la sua pagina nel browser. L’indirizzo è accessibile solo da questo computer.

## Se non ha funzionato

- **«Proxy nel pool» indica 0.** In questo momento non funziona nessun proxy. Ripeti la ricerca o la verifica.
- **Il programma non si connette per niente.** Confronta l’indirizzo e la porta con quelli che vedi nell’app. Prova l’altro tipo, HTTP o SOCKS5.
- **Alcuni siti si aprono e altri no.** Un proxy che apre un sito può essere bloccato da un altro. Verifica i proxy sul sito che ti serve.
- **Il tuo programma è uno script.** Ci sono esempi pronti per [diversi linguaggi](../clients-other-languages.md) (in inglese), oppure puoi [collegarlo all’API](api-mcp-n8n.it.md).
- **Vuoi rimettere tutto come prima.** Disattiva il proxy nelle impostazioni del tuo programma.

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
