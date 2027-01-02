---
layout: guide
lang: it
title: "Un proxy gratuito che funziona con Telegram"
description: "Apri in Telegram un proxy SOCKS5 o MTProto verificato, usa un ponte locale sul computer o connettiti a una VPN."
entrance: open
order: 7.5
---

# Un proxy gratuito che funziona con Telegram

[English](free-telegram-proxy.md)

## Come aprire un proxy in Telegram

1. Vai alla pagina [Proxy gratuiti per Telegram](https://proxyworkbench.com/telegram-proxy.it.html). Controlla l’ora dell’ultima verifica dell’elenco.
2. Premi **Apri in Telegram** e conferma con **Connetti proxy** nell’app. Se l’app non si apre, prova **Apri tramite t.me**.
3. Per salvare dei proxy di riserva, scegli invece **Aggiungi uno alla volta**. Ogni volta che premi il pulsante si apre uno dei tre proxy più veloci disponibili. Confermalo in Telegram e torna alla pagina per aggiungere il successivo. È attivo un solo proxy alla volta.

Il proprietario del proxy può vedere il tuo indirizzo IP e l’ora in cui ti connetti. Telegram cifra i messaggi, quindi il proprietario non può leggerli. Non condividere mai il codice di accesso.

Se un proxy MTProto promuove un canale, lo vedrai nell’elenco delle chat. La verifica non può rilevarlo prima dell’accesso. Puoi cambiare proxy o disattivarlo.

## Se i messaggi non arrivano più

Nelle impostazioni proxy di Telegram scegli un indirizzo di riserva salvato. Oppure torna alla pagina, premi **Successivo**, apri il nuovo indirizzo e conferma di nuovo. Se nessun proxy risponde, ricarica la pagina per vedere se c’è un elenco più recente o prova il ponte locale descritto qui sotto.

## Come disattivare o eliminare un proxy

Sul telefono apri **Impostazioni → Dati e archivio → Impostazioni proxy**. In Telegram Desktop apri **Impostazioni → Avanzate → Tipo di connessione**.

Disattiva l’opzione **Usa proxy** o scegli **Disattiva proxy**. Per rimuovere un indirizzo salvato, apri il suo menu e scegli **Elimina**. Le impostazioni delle altre app non cambiano.

## Come verifichiamo l’elenco

La verifica su GitHub invia due volte la richiesta iniziale di Telegram tramite ciascun proxy SOCKS5 o MTProto, a distanza di almeno 10 secondi. La pagina mostra fino a 20 indirizzi e, per ciascuno, il maggiore dei due tempi di risposta. Sulla tua rete i risultati possono essere diversi. La verifica si ferma prima dell’accesso. Non prova le chiamate e non conferma l’identità del server.

Gli elenchi pubblici provengono da [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) e [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)).

## Ponte locale su un computer (senza server di terze parti)

È la soluzione migliore per scrivere dal computer senza far passare il traffico attraverso server di sconosciuti.

1. Apri Proxy Workbench e scegli **Internet**.
2. Apri **Tutti i metodi e le impostazioni → Gratis: senza server o con Telegram → Telegram**.
3. Premi **Attiva per Telegram**, poi **Apri in Telegram**.
4. In Telegram premi **Connetti proxy** (`127.0.0.1`). Tieni Proxy Workbench aperto mentre scrivi.

Per tutti i passaggi e per sapere come disattivare il ponte, vedi [Come tornare a usare Telegram](telegram.it.md).

## Altri modi per trovare proxy SOCKS5

Questi elenchi si basano su verifiche di accesso a pagine web. Devi ancora provare il proxy in Telegram.

- **Dalla pagina dei server:** apri [servers.it.html](https://proxyworkbench.com/servers.it.html#links-proxies) e copia `proxies/socks5.txt`. Le verifiche su GitHub aggiornano il file ogni 3 ore. Se GitHub non si apre, usa il link **specchio**. Incolla un indirizzo nelle impostazioni proxy di Telegram.
- **Nell’app per computer:** scegli **Verifica → Altre impostazioni**, seleziona **Pagina web di Telegram** sotto **A cosa serve il proxy?** e premi **Cerca**. Premi **Copia** per ottenere un elenco di indirizzi funzionanti, oppure attiva **Gateway** (`127.0.0.1:8899`) e premi **Apri in Telegram Desktop**. Vedi [Trova proxy gratuiti funzionanti](find-free-proxies.it.md) e [Un indirizzo per il mio programma](one-address.it.md).
- **Su un telefono Android:** in **Workbench VPN**, apri **Altro → Proxy gratuiti → Trova proxy**, filtra per **SOCKS5**, copia un indirizzo e incollalo nelle impostazioni proxy di Telegram.

## Cosa sapere sui proxy gratuiti per Telegram

- **Chiamate vocali e video:** l’opzione **Pagina web di Telegram** verifica solo l’accesso alla pagina pubblica. Non verifica le chiamate. La maggior parte dei proxy SOCKS5 gratuiti e il gateway locale non supportano il traffico UDP. Per le chiamate, connettiti con un clic e attiva [**Tutto il computer**](whole-computer.it.md) (oppure usa **Workbench VPN** su Android con un server che lascia passare UDP).
- **Durata breve:** i proxy gratuiti smettono di funzionare in fretta. Ricontrollali subito prima di usarli.
- **Sicurezza:** i proxy gratuiti sono gestiti da sconosciuti. Proxy Workbench non chiede mai il codice di accesso o la password di Telegram ([FAQ di Telegram](https://telegram.org/faq)). Telegram cifra i messaggi da solo, come sempre.
- **I tuoi proxy:** se hai un tuo elenco SOCKS5 o MTProto, vedi [Trasferire impostazioni personali SOCKS5 e MTProto](../gateway/telegram-profile.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
