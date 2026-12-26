---
layout: guide
lang: it
title: "Connettiti tramite il tuo proxy"
description: "Incolla quello che ti ha mandato il venditore. L’app prova il proxy sui tuoi siti e si connette."
entrance: open
order: 10
---

# Connettiti tramite il tuo proxy

[English](own-proxy.md)

Hai comprato un proxy e vuoi che il computer o il telefono si colleghino a internet attraverso il proxy, come con una VPN. Non devi riscrivere nulla: l’app legge una riga, una tabella, un’email con «Login: … Password: …» e un link di Telegram.

**Il pulsante che ti serve: Verifica e connetti**

## Su un computer

1. Copia tutto quello che ti ha mandato il venditore.
2. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Premi **Ho un mio proxy** e incolla quello che hai copiato nel campo.
4. Premi **Verifica e connetti**. L’app riconosce il tipo di proxy, controlla se apre i siti e si connette.
5. Quando vedi **Sei connesso**, controlla il paese. Se il messaggio del venditore indica un paese e i siti ne vedono un altro, l’app te lo dice.

<img src="../assets/screenshots/open/own-proxy-checked.it.webp" alt="Il messaggio del venditore nel campo e sotto il pulsante Verifica e connetti" width="440">

## Su un telefono

- **Android:** in [Workbench VPN](phone-android.it.md), tocca **Altro**, poi **Il mio server o proxy**. Incolla la riga e tocca **Verifica e connetti**.
- **iPhone:** aggiungi il proxy sul computer, poi [passalo con un codice](phone-iphone.it.md#3-con-il-mio-proxy).

## Uno o più indirizzi

- **Più proxy.** Incollali tutti, uno per riga. L’app usa il più veloce e passa al successivo se uno smette di funzionare. Se non risponde nessuno dei tuoi proxy, ti chiede prima di usare un server gratuito. Finché non rispondi, non si apre nessun sito.
- **Sempre lo stesso indirizzo.** Apri **Tutti i metodi e le impostazioni → Per chi se ne intende → I miei server** e premi **Usa** accanto a un proxy. L’app continuerà a usare quello.
- **Un indirizzo nuovo a ogni connessione.** Serve per i programmi, non per il browser: [Un solo indirizzo per il mio programma](one-address.it.md).
- **Controllare una lista lunga sui tuoi siti.** Leggi [Controlla la mia lista](check-my-list.it.md).

**Da sapere.** Il venditore vede quali siti apri. Un proxy normale non cifra il traffico, quindi il tuo provider internet e il proprietario del Wi-Fi vedono anche loro quali siti apri.

## Se non ha funzionato

- **«Nome utente o password errati».** Ricopiali. Alcuni venditori ti fanno accedere solo da un indirizzo internet che hai inserito nel tuo account sul loro sito.
- **Il proxy non risponde.** Controlla nel tuo account che sia pagato e attivo.
- **L’app chiede il tipo di proxy.** Cerca HTTP, HTTPS o SOCKS5 nel messaggio del venditore e scegli quello.
- **SOCKS4.** La VPN non può usare questo vecchio tipo. Chiedi al venditore un SOCKS5.
- **Un sito rifiuta l’indirizzo.** Molte persone usano lo stesso proxy. Chiedi un altro indirizzo.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
