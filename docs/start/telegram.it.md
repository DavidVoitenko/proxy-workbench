---
layout: guide
lang: it
title: "Far tornare Telegram sul computer"
description: "Riattiva i messaggi di Telegram senza chiave e senza server, finché l’app è in funzione."
entrance: open
order: 4
---

# Far tornare Telegram sul computer

[English](telegram.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Serve una versione successiva alla 3.3.3.** Il numero è in fondo alla pagina dell’app. Se nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases) non c’è niente di più recente, questi pulsanti non sono ancora nell’app.
<!-- {% endcomment %} -->

Non ti serve né una chiave né un server. L’app fa passare Telegram dallo stesso indirizzo che usa il sito web di Telegram, quindi in mezzo non c’è il server di uno sconosciuto. I messaggi li cifra Telegram, come sempre. Questo modo serve per i messaggi. Per le chiamate ti serve [una chiave](i-have-a-key.it.md).

**Il pulsante che ti serve: Attiva per Telegram**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Internet aperto**. La prima volta premi **Aprire siti bloccati**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download) (in inglese).
2. Premi **Modi senza una chiave propria**, poi **Telegram**.
3. Premi **Attiva per Telegram**. Il pulsante diventa **Apri in Telegram**.
4. Premi **Apri in Telegram**. Se il browser ti chiede se aprire Telegram, accetta.
5. Telegram mostra una piccola finestra su un server proxy con l’indirizzo `127.0.0.1`. È il tuo stesso computer. Premi **Connetti proxy**. Dopo qualche secondo le chat cominciano ad aggiornarsi.

<!-- screenshot: ../assets/screenshots/open/telegram-on.it.png | alt: Telegram è attivo e si vede il pulsante Apri in Telegram -->

Proxy Workbench non ti chiede mai un codice o una password del tuo account Telegram.

Lascia l’app in funzione mentre usi Telegram. Puoi chiudere la sua pagina nel browser: l’app continua a lavorare finché non scegli **Esci** (Quit) nel suo menu vicino all’orologio. Tutto questo vale solo per Telegram su questo computer. Per il telefono, vedi [Android](phone-android.it.md) o [iPhone](phone-iphone.it.md).

## Quando non ti serve più

In Telegram apri **Impostazioni → Avanzate → Tipo di connessione** e scegli **Disattiva proxy**. Se elimini Proxy Workbench e dimentichi questo passaggio, Telegram continua a cercarlo e non si connette.

## Se non ha funzionato

- **Telegram continua a connettersi senza riuscirci.** Nell’app premi **Disattiva**, poi di nuovo **Attiva per Telegram** e **Apri in Telegram**.
- **Hai chiuso l’app e Telegram ha smesso di funzionare.** Riavvia l’app, oppure disattiva il proxy come spiegato sopra.
- **Niente di tutto questo aiuta.** Forse la tua rete blocca anche il sito di Telegram. Allora ti serve [una chiave](i-have-a-key.it.md) o [un altro modo senza chiave](no-key.it.md).

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
