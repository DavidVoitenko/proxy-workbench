---
layout: guide
lang: it
title: "Una nota per i giornalisti"
description: "Cosa protegge una VPN, cosa non nasconde e quando dovresti usare Tor Browser."
entrance: open
order: 4.3
---

# Una nota per i giornalisti

[English](for-journalists.md)

Lavori con fonti delicate o siti bloccati e vuoi sapere cosa protegge una VPN, cosa espone e quando ti serve Tor.

1. Conosci i limiti di qualsiasi VPN. Una VPN sposta la fiducia dal tuo provider internet al proprietario del server. Non usare mai server gratuiti di sconosciuti per fonti, bozze, account o password ([Quanto è sicuro?](is-it-safe.it.md)). Il tuo provider può comunque notare una VPN e ogni sito a cui accedi conosce il tuo account.
2. Usa un tuo server o due passaggi per il lavoro quotidiano. Preferisci un [tuo server](own-server.it.md). Quando nessun singolo server deve vedere sia il tuo indirizzo sia i tuoi siti, scegli la protezione **Doppia** o **Sigillata** (**Internet → Tutti i metodi e le impostazioni → Protezione: normale, sigillata o doppia** sul computer; **Altro → Protezione** su Android; vedi [Doppia protezione](../vpn/double-protection.md)) e attiva **Tutto il computer** con blocco di sicurezza ([Scegli cosa passa dalla VPN](whole-computer.it.md)).
3. Usa Tor Browser per proteggere un’identità o una fonte. Un browser normale espone cookie e impronta anche tramite VPN o tramite il percorso **Tramite Tor** dell’app. Scarica il [Tor Browser](https://www.torproject.org/download/) ufficiale e leggi il [manuale di Tor Browser](https://tb-manual.torproject.org/). Proxy Workbench può usare anche **Tramite Tor** con bridge quando i metodi più rapidi non riescono ([Tor e WARP](../vpn/tor-and-warp.md)), anche se una rete potrebbe comunque notare Tor.
4. Riduci la visibilità sul telefono quando l’icona VPN crea un rischio. Su Android apri **Altro → Un’app che non attira l’attenzione** per un’icona e un nome neutri (Calcolatrice, Note, Meteo o Orologio), blocco dell’app o **Cancella tutto**. Android mostra comunque il vero nome nelle impostazioni di sistema e l’icona VPN nella barra di stato mentre è connesso.
5. Condividi l’app offline quando i download sono bloccati. Segui i passi per il Wi-Fi locale o per un file `.pwopen` cifrato su una chiavetta USB ([Passa l’app senza internet](without-internet.it.md)).

## Se qualcosa è andato storto

Smetti di inviare dati sensibili. Evita di pubblicare dettagli sensibili pubblicamente su GitHub, perché i messaggi e le stelle sono visibili accanto al nome del tuo account. Se hai inserito credenziali su un server di sconosciuti o hai visto un [avviso di certificato](certificate-error.it.md), segui i passi di recupero in [Quanto è sicuro?](is-it-safe.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
