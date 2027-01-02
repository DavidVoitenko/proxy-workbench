---
layout: guide
lang: it
title: "VPN gratis per Android senza registrazione"
description: "Installa Workbench VPN su Android 8 o versioni successive senza account, senza pubblicità e con permessi minimi, direttamente da APK."
entrance: open
order: 63
---

# VPN gratis per Android senza registrazione

[English](free-vpn-android.md)

**Workbench VPN** è un’app gratuita e open source (GPL-3.0) per telefoni e tablet con Android 8 o versioni successive. Non chiede account, non mostra pubblicità, non richiede un computer e si connette con un tocco.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.it.html">Scarica Proxy Workbench</a></p>

## Come installare e connettersi su Android

1. Dal telefono apri la [pagina di download](https://proxyworkbench.com/download.it.html#android) e scarica il file `.apk`. `ARM64` va bene per quasi tutti i telefoni recenti; i dispositivi più vecchi e alcuni TV box richiedono `ARMv7`.
2. Apri il file. Quando Android lo chiede, consenti al browser di installare app, poi tocca **Installa**.
3. Avvia **Workbench VPN**, tocca **Inizia**, poi **Connetti**. Leggi l’avviso sui server gratuiti e scegli **Ho capito, connetti** oppure **Senza server di altre persone**.
4. Conferma la richiesta VPN di Android. Quando compare **Connesso**, apri il sito o l’app che ti serve.
5. Dopo, apri le impostazioni di Android, cerca “app sconosciute” e disattiva il permesso di installazione per il browser.

Guida completa con **Paesi**, **A cosa serve?** (Video, Chiamate, Giochi, IA), protezione **Sigillata** e **Doppia**, e **Condividi la VPN**: [guida per telefono Android](phone-android.it.md). I server gratuiti appartengono a sconosciuti: evita di aprire la banca o inserire password tramite questi server ([È sicuro?](is-it-safe.it.md)).

## Perché l’app è un APK e non si trova su Google Play?

L’app viene pubblicata su GitHub Releases come APK firmato con checksum SHA-256, senza account dello store né pubblicità. Scaricala sempre e solo dalla pagina di download del progetto, mai da chat. Se Android chiede la verifica dello sviluppatore per le app non verificate, puoi anche [installarla via cavo USB](phone-android.it.md#by-cable).

## Quale versione di Android e quali permessi servono?

Serve Android 8 o versioni successive. Chiede solo il permesso VPN, la fotocamera soltanto quando inquadri un codice QR e il permesso per installare i propri aggiornamenti. Non chiede mai contatti, posizione, file o messaggi ([spiegazione dei permessi](android-permissions.it.md)).

## Come lascio l’app della banca fuori dalla VPN?

Apri **Altro → App che usano la VPN** e disattiva l’app della banca nell’elenco. Puoi anche cercare le app per nome e lasciare fuori dalla VPN Android Auto, SMS/RCS o le chiamate Wi-Fi.

## Se non ha funzionato

- **Samsung blocca l’installazione.** Disattiva **Blocco automatico** in **Impostazioni → Sicurezza e privacy** durante l’installazione, poi riattivalo.
- **“Si è verificato un problema durante l’analisi del pacchetto.”** Controlla **Impostazioni → Informazioni sul telefono**: serve Android 8 o versioni successive. I telefoni più vecchi possono usare una VPN condivisa da un computer ([dettagli](tv-console-router.it.md)).
- **“L’app non è stata installata perché non è compatibile con il telefono.”** Prova l’APK `ARMv7` dalla pagina di download (oppure `x86-64` per un Chromebook o un emulatore).
- **È attiva un’altra VPN.** Android permette una sola VPN alla volta. Disconnetti prima l’altra app.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
