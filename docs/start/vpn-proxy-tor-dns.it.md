---
layout: guide
lang: it
title: "Cosa scegliere: proxy, VPN, Tor o DNS"
description: "Che cos’è una VPN, cosa vede il provider e cosa nasconde ogni metodo al provider, al sito e a chi gestisce il server."
entrance: open
order: 4.5
---

# Cosa scegliere: proxy, VPN, Tor o DNS

[English](vpn-proxy-tor-dns.md)

## Che cos’è una VPN e cosa vede il provider

Una VPN è un percorso cifrato dal tuo dispositivo a un altro computer, il server. I siti si aprono da lì. Il tuo provider internet vede che ti connetti al server, quando e quanti dati passano, ma non quali siti apri. Quello invece lo vede chi gestisce il server. Quindi una VPN non ti rende invisibile: sposta la tua fiducia dal provider a chi gestisce il server.

<!-- who-sees -->

## Cosa resta nascosto e a chi

| Metodo | Al provider: quali siti apri | Al sito: il tuo indirizzo | A chi gestisce il server |
| --- | --- | --- | --- |
| Proxy | Di solito non nascosto | Nascosto, nel programma che lo usa | Vede il tuo indirizzo e i siti |
| VPN | Nascosto | Nascosto | Vede il tuo indirizzo e i siti |
| Tor | Nascosto | Nascosto | Nessun singolo gestore vede entrambi |
| DNS cifrato | Solo le richieste di indirizzo: spesso il provider può comunque capire il sito | Non nascosto | Il servizio DNS vede il tuo indirizzo e i nomi che cerchi |

**Proxy.** È un intermediario per un solo programma, per esempio un browser. La maggior parte dei proxy gratuiti non usa cifratura, quindi anche il tuo provider vede i siti.

**VPN.** Fa passare il browser, o tutto il computer, da un server. Le chiamate nel browser e alcuni programmi possono aggirarla se non proteggi [tutto il computer](whole-computer.it.md).

**Tor.** Fa passare la connessione attraverso più server di persone diverse. È lento. Il tuo provider può vedere che usi Tor e molti siti guardano con sospetto i suoi indirizzi. L’ultimo server vede il sito, ma non il tuo indirizzo. [Tor nell’app](../vpn/tor-and-warp.md).

**DNS cifrato.** Nasconde solo la domanda “qual è l’indirizzo di questo sito” e impedisce che venga sostituita. Aiuta contro i blocchi semplici, ma non è una VPN.

Con qualsiasi metodo, il sito ti riconosce appena accedi al tuo account. Con `https://` chi gestisce un server vede il nome del sito, non ciò che leggi o scrivi. I server gratuiti appartengono a sconosciuti: niente banca né password attraverso quei server. Per saperne di più: [È sicuro?](is-it-safe.it.md)

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
