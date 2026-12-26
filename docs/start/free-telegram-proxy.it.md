---
layout: guide
lang: it
title: "Proxy gratuito funzionante per Telegram"
description: "Riattiva Telegram con un ponte locale senza server di sconosciuti, proxy SOCKS5 gratuiti controllati ogni 3 ore o la VPN con un pulsante."
entrance: open
order: 7.5
---

# Proxy gratuito funzionante per Telegram

[English](free-telegram-proxy.md)

In Proxy Workbench hai tre modi: un ponte locale sul computer senza server di terze parti, proxy SOCKS5 gratuiti controllati dalla [pagina dei server](https://proxyworkbench.com/servers.it.html#links-proxies) o dall’app, oppure la VPN completa con un pulsante.

**Il pulsante che ti serve: Attiva per Telegram**

## 1. Ponte locale su un computer (senza server di terze parti)

È la scelta migliore per i messaggi sul computer senza far passare il traffico da sconosciuti:

1. Apri Proxy Workbench e scegli **Internet**.
2. Apri **Tutti i metodi e le impostazioni → Gratis: senza server o con Telegram → Telegram**.
3. Premi **Attiva per Telegram**, poi **Apri in Telegram**.
4. In Telegram premi **Connect Proxy** (`127.0.0.1`). Tieni Proxy Workbench aperto mentre scrivi.

Passaggi completi e come disattivarlo dopo: [Riattiva Telegram](telegram.it.md).

## 2. Proxy SOCKS5 gratuiti controllati

- **Dalla pagina aggiornata:** apri [servers.it.html](https://proxyworkbench.com/servers.it.html#links-proxies) e copia `proxies/socks5.txt` (aggiornato ogni 3 ore dai controlli di GitHub; usa il link **specchio** se GitHub non si apre). Incolla un indirizzo nelle impostazioni proxy di Telegram.
- **Nell’app per computer:** scegli **Verifica → Altre impostazioni**, seleziona **Pagina web di Telegram** sotto **A cosa serve il proxy?** e premi **Cerca**. Premi **Copia** per ottenere un elenco di indirizzi funzionanti, oppure attiva **Gateway** (`127.0.0.1:8899`) e premi **Apri in Telegram Desktop**. Vedi [Trova proxy gratuiti](find-free-proxies.it.md) e [Un indirizzo per il mio programma](one-address.it.md).
- **Su un telefono Android:** in **Workbench VPN**, apri **Altro → Proxy gratuiti → Trova proxy**, filtra per **SOCKS5**, copia un indirizzo e incollalo nelle impostazioni proxy di Telegram.

## Onestamente sui proxy gratuiti per Telegram

- **Chiamate vocali e video:** controllare **Pagina web di Telegram** verifica solo la pagina web pubblica, non le chiamate. Quasi tutti i proxy SOCKS5 gratuiti e il gateway locale non trasportano UDP. Per le chiamate, connettiti con un pulsante e attiva [**Tutto il computer**](whole-computer.it.md) (oppure usa **Workbench VPN** su Android con un server che lascia passare UDP).
- **Durata breve:** i proxy gratuiti smettono di funzionare in fretta. Ricontrollali subito prima di usarli.
- **Sicurezza:** i proxy gratuiti sono gestiti da sconosciuti. Proxy Workbench non chiede mai il codice di accesso o la password di Telegram ([FAQ di Telegram](https://telegram.org/faq)). Telegram cifra i messaggi da sé, come sempre.
- **I tuoi proxy:** se hai un tuo elenco SOCKS5 o MTProto, vedi [Trasferire impostazioni personali SOCKS5 e MTProto](../gateway/telegram-profile.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
