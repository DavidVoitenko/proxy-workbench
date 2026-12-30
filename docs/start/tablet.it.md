---
layout: guide
lang: it
title: "VPN per tablet: Android e iPad"
description: "Installa Workbench VPN su un tablet Android (Android 10 o successivo) oppure usa un’app gratuita dell’App Store con il nostro elenco pubblico su iPad."
entrance: open
order: 3.5
---

# VPN per tablet: Android e iPad

[English](tablet.md)

Sì, funziona anche sui tablet. Su un tablet Android (Android 10 o successivo) puoi usare direttamente la nostra app gratuita **Workbench VPN**. Su un iPad (iPadOS 15 o successivo) ti colleghi tramite un’app gratuita dell’App Store con il nostro elenco pubblico di server, oppure tramite un computer o un telefono Android.

**Il pulsante che ti serve: Connetti**

## Su un tablet Android

Ti serve Android 10 o successivo e nessun account.

1. Sul tablet apri la [pagina di download](https://proxyworkbench.com/download.it.html#android) e tocca il file Android (`.apk`). Prendi prima `ARM64`; se il tablet lo rifiuta, usa `ARMv7` (o `x86-64` su un Chromebook o un emulatore).
2. Apri il file scaricato. Consenti al browser di installare app quando te lo chiede, poi tocca **Installa**.
3. Apri **Workbench VPN**, tocca **Inizia**, poi **Connetti**.
4. Scegli **Ho capito, connetti** per includere anche i server gratuiti di sconosciuti, oppure **Senza server di altre persone** per saltarli.
5. Conferma la richiesta di autorizzazione VPN di Android ([Google](https://support.google.com/android/answer/9089766)).
6. Attendi **Connesso**, poi disattiva il permesso di installare app sconosciute per il browser nelle impostazioni di Android.

Per errori di installazione su Android (incluso **Blocco automatico** su Samsung), installazione via USB e opzioni extra, vedi [Apri i siti bloccati su un telefono Android](phone-android.it.md#does-not-install).

## Su un iPad

La nostra app non è sull’App Store. In alternativa, installa un’app gratuita di terze parti (creata fuori da questo progetto) e aggiungi il nostro elenco pubblico di server, controllato ogni 3 ore:

1. Installa **Hiddify Proxy & VPN** dall’[App Store](https://apps.apple.com/app/id6596777532) (sviluppatore Holistic Resilience, iPadOS 15.5 o successivo). Se non c’è nella tua regione, installa **Karing** dall’[App Store](https://apps.apple.com/app/id6472431552) (sviluppatore Supernova Nebula LLC, iPadOS 15.0 o successivo).
2. Apri la [pagina dei server](https://proxyworkbench.com/servers.it.html) sull’iPad e scorri fino a **Paesi**.
3. In Hiddify tocca **Hiddify** nella riga di un paese qualsiasi tranne il tuo, conferma **Vuoi aggiungere il profilo?** → **OK**, e premi **Tocca per connetterti**. In Karing tocca **Copia link** e importalo come indicato nella [guida per iPhone e iPad](iphone-without-computer.it.md#se-hiddify-non-è-nel-tuo-app-store).
4. Consenti la configurazione VPN quando iPadOS te lo chiede ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) e attendi **Connesso**.

Puoi collegare un iPad anche [tramite un computer](phone-iphone.it.md) o [da un telefono Android](android-hotspot-vpn.it.md).

## Da sapere

- I server gratuiti appartengono a sconosciuti e chi li gestisce vede quali siti apri. Vanno bene per siti e video, non per password, banca o documenti. Vedi [È sicuro?](is-it-safe.it.md).
- Per spostare i tuoi server tra dispositivi Android, usa **Altro → Passa a un altro telefono** (funziona anche sui tablet).
- I server gratuiti vanno e vengono. Per una connessione stabile ogni giorno, aggiungi [un tuo server](i-have-a-key.it.md) o [un tuo proxy](own-proxy.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
