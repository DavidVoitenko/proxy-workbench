---
layout: guide
lang: it
title: "Condividi la VPN del telefono con un altro telefono o computer"
description: "Condividi una VPN Android con un secondo telefono, via cavo USB o come proxy, più tre metodi validi per iPhone."
entrance: open
order: 2.25
---

# Condividi la VPN del telefono con un altro telefono o computer

[English](share-from-phone.md)

Hai una VPN attiva sul telefono e vuoi condividerla con un secondo telefono o un computer, oppure hai provato a condividere da un iPhone e non ha funzionato.

## Da Android a un secondo telefono

1. Sul primo telefono Android connetti Workbench VPN tramite un server. La modalità di bypass diretto non permette la condivisione.
2. Attiva l’hotspot del telefono oppure collega entrambi i telefoni alla stessa rete Wi-Fi (non una rete ospiti).
3. Apri **Altro → Condividi la VPN** e tocca **Condividi**. Compaiono un codice QR, **Indirizzo** e **Porta** (di solito `8899`).
4. Sul secondo telefono inquadra il codice QR:
   - Android con Workbench VPN: tocca **Connettiti tramite questo telefono**. Tutte le app passano dal primo telefono, comprese chiamate e giochi su UDP quando il server supporta UDP.
   - iPhone: apri la pagina di configurazione, copia l’indirizzo `/proxy.pac`, poi apri Impostazioni → Wi-Fi → i → Configura proxy → Automatico e incollalo in URL (oppure inserisci **Indirizzo** e **Porta** manualmente).
   - Android senza app: apri le impostazioni di questa rete Wi-Fi, scegli un proxy manuale e inserisci **Indirizzo** e **Porta**.
5. Prova ad aprire un sito sul secondo telefono. Tocca **Sì** sul primo telefono Android e ricarica la pagina sul secondo.

Con le impostazioni proxy manuali o `/proxy.pac`, le app che ignorano il proxy possono esporre il tuo indirizzo. Ripristina le impostazioni proxy precedenti quando hai finito.

## Da Android a un computer via USB o Wi-Fi

L’[hotspot Android e il tethering USB](https://support.google.com/android/answer/9059108) standard saltano le app VPN ([VpnService](https://developer.android.com/reference/android/net/VpnService)). Usa invece **Condividi la VPN**:

1. Connetti Workbench VPN tramite un server sul telefono Android.
2. Per il cavo USB (Windows, Linux o macOS se l’Ethernet USB è supportato), collega prima un cavo dati e attiva il tethering USB nelle impostazioni di rete Android. Per l’uso wireless attiva l’hotspot o usa lo stesso Wi-Fi.
3. Apri **Altro → Condividi la VPN** e tocca **Condividi**. L’app mostra **Indirizzo**, **Porta** locali (di solito `8899`) e il link `/proxy.pac`.
4. Sul computer imposta quell’URL `/proxy.pac` oppure un proxy HTTP/HTTPS manuale con **Indirizzo** e **Porta** (nome utente e password vuoti): Windows (Impostazioni → Rete e Internet → Proxy), macOS (Impostazioni di Sistema → Rete → Dettagli → Proxy), impostazioni di rete Linux o un singolo programma.
5. Apri un sito qualsiasi sul computer e tocca **Sì** sul telefono Android.

Solo le app che usano il proxy inviano traffico TCP tramite il telefono. I giochi che usano UDP e le app che ignorano il proxy possono esporre il tuo indirizzo. Ripristina le impostazioni proxy precedenti quando hai finito. Se la condivisione si ferma, il telefono prova a riprenderla appena torna la VPN. Un nuovo indirizzo hotspot può richiedere una nuova approvazione.

## Tre metodi se hai un iPhone

L’[Hotspot personale](https://support.apple.com/en-us/111785) di iOS condivide direttamente i dati mobili e non passa le app VPN di terze parti agli altri dispositivi. Usa invece uno di questi tre metodi:

1. Attiva l’Hotspot personale sull’iPhone solo per internet ed esegui [Proxy Workbench sul computer](connect.it.md) o [Workbench VPN su Android](phone-android.it.md).
2. Esegui [Proxy Workbench su un computer](phone-iphone.it.md) sullo stesso Wi-Fi e condividi la VPN con l’iPhone e altri dispositivi (oppure usa un [gateway domestico su Linux](home-gateway.it.md)).
3. Configura la connessione al [tuo server](i-have-a-key.it.md) su un [router](home-router.it.md) e verifica la connessione su ogni dispositivo.

## Se non ha funzionato

- Il telefono Android non chiede di autorizzare. Attiva il tethering USB o l’hotspot prima di toccare **Condividi** ed evita reti Wi-Fi ospiti che isolano i dispositivi.
- Niente internet dopo l’interruzione. Ripristina le impostazioni proxy precedenti sul secondo telefono o computer.
- Nota sulla privacy. Non inserire password e non aprire servizi bancari tramite server gratuiti di sconosciuti ([Quanto è sicuro?](is-it-safe.it.md)).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
