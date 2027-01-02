---
layout: guide
lang: it
title: "Fire TV Stick: installa la nostra app VPN"
description: "Installa Workbench VPN su una Fire TV con Fire OS 7 o successivo, usala con il telecomando e rimuovila."
entrance: open
order: 20.6
---

# Fire TV Stick: installa la nostra app VPN

[English](fire-tv.md)

**Il pulsante che ti serve: Connetti**

## Va bene per la mia Fire TV

Apri Impostazioni → La mia Fire TV (o Dispositivo e software) → Informazioni e guarda la versione del sistema.

- **Fire OS 7 o successivo:** puoi installare l’app. Secondo l’[elenco di Amazon](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) sono inclusi Fire TV Stick 4K (2023), 4K Max (2023) e 4K Plus (2025). Vanno bene anche Stick di 3ª generazione, Stick Lite e la prima 4K Max.
- **Fire OS 6 o precedente:** non si installa, perché la nostra app richiede Android 8 e [Fire OS 6 è basato su Android 7.1](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** il nostro file Android non si installa su questo sistema. Ne fanno parte, ad esempio, 4K Select e le chiavette del 2026: vedi [l’elenco](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Se non è compatibile, usa un cavo HDMI da un computer o un [router con un tuo server](tv-console-router.it.md#per-chi-se-ne-intende-un-router).

## Installa la nostra app Android

1. Apri Impostazioni → La mia Fire TV → Informazioni, seleziona il nome del dispositivo e premi il pulsante centrale 7 volte. Compaiono le Opzioni sviluppatore.
2. Dall’Amazon Appstore installa un’app che scarica file da un indirizzo, come Downloader.
3. In Opzioni sviluppatore [consenti app da origini sconosciute](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (o Installa app sconosciute) per quell’app.
4. In quell’app apri la [pagina di download](https://proxyworkbench.com/download.it.html) e scarica il file `android-armv7.apk` ([quale file](../phone/personal-vpn-android.md#which-file-to-take)). Se la Fire TV lo rifiuta, scarica `android-arm64.apk`.
5. Installalo, apri **Workbench VPN** e disattiva di nuovo il permesso del passaggio 3.
6. Premi **Connetti**, scegli **Ho capito, connetti** (anche server di altre persone) o **Senza server di altre persone**, e accetta la richiesta VPN.

Non inserire password e non aprire la banca tramite server di sconosciuti.

## Il telecomando nella nostra app Android

- Le frecce spostano il contorno luminoso, il pulsante centrale conferma, Indietro torna alla schermata precedente.
- Premi giù sotto l’ultima riga per raggiungere **Home**, **Paesi** e **Altro**.
- Una TV non ha la fotocamera, quindi non puoi inquadrare il codice QR del tuo server.
- Se l’app dice che Android non ha mostrato la finestra di permesso, la VPN non può avviarsi. Disattiva un’altra VPN impostata come sempre attiva; se non basta, usa il cavo o il router.

## Rimuovi l’app

Premi **Disconnetti**, poi sulla Fire TV apri Impostazioni → Applicazioni → Gestisci applicazioni installate → Workbench VPN → [Disinstalla](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
