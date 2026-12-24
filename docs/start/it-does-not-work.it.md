---
layout: guide
lang: it
title: "Non funziona: cosa fare"
description: "Trova il messaggio che mostra l’app e scopri cosa premere."
entrance: both
order: 30
---

# Non funziona: cosa fare

[English](it-does-not-work.md)

Sul computer, a sinistra scegli **Internet** e guarda la riga grande: spiega cosa sta succedendo. Su un telefono Android, inizia da [Va tutto bene](#va-tutto-bene). A sinistra non c’è **Internet**? Scarica la versione 4.0.0 o una successiva dalla [pagina di download](https://davidvoitenko.github.io/proxy-workbench/download.it.html).

**Il pulsante che ti serve: Riprova**

## Cosa dice la riga

| Cosa vedi | Cosa fare |
| --- | --- |
| **Non connesso** | Premi il grande pulsante rotondo. |
| **Ricerca del server** da più di tre minuti | Premi il pulsante per fermare la ricerca, poi premilo di nuovo. |
| **Sei connesso** oppure **Attivo, senza server**, ma un sito non si apre | Ricarica la pagina. Non si apre ancora? Premi **Tutti i metodi e le impostazioni**, poi **Capire perché un sito non si apre**, e [scrivi il suo indirizzo](site-does-not-open.it.md). |
| **Connessione debole** | Aspetta un minuto. L’app sta scegliendo un altro server. |
| **Non ancora** | Premi **Riprova**, poi prova un’altra rete Wi-Fi o l’hotspot di un telefono. |
| **Nessuna connessione** | Controlla il Wi-Fi o il cavo. Senza internet l’app non può aiutarti. |

## Il tuo proxy non risponde

1. Premi **Tutti i metodi e le impostazioni**, poi **Per chi se ne intende** e **I miei server**.
2. Premi **Verifica tutte**. Accanto a un proxy o server funzionante compare un numero, per esempio **84 ms**.
3. Per tutti compare **Non funziona**? Chiedi al venditore un altro proxy. Oppure rimuovili, torna a **Internet** e premi **Connetti**: l’app cerca server gratuiti.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: L’elenco dei server dopo il controllo, con i tempi e la scritta Non funziona -->

## Internet è sparito del tutto

Fai subito una foto di questa parte: senza internet non potrai riaprirla.

1. Avvia Proxy Workbench e scegli **Internet**. Dice che le impostazioni di rete del computer non sono state ripristinate? Premi **Dettagli**, poi **Ripristina le impostazioni**. Se sul grande pulsante leggi **Disconnetti**, premilo.
2. L’app non si avvia? Disattiva il proxy a mano.
   - **Windows:** apri **Impostazioni → Rete e Internet → Proxy** e cerca **Configurazione manuale del proxy**. Su Windows 11 premi il pulsante accanto a **Usa un server proxy**, disattiva l’interruttore e premi **Salva**. Su Windows 10, disattiva **Usa un server proxy**.
   - **Mac:** apri **Impostazioni di Sistema → Rete**, scegli la tua connessione, poi **Dettagli → Proxy**. Disattiva **Proxy web (HTTP)** e **Proxy web sicuro (HTTPS)** e premi **OK**.

## Va tutto bene

Nell’app Android apri **Altro**, poi **Aiuto** e tocca la prima riga, **Va tutto bene**. La stessa riga compare anche dopo una connessione non riuscita, sotto **Altri modi**.

1. Tocca **Verifica**.
2. Aspetta qualche secondo. L’app controlla internet, le impostazioni del telefono, gli elenchi dei server e la VPN e dice cosa riparare per prima cosa.
3. Ogni riga mostra uno stato e, quando l’app può aiutare, un pulsante. In fondo c’è una breve indicazione su cosa fare per prima cosa.
4. Se vuoi scrivere al progetto, tocca **Copia il rapporto**. Il testo non contiene indirizzi, nomi di reti, siti o app.

Se nascondi il tuo indirizzo o usi la doppia protezione, il controllo diretto della rete viene saltato, a meno che tu non acconsenta.

## Chiedere aiuto

1. Sul computer, attiva **Avanzato**, apri **Come funziona** e premi **Segnala un problema**. Su un telefono Android, copia il rapporto come descritto sopra e passa al punto 3.
2. Spiega cosa hai fatto e premi **Copia il rapporto**. Tutti possono leggere quello che pubblichi, quindi non inserire i tuoi link, le password o gli indirizzi dei server.
3. Pubblicalo nelle [discussioni del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions). Puoi scrivere in qualsiasi lingua. Serve un account GitHub gratuito e il sito è in inglese.

## Se non ha funzionato

- **Il sistema non ti lascia aprire l’app.** Leggi [come aprirla in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Ci sono troppo pochi proxy.** Leggi [Trova proxy gratuiti che funzionano](find-free-proxies.it.md).
- **L’app sul telefono non funziona.** Leggi [Android](phone-android.it.md#se-non-ha-funzionato) o [iPhone](phone-iphone.it.md#se-non-ha-funzionato).

Non ha funzionato? Chiedi a un’IA o scrivi all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
