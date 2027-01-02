---
layout: guide
lang: it
title: "L’hotspot Android non condivide la VPN"
description: "Perché il normale hotspot Android salta la VPN e come condividere Workbench VPN con un portatile, tablet, TV o console."
entrance: open
order: 2.2
---

# L’hotspot Android non condivide la VPN

[English](android-hotspot-vpn.md)

Android invia il traffico dell’hotspot direttamente al tuo operatore mobile e salta qualsiasi app VPN ([hotspot Android](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). Ecco perché i dispositivi collegati al tuo hotspot vedono il tuo solito indirizzo. Per farli passare dalla VPN, attiva **Condividi la VPN** in **Workbench VPN**.

Quando l’hotspot è attivo, **Workbench VPN** mostra questa riga nella schermata principale: **«Stai condividendo la connessione. Quei dispositivi passano fuori dalla VPN.»**

**Il pulsante che ti serve: Condividi la VPN** (su Android)

## Come condividere la VPN su Android

1. Connetti **Workbench VPN** tramite un server. La modalità senza server non permette di condividerla.
2. Attiva l’hotspot del telefono oppure collega entrambi i dispositivi alla stessa rete Wi-Fi.
3. Nella schermata principale tocca **Condividi la VPN con una TV** (oppure apri **Altro → Condividi la VPN**) e tocca **Condividi**. Compaiono un codice QR, **Indirizzo** e **Porta** (di solito la porta `8899`).
4. Collega l’altro dispositivo allo stesso hotspot o Wi-Fi e configuralo:
   - **Telefono o tablet:** inquadra il codice QR con la fotocamera. Si apre una pagina di configurazione con i passaggi e i pulsanti di copia. Su iPhone e iPad imposta **Impostazioni → Wi-Fi → i → Configura proxy → Automatico** con l’indirizzo `/proxy.pac` preso da quella pagina. Su un altro telefono Android con **Workbench VPN**, tocca **Connettiti tramite questo telefono**.
   - **Computer, TV o console:** apri le impostazioni di rete, scegli proxy manuale e inserisci **Indirizzo** e **Porta** mostrati sul telefono. Lascia vuoti nome utente e password.
5. Quando l’altro dispositivo apre davvero un sito tramite il proxy, il primo telefono chiede se è tuo. Tocca **Sì**.

Aprire la pagina di configurazione o `/proxy.pac` non fa comparire la richiesta di conferma. Ogni dispositivo autorizzato resta approvato solo per questa sessione.

## Cosa passa dalla VPN

- Tramite un’impostazione proxy (computer, iPhone, iPad, TV, console): browser, video e download passano dal telefono (solo TCP). La maggior parte dei giochi online su UDP e le app che ignorano il proxy lo aggirano.
- **Su un altro telefono Android con Workbench VPN:** tutte le app passano dal primo telefono, comprese chiamate e giochi su UDP se il server attivo supporta UDP.
- **Android TV o TV box:** conviene installare [Workbench VPN direttamente sulla TV](android-tv.it.md).

Altri dettagli e soluzioni ai problemi: [TV, console o router: da un telefono Android](tv-console-router.it.md#da-un-telefono-android).

## Quando finisci

1. Tocca **Disconnetti** accanto a un singolo dispositivo, oppure **Interrompi** su Android per fermarli tutti. La condivisione si ferma da sola anche se cade la VPN o il Wi-Fi.
2. Sull’altro dispositivo rimetti il proxy manuale o automatico su **No**, altrimenti resterà senza internet.

Non aprire la banca e non inserire password tramite server gratuiti di sconosciuti ([È sicuro?](is-it-safe.it.md)).

Per un secondo telefono, un computer via cavo USB, l’uso del telefono come proxy o i tre metodi per iPhone, vedi [Condividere la VPN del telefono con un altro telefono o computer](share-from-phone.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
