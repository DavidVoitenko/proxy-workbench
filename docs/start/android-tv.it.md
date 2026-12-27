---
layout: guide
lang: it
title: "Android TV, Google TV, box TV, Apple TV, Samsung e LG"
description: "Come installare l’app su Android TV, Google TV e Fire TV e cosa funziona su Apple TV, Samsung e LG."
entrance: open
order: 20
---

# Android TV, Google TV, box TV, Apple TV, Samsung e LG

[English](android-tv.md)

Su Android TV, Google TV, box TV e Fire TV (dove si possono installare file APK), l’app si installa direttamente sulla TV. Per le TV senza Android e Apple TV, usa un router, il mirroring dello schermo intero, un cavo HDMI o un’impostazione proxy, se disponibile.

Non sai quale sistema ha la tua TV? [Quale metodo è adatto alla mia TV](tv-brands.it.md). Per una Fire TV Stick vedi [Fire TV](fire-tv.it.md) (richiede Fire OS 8 o successivo). Per Tizen e webOS vedi [Samsung e LG](tv-samsung-lg.it.md).

**Il pulsante che ti serve: Connetti**

## Su Android TV, Google TV, un box o Fire TV

Serve Android 10 o successivo. Scegli `android-arm64.apk`. Se la TV non lo accetta, scegli `android-armv7.apk`. Vedi [quale file scegliere](../phone/personal-vpn-android.md#which-file-to-take).

### Come trasferire l’APK sulla TV

- **Con un browser o Downloader sulla TV.** Apri un browser o l’app Downloader sulla TV, vai alla [pagina di download](https://proxyworkbench.com/download.it.html) e scarica l’APK per Android.
- **Con una chiavetta USB.** Scarica l’APK su un computer, copialo su una chiavetta USB, collegala alla TV e apri il file con un file manager.
- **Da un telefono Android con Condividi via Wi-Fi.** Sul telefono apri **Workbench VPN**, tocca **Altro → Condividi l’app → GitHub non si apre? → Condividi via Wi-Fi**. Nel browser della TV o in Downloader, collegati alla stessa rete Wi-Fi, apri l’indirizzo mostrato sul telefono, inserisci il codice e scarica l’APK anche senza internet.

### Consentire l’installazione e connettersi con il telecomando

I nomi dei menu cambiano leggermente a seconda della versione del sistema.

- Su Android TV e Google TV apri Impostazioni → Sistema → Informazioni (sulle versioni precedenti di Android TV: Impostazioni → Preferenze del dispositivo → Informazioni), seleziona Build del sistema operativo Android TV (o Build) e premi OK 7 volte per sbloccare le Opzioni sviluppatore. Poi apri Impostazioni → App → Sicurezza e limitazioni (oppure Accesso speciale alle app → Installa app sconosciute) e autorizza il browser, Downloader o il file manager.
- Su Fire TV apri Impostazioni → La mia Fire TV (o Dispositivo e software) → Informazioni, premi Seleziona 7 volte sul nome del dispositivo per sbloccare le Opzioni sviluppatore, premi Indietro, apri Opzioni sviluppatore e attiva Installa app sconosciute (o App da origini sconosciute) per Downloader o il browser.

1. Installa l’APK e apri **Workbench VPN** dall’elenco delle app della TV.
2. Un contorno luminoso indica l’elemento selezionato. All’inizio è selezionato il grande pulsante **Connetti**: premi **OK**.
3. Usa le frecce per scegliere **Ho capito, connetti** o **Senza server di altre persone**, poi conferma la richiesta di autorizzazione VPN di Android. Indietro torna alla schermata precedente; premendo giù sotto l’ultima riga raggiungi le schede in basso.
4. Dopo l’installazione, disattiva per il browser o Downloader il permesso di installare app sconosciute.
5. Per avviare la VPN insieme alla TV dopo un riavvio, apri **Altro → Attiva automaticamente** e attiva VPN sempre attiva nelle impostazioni di Android.

Quando l’app funziona direttamente sulla TV, negozio, video, download e app passano dalla VPN. Le app disattivate in **Altro → App che usano la VPN** si collegano direttamente. I giochi online tramite UDP funzionano se il server scelto supporta UDP.

Se non vuoi installare l’app, Android TV e Google TV offrono anche un proxy manuale in Impostazioni → Rete e Internet → la tua rete Wi-Fi → Impostazioni proxy → Manuale. Condividi la connessione da un telefono o un computer come descritto in [una TV, una console o un router](tv-console-router.it.md), anche se installare direttamente l’app è preferibile.

## TV senza Android: Samsung, LG e altre

La maggior parte delle TV Samsung domestiche (Tizen) e LG (webOS) non ha un’impostazione proxy nel menu di rete: sono disponibili solo IP e DNS. Un proxy manuale è presente solo su alcuni modelli più vecchi o commerciali.

- **Apple TV (tvOS).** I modelli Apple TV per uso domestico non hanno un menu per il proxy manuale nelle impostazioni Wi-Fi o Rete (su tvOS i proxy si impostano solo con profili di configurazione MDM o Apple Configurator). Usa un’app VPN gratuita dall’App Store (tvOS 17 o successivo), il gateway di casa, un router, il mirroring a schermo intero tramite AirPlay oppure un cavo HDMI. Vedi [Apple TV tramite VPN](apple-tv.it.md).
- **Se la TV ha un’impostazione proxy.** Condividi la VPN da un telefono Android (**Altro → Condividi la VPN**) o da un computer (**Tutti i metodi e le impostazioni → Connetti un telefono, una TV, una console o un router → TV e console**). Inserisci indirizzo e porta nel menu proxy della TV, lascia vuoti nome utente e password e tocca **Sì** (su Android) o premi **Sì, consenti** (sul computer). Tramite proxy, negozio, video e download passano dalla VPN (solo TCP); i giochi online tramite UDP e le app che ignorano il proxy della TV lo aggirano. Quando interrompi la condivisione, disattiva il proxy sulla TV per ripristinare internet.
- **Cavo HDMI o mirroring dello schermo intero.** Collega alla TV con un cavo HDMI un computer con Proxy Workbench e avvia il video sul computer. Il pulsante di trasmissione o AirPlay nel lettore video non serve perché la TV carica il video da sola, senza passare dalla VPN. Proietta invece tutto lo schermo (alcuni servizi a pagamento vietano il mirroring).
- **Gateway di casa su Linux.** Se hai un computer Linux sempre acceso collegato al router con un cavo Ethernet e con Docker, puoi avviare [VPN per tutta la casa](home-gateway.it.md) e inserire solo IP, Gateway e DNS su una TV Samsung, LG o Apple TV senza toccare il router.
- **Un router.** Un router con WireGuard o OpenClash e [un tuo server](i-have-a-key.it.md) funziona anche a computer spento. Vedi [una TV, una console o un router](tv-console-router.it.md).

## Se non ha funzionato

- **L’APK non si installa.** Prova `android-armv7.apk` e controlla che il dispositivo abbia Android 10 o successivo.
- **Il box non mostra la richiesta di autorizzazione VPN di Android.** Alcuni box TV rimuovono questa finestra e l’app lo segnala. Usa invece un cavo HDMI o un router.
- **Samsung, LG o Apple TV non ha un menu proxy.** È normale sui modelli domestici Tizen, webOS e tvOS. Usa un router, il mirroring dello schermo intero o un cavo HDMI.
- **La TV ha perso internet dopo aver interrotto la condivisione.** Disattiva il proxy manuale nelle impostazioni di rete della TV.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
