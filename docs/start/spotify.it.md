---
layout: guide
lang: it
title: "Spotify tramite Proxy Workbench"
description: "Inserisci l’indirizzo proxy locale in Spotify sul computer oppure collega Spotify su Android."
entrance: open
order: 25
---

# Spotify tramite Proxy Workbench

[English](spotify.md)

Spotify non si apre sulla tua rete oppure vuoi che solo l’app desktop di Spotify usi Proxy Workbench.

## Su un computer

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutti i metodi e le impostazioni**, poi **Scegliere quali siti passano dalla connessione**.
3. Se sei d’accordo che le altre app continuino a usare la tua connessione abituale e mostrino il tuo indirizzo, scegli **Solo i programmi che imposto io** e premi **Salva**. Se la VPN serve anche ad altre app, lascia la modalità abituale (vedi [Un solo programma tramite la VPN](one-program.it.md)).
4. Scegli un **Paese** se serve. Premi **Connetti**.
5. Apri **Dettagli** e copia l’**Indirizzo locale** (`127.0.0.1` e il numero di porta).
6. Nell’app desktop di Spotify apri il menu del profilo → Impostazioni, scorri fino alle impostazioni proxy, scegli HTTP o SOCKS5, inserisci `127.0.0.1` e quella porta e riavvia Spotify.

## Su un telefono Android

Spotify su Android non ha un campo proxy. Apri [Workbench VPN](phone-android.it.md), scegli un paese supportato in **Paesi** e tocca **Connetti**.

## Cosa dicono le regole di Spotify

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) segnala che VPN o proxy possono causare un errore di protezione e invita a disattivarli. Il paese del tuo account dipende da dove ti sei registrato e dal metodo di pagamento ([Impostazioni paese o area geografica di Spotify](https://support.spotify.com/us/article/country-region-settings/)). Non inserire la password di Spotify o la carta di pagamento tramite server pubblici gratuiti ([Quanto è sicuro?](is-it-safe.it.md)).

## Se non ha funzionato

- Spotify dice che non può elaborare la richiesta. Premi **Un altro server** oppure prova [il tuo proxy](own-proxy.it.md) se un indirizzo condiviso è stato segnalato.
- Manca la sezione Proxy oppure non funziona. Riporta il proxy di Spotify su Nessun proxy o Rileva automaticamente, poi riporta Proxy Workbench su **Tutti** e attiva **Tutto il computer** ([Scegliere cosa passa dalla VPN](whole-computer.it.md)).
- Spotify smette di funzionare quando chiudi Proxy Workbench. Riporta le impostazioni proxy di Spotify su Rileva automaticamente o Nessun proxy quando l’app non è in funzione.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
