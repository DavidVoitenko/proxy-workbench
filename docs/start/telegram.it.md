---
layout: guide
lang: it
title: "Riattiva Telegram sul computer"
description: "Usa Telegram senza server né account aggiuntivi, mentre l’app è in funzione."
entrance: open
order: 6
---

# Riattiva Telegram sul computer

[English](telegram.md)

Non ti serve un server. L’app fa passare Telegram dall’indirizzo usato dal suo stesso sito, senza intermediari. Telegram continua a cifrare i messaggi come sempre. Questo metodo serve per i messaggi. Per le chiamate, [connettiti con un pulsante](connect.it.md) e attiva [**Tutto il computer**](whole-computer.it.md).

**Il pulsante che ti serve: Attiva per Telegram**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Internet aperto**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutte le opzioni e impostazioni**, poi **Connetti senza un mio server** e **Telegram**.
3. Premi **Attiva per Telegram**. Il pulsante diventa **Apri in Telegram**.
4. Premi **Apri in Telegram**. Se il browser ti chiede se aprire Telegram, conferma.
5. Telegram mostra una piccola finestra con i dati di un server proxy e l’indirizzo `127.0.0.1`. È il tuo computer. Premi **Connetti proxy**.
6. Dopo pochi secondi, le chat inizieranno ad aggiornarsi.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram è attivo e mostra il pulsante Apri in Telegram" width="440">

**Da sapere.** Proxy Workbench non ti chiederà mai un codice o la password del tuo account Telegram.

Tieni l’app in funzione mentre usi Telegram. Puoi chiudere la pagina nel browser: l’app resta attiva finché non scegli **Esci** dal menu accanto all’orologio. Il collegamento vale solo per Telegram su questo computer. Per un telefono, vedi [Android](phone-android.it.md) o [iPhone](phone-iphone.it.md).

## Quando non ti serve più

In Telegram apri **Impostazioni → Avanzate → Tipo di connessione** e scegli **Disattiva proxy**. Se elimini Proxy Workbench senza farlo, Telegram continuerà a cercare il proxy e non si collegherà.

## Se non ha funzionato

- **Telegram continua a connettersi.** Nell’app premi **Disattiva**, poi di nuovo **Attiva per Telegram** e **Apri in Telegram**.
- **Telegram ha smesso dopo che hai chiuso l’app.** Riavvia l’app oppure disattiva il proxy come descritto sopra.
- **Non funziona comunque.** La rete potrebbe bloccare anche il sito di Telegram. In quel caso [connettiti con un pulsante](connect.it.md).
