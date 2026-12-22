---
layout: guide
lang: it
title: "Connettiti tramite il tuo proxy"
description: "Incolla quello che ti ha mandato il venditore. L’app prova il proxy sui tuoi siti e si connette."
entrance: open
order: 4
---

# Connettiti tramite il tuo proxy

[English](own-proxy.md)

Hai comprato un proxy o te ne hanno dato uno al lavoro. Non serve trasformare il messaggio del venditore: l’app legge una riga, una tabella, un’email con «Login: … Password: …» e anche un link di Telegram.

**Il pulsante che ti serve: Aggiungi e connetti**

## Su un computer

1. Copia tutto quello che ti ha mandato il venditore.
2. Apri Proxy Workbench e a sinistra scegli **Internet aperto**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download).
3. Premi **Il mio server o proxy** e incolla il testo.
4. Premi **Aggiungi e connetti**. L’app riconosce il tipo di proxy, controlla se apre i siti e si connette.
5. Quando vedi **Connesso**, controlla il paese. L’app ti avvisa se non è quello promesso dal venditore.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Un proxy incollato dopo il controllo, con il paese e il tempo di risposta" width="440">

## Su un telefono

- **Android:** in [Workbench VPN](phone-android.it.md), tocca **Altro**, poi **Il mio server** e **Hai un proxy?**
- **iPhone:** aggiungi il proxy sul computer, poi [trasferiscilo con un codice](phone-iphone.it.md#1-con-il-mio-server).

## Uno o più indirizzi

- **Più proxy.** Incollali tutti, uno per riga. L’app usa il più veloce e passa al successivo se uno smette di funzionare.
- **Sempre lo stesso indirizzo.** Scegli un proxy in **Tutti i modi e le impostazioni → Scegli o controlla le mie chiavi**. L’app continuerà a usare quello.
- **Un indirizzo nuovo a ogni connessione.** Serve per i programmi, non per il browser: [Un solo indirizzo per il mio programma](one-address.it.md).
- **Controllare una lista lunga sui tuoi siti.** Leggi [Controlla la mia lista](check-my-list.it.md).

**Da sapere.** Il venditore vede quali siti apri. Un proxy normale non lo nasconde nemmeno alla tua rete.

## Se non ha funzionato

- **«Nome utente o password errati».** Ricopiali. Alcuni venditori accettano connessioni solo da un indirizzo che indichi nel tuo account.
- **Il proxy non risponde.** Controlla nel tuo account che sia pagato e attivo.
- **L’app chiede il tipo di proxy.** Cerca HTTP, HTTPS o SOCKS5 nel messaggio del venditore e scegli quello.
- **SOCKS4.** La VPN non può usare questo vecchio tipo. Chiedi al venditore un SOCKS5.
- **Un sito rifiuta l’indirizzo.** Molte persone usano lo stesso proxy. Chiedi un altro indirizzo.
