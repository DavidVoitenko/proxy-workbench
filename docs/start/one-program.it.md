---
layout: guide
lang: it
title: "Fai passare un programma dalla VPN"
description: "Fai passare un solo programma fuori dalla VPN oppure lascia che solo uno usi la VPN."
entrance: open
order: 9
---

# Fai passare un programma dalla VPN

[English](one-program.md)

Un gioco o l’app della banca non funziona con la VPN? Lascialo collegare direttamente a internet. Oppure, al contrario, fai usare la VPN a un solo programma.

## Un programma senza VPN, sul computer

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutti i metodi e le impostazioni**, poi **Scegliere quali siti passano dalla connessione**.
3. Sotto **Programmi senza VPN**, premi **Scegli un programma** e seleziona il suo file. Viene salvato subito.
4. Il programma ne avvia un altro, per esempio un gioco tramite un launcher? Aggiungi anche quello.

Nei programmi esclusi, i siti vedono il tuo indirizzo. L’elenco resta in pausa quando è attivo **Nascondi sempre il mio indirizzo**. Su un Mac con macOS 27 il pulsante non c’è: il sistema non distingue i programmi. Scegli **Tutti tranne** e indica i siti.

## Solo un programma con la VPN, sul computer

1. Nella stessa pagina scegli **Solo i programmi che imposto io** e premi **Salva**.
2. Premi **Connetti** e apri **Dettagli**. Copia l’**Indirizzo locale**.
3. Nelle impostazioni del programma trova il proxy e inserisci questo indirizzo.

Il browser e tutti gli altri programmi continueranno a collegarsi come prima.

## Su un telefono Android

1. In [Workbench VPN](phone-android.it.md), tocca **Altro**, poi **App che usano la VPN**.
2. Disattiva le app che devono restare fuori. Puoi sceglierne fino a 50.

## Se non ha funzionato

- **Il programma continua a usare la VPN.** Chiudilo e riaprilo. Su Linux seleziona il programma stesso, di solito in `/usr/lib` o `/opt`. Snap, Flatpak e AppImage non funzionano in questo modo.
- **La riga mostra «Il programma non è stato trovato o non è quello giusto. Controlla il percorso completo del file».** Un aggiornamento ha spostato il programma. Rimuovi la riga e selezionalo di nuovo.
- **Il programma non ha un campo per il proxy.** In quel caso è più semplice usare [**Tutto il computer**](whole-computer.it.md) e indicare quali programmi lasciare fuori.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
