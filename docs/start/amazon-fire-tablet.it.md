---
layout: guide
lang: it
title: "VPN su un tablet Amazon Fire"
description: "Controlla se il tuo tablet Fire ha Fire OS 7 o una versione precedente, poi installa Workbench VPN o usa un proxy Wi-Fi."
entrance: open
order: 3.7
---

# VPN su un tablet Amazon Fire

[English](amazon-fire-tablet.md)

I tablet Amazon Fire non includono Google Play e le versioni più vecchie di Fire OS non sono adatte a Workbench VPN (app Android).

## Controlla la versione di Fire OS

Apri **Impostazioni → Opzioni dispositivo → Aggiornamenti di sistema** per vedere la versione di Fire OS (vedi l’[elenco dei modelli di tablet Amazon](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (basato su Android 11, API 30) soddisfa il requisito di versione Android. Tra gli esempi ci sono Fire 7 (12ª generazione, 2022), Fire HD 8 (12ª generazione, 2022 e 2024), Fire HD 10 (13ª generazione, 2023) e Fire Max 11 (13ª generazione, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (basato su Android 9) va bene anche questo.
- Fire OS 6 (basato su Android 7.1) o precedente: Workbench VPN richiede Android 8 o successivo e non si installa. Usa un proxy Wi-Fi da un [telefono](share-from-phone.it.md) o da un [computer](tv-console-router.it.md), oppure un [router](home-router.it.md).

## Installa l’app Android su Fire OS 7+

1. Apri Silk Browser sul tablet, vai alla [pagina di download](https://proxyworkbench.com/download.it.html#android) e scarica il file `.apk` `ARM64`. Se il tablet si rifiuta di installarlo, prova `ARMv7`.
2. Apri **Impostazioni → Sicurezza e privacy → App da origini sconosciute** (o Installa app sconosciute).
3. Consenti a Silk Browser (o all’app File con cui aprirai l’`.apk`) di installare app.
4. Apri il file `.apk` scaricato e tocca **Installa**.
5. Torna alla stessa impostazione del passo 2 e disattiva di nuovo il permesso.
6. Apri Workbench VPN, tocca **Inizia**, poi **Connetti**, e conferma la richiesta della VPN.

I server gratuiti appartengono a sconosciuti, che possono vedere quali siti visiti. Evita la banca e le password su quei server ([Quanto è sicuro?](is-it-safe.it.md)).

## Se non ha funzionato

- **«Si è verificato un problema durante l’analisi del pacchetto.»** Il più delle volte il tablet ha Fire OS 6 o precedente (Android 7.1 o precedente), oppure il download non è completo. Elimina il file e controlla prima la versione di Fire OS.
- Errore di architettura errata. Prova il file `.apk` `ARMv7` dalla stessa pagina di download.
- Avviso su uno sviluppatore sconosciuto. È normale fuori dall’Amazon Appstore. Se l’avviso parla di malware o virus, fermati e non disattivare i controlli di sicurezza.
- Ti serve un’altra opzione. Condividi la VPN tramite proxy Wi-Fi da un [computer](tv-console-router.it.md) o da un [telefono Android](share-from-phone.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
