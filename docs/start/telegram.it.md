---
layout: guide
lang: it
title: "Riattiva Telegram"
description: "Usa Telegram senza server né account aggiuntivi, mentre l’app è in funzione."
entrance: open
order: 6
---

# Riattiva Telegram

[English](telegram.md)

Sul computer non ti serve un server. L’app fa passare Telegram dall’indirizzo usato dal suo stesso sito, senza passare da server di altre persone. Il tuo provider può vedere quell’indirizzo. Telegram continua a cifrare i messaggi come sempre. Questo metodo serve per i messaggi. Per le chiamate, [connettiti con un pulsante](connect.it.md) e attiva [**Tutto il computer**](whole-computer.it.md).

**Il pulsante che ti serve: Attiva per Telegram**

## Su un computer

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutti i metodi e le impostazioni**, poi **Gratis: senza server o con Telegram** e **Telegram**.
3. Premi **Attiva per Telegram**. Il pulsante diventa **Apri in Telegram**.
4. Premi **Apri in Telegram**. Se il browser ti chiede se aprire Telegram, conferma.
5. Telegram mostra una piccola finestra con i dati di un server proxy e l’indirizzo `127.0.0.1`. È il tuo computer. Premi **Connetti proxy**.
6. Dopo pochi secondi, le chat inizieranno ad aggiornarsi.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram è attivo e mostra il pulsante Apri in Telegram" width="440">

**Da sapere.** Proxy Workbench non ti chiederà mai un codice o la password del tuo account Telegram.

Tieni l’app in funzione mentre usi Telegram. Puoi chiudere la pagina nel browser: funziona finché non esci dall’app (su Mac dal menu accanto all’orologio, su Windows con **Esci da Proxy Workbench** nel menu Start). Dopo ogni avvio dell’app, riattivala qui. Il collegamento vale solo per Telegram su questo computer.

## Su un telefono Android

1. Apri [Workbench VPN](phone-android.it.md) e tocca **Connetti**.
2. Aspetta che compaia **Connesso** e guarda la riga sotto. Indica un paese? Allora Telegram passa da un server. Aprilo.
3. La riga dice **Senza server**? Gli altri siti potrebbero aprirsi, ma Telegram potrebbe non funzionare. Tocca **Paesi**, scegli un paese e connettiti di nuovo: così l’app usa solo server.

Su un iPhone, scegli uno di [questi tre modi](phone-iphone.it.md).

## Quando non ti serve più

In Telegram apri **Impostazioni → Avanzato → Tipo di connessione** e scegli **Disattiva proxy**. Se elimini Proxy Workbench senza farlo, Telegram continuerà a cercare il proxy e non si collegherà.

## Se non ha funzionato

- **Telegram continua a connettersi.** Nell’app premi **Disattiva**, poi di nuovo **Attiva per Telegram** e **Apri in Telegram**.
- **Telegram si è fermato dopo aver chiuso l’app o riavviato il computer.** Avvia l’app, torna nello stesso punto e premi di nuovo **Attiva per Telegram**. Telegram si riconnette da solo. Oppure disattiva il proxy come descritto sopra.
- **Non funziona comunque.** La rete potrebbe bloccare anche il sito di Telegram. In quel caso [connettiti con un pulsante](connect.it.md).

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
