---
layout: guide
lang: it
title: "Non funziona: cosa fare"
description: "Trova il messaggio che ti mostra l’app e scopri cosa premere."
entrance: both
order: 16
---

# Non funziona: cosa fare

[English](it-does-not-work.md)

Comincia dalla riga grande in alto in **Internet aperto**. Dice cosa sta succedendo. A sinistra non c’è **Internet aperto**? Quella sezione esiste solo nelle versioni successive alla 3.3.3. Il numero della tua è in fondo alla pagina dell’app.

**Il pulsante che ti serve: Verifica tutte**

## Cosa dice la riga

| Cosa vedi | Cosa fare |
| --- | --- |
| **Non connesso** | Premi il grande pulsante verde. |
| **Connessione in corso…** da diversi minuti | Premi il pulsante grande per interrompere. Poi segui i passaggi qui sotto. |
| **Connesso. Puoi aprire i siti** | Ricarica la pagina del sito. Non si apre ancora? Vai al passaggio 3. |
| **Connessione persa. Nuovo tentativo…** | Aspetta un minuto. L’app sta scegliendo un’altra chiave. |
| **Internet in pausa** | Le chiavi non rispondono e c’è la spunta su **Resta offline se la connessione cade**. Premi **Disconnetti** per riavere internet. Da quel momento funziona senza chiave: il tuo provider vede di nuovo quali siti apri. |
| **Impossibile leggere lo stato** | Riavvia l’app: trova la sua icona vicino all’orologio (su Mac, in cima allo schermo), scegli **Esci** (Quit) e apri di nuovo l’app. |

## Cosa fare

1. Premi **Chiavi e impostazioni**, poi **Le mie chiavi** e **Verifica tutte**. Accanto a una chiave che funziona compare un numero, per esempio **84 ms**.
2. Per tutte c’è scritto **Non funziona**? Chiedi una nuova chiave o scegli [un modo senza chiave](no-key.it.md).
3. Premi **Perché questo sito non si apre?**, scrivi l’indirizzo e premi **Scopri**. Vedi il motivo e un pulsante che può aiutare.

<!-- screenshot: ../assets/screenshots/open/keys-checked.it.png | alt: L’elenco delle chiavi dopo una verifica, con i tempi e la scritta Non funziona -->

## Internet è sparito del tutto

Fotografa adesso questa parte: senza internet non puoi aprirla.

1. Avvia Proxy Workbench. Se vedi **Ripristina le impostazioni**, premi quel pulsante. Se non c’è, premi **Disconnetti**.
2. L’app non parte? Disattiva il proxy a mano.
   - **Windows:** apri **Impostazioni → Rete e Internet → Proxy**. Sotto **Configurazione manuale del proxy**, disattiva **Usa un server proxy**. Su Windows 11 premi prima il pulsante lì accanto e alla fine **Salva**.
   - **Mac:** apri **Impostazioni di Sistema → Rete**, scegli la tua connessione, poi **Dettagli → Proxy**. Disattiva **Proxy web (HTTP)** e **Proxy web sicuro (HTTPS)** e premi **OK**.

## Se non ha funzionato

- **Il sistema non ti lascia aprire l’app.** Leggi [come aprirla in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download) (in inglese).
- **I proxy sono troppo pochi.** Leggi [Trovare proxy gratuiti che funzionano](find-free-proxies.it.md).
- **Vuoi chiedere aiuto a qualcuno.** Attiva **Modalità avanzata**, apri **Come funziona** e premi **Segnala un problema**. Descrivi cosa hai fatto, premi **Copia il rapporto** e pubblicalo nelle [discussioni del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions). Ti serve un account GitHub gratuito, e quel sito è in inglese. Puoi scrivere in inglese o in russo. Lo possono leggere tutti, quindi non pubblicare mai le tue chiavi, le password o gli indirizzi dei server.

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
