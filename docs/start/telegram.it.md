---
layout: guide
lang: it
title: "Riattiva Telegram"
description: "Usa Telegram senza server né account aggiuntivi, mentre l’app è in funzione."
entrance: open
order: 7
---

# Riattiva Telegram

[English](telegram.md)

Sul computer non ti serve un server. L’app avvia un web-proxy locale su `127.0.0.1` (MTProto/SOCKS5) e trasporta Telegram in TLS WebSocket verso l’accesso web ufficiale (`web.telegram.org`, [trasporti MTProto di Telegram](https://core.telegram.org/mtproto/mtproto-transports)), senza server di altre persone. Quando è attivo un bypass senza server instrada l’accesso web tramite esso e, se gli indirizzi web non rispondono mentre la VPN è connessa, ripiega sulla VPN attiva. Il tuo provider può vedere quell’indirizzo. Telegram continua a cifrare i messaggi come sempre. Questo metodo serve per i messaggi. Per le chiamate, [connettiti con un pulsante](connect.it.md) e attiva [**Tutto il computer**](whole-computer.it.md). Cerchi invece un proxy SOCKS5 verificato? Vedi [proxy gratuiti funzionanti per Telegram](free-telegram-proxy.it.md).

**Il pulsante che ti serve: Attiva per Telegram**

## Su un computer

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutti i metodi e le impostazioni**, poi **Gratis: senza server o con Telegram** e **Telegram**.
3. Premi **Attiva per Telegram**. Quando il pulsante diventa **Apri in Telegram**, premilo di nuovo.
4. Telegram mostra una piccola finestra con i dati di un server proxy e l’indirizzo `127.0.0.1`. È il tuo computer. Premi **Connetti proxy**.
5. Dopo pochi secondi, le chat iniziano ad aggiornarsi.

<img src="../assets/screenshots/open/telegram-on.it.webp" alt="Telegram è attivo e mostra il pulsante Apri in Telegram" width="440">

**Da sapere.** Proxy Workbench non ti chiederà mai un codice o la password del tuo account Telegram.

Tieni l’app in funzione mentre usi Telegram. Puoi chiudere la pagina nel browser: funziona finché non esci dall’app (su Mac dal menu accanto all’orologio, su Windows con **Esci da Proxy Workbench** nel menu Start). Dopo ogni avvio dell’app, riattivala qui. Il collegamento vale solo per Telegram su questo computer.

## Su un telefono Android

1. Apri [Workbench VPN](phone-android.it.md) e tocca **Connetti**.
2. Aspetta che compaia **Connesso** e guarda la riga sotto. Indica un paese? Allora Telegram passa da un server. Aprilo.
3. La riga dice **Senza server**? Gli altri siti potrebbero aprirsi, ma Telegram potrebbe non funzionare. Tocca **Paesi**, scegli un paese e connettiti di nuovo: così l’app usa solo server.

Su un iPhone, scegli uno di [questi tre modi](phone-iphone.it.md).

## Quando non ti serve più

In Telegram apri **Impostazioni → Avanzate → Tipo di connessione** e scegli **Disattiva proxy**. Se elimini Proxy Workbench senza farlo, Telegram continuerà a cercare il proxy e non si collegherà.

## Se non ha funzionato

- **Telegram continua a connettersi.** Nell’app premi **Disattiva**, poi di nuovo **Attiva per Telegram** e **Apri in Telegram**.
- **Telegram si è fermato dopo aver chiuso l’app o riavviato il computer.** Avvia l’app, torna nello stesso punto e premi di nuovo **Attiva per Telegram**. Telegram si riconnette da solo. Oppure disattiva il proxy come descritto sopra.
- **Non funziona comunque.** La rete potrebbe bloccare anche il sito di Telegram. In quel caso [connettiti con un pulsante](connect.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
