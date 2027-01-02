---
layout: guide
lang: it
title: "VPN su Chromebook: proxy o app Android"
description: "Connetti un Chromebook tramite il proxy di un telefono o un computer, oppure installa Workbench VPN via Linux e ADB su un dispositivo non gestito."
entrance: open
order: 3.6
---

# VPN su Chromebook: proxy o app Android

[English](chromebook.md)

Vuoi una VPN su un Chromebook, ma ChromeOS non installa i file `.apk` con un semplice tocco come un telefono Android.

## Metodo più semplice: proxy da un telefono o computer

Non servono Linux né opzioni sviluppatore ([impostazioni Wi-Fi di ChromeOS](https://support.google.com/chromebook/answer/1047420)):

1. Avvia la condivisione da un [telefono Android](share-from-phone.it.md) o da un [computer](tv-console-router.it.md) sulla stessa rete Wi-Fi (non una rete ospiti).
2. Sul Chromebook fai clic sull’orologio in basso a destra → Impostazioni → Rete → Wi-Fi → nome della tua rete.
3. Espandi Proxy. Per la configurazione automatica, incolla il link completo `/proxy.pac` se la schermata di condivisione ne mostra uno, poi vai al passaggio 5.
4. Per la configurazione manuale, seleziona Usa lo stesso proxy per tutti i protocolli. Inserisci **Indirizzo** e **Porta** mostrati sul telefono Android o sul computer, lasciando vuoti nome utente e password.
5. Apri un sito e tocca **Sì** sul telefono Android oppure premi **Sì, consenti** sul computer.

Le app che ignorano il proxy possono esporre il tuo indirizzo. Quando finisci, ripristina le impostazioni proxy precedenti.

## Installa l’app Android tramite Linux e ADB

Su un Chromebook personale (non gestito) che supporta le [app Android](https://support.google.com/chromebook/answer/7021273) e [Linux](https://support.google.com/chromebook/answer/9145439), puoi installare Workbench VPN tramite [debug ADB](https://chromeos.dev/en/android-environment/deploying-apps):

Prima di attivare ADB, fai una copia di backup dei file locali. Disattivarlo in seguito potrebbe richiedere un ripristino di fabbrica (Powerwash).

1. Apri Impostazioni → Sviluppatori → Ambiente di sviluppo Linux e seleziona Attiva.
2. In Ambiente di sviluppo Linux, apri Sviluppa app Android e attiva Debug ADB. Il Chromebook si riavvia.
3. Scarica il file `.apk` dalla [pagina di download](https://proxyworkbench.com/download.it.html#android): scegli `x86-64` per i Chromebook Intel/AMD oppure `ARM64` per i Chromebook ARM. Salvalo in File Linux.
4. Nel terminale Linux installa il pacchetto `adb` se necessario. Esegui `adb connect arc`, conferma la richiesta ed esegui `adb install filename.apk`.
5. Apri Workbench VPN dal menu delle app, tocca **Inizia** e **Connetti**.

I Chromebook scolastici o aziendali spesso bloccano sia le modifiche al proxy sia ADB.

## Se non ha funzionato

- L’opzione ADB manca o è disattivata. I Chromebook scolastici o aziendali gestiti disattivano ADB locale; usa il proxy se consentito, oppure un [router con un tuo server](home-router.it.md).
- L’app non si installa. Assicurati che il file corrisponda al processore (`x86-64` o `ARM64`).
- Nota sulla privacy. Non inserire password e non aprire la banca tramite server gratuiti di sconosciuti ([Quanto è sicuro?](is-it-safe.it.md)).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
