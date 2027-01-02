---
layout: guide
lang: it
title: "Apple TV tramite VPN"
description: "Configura la VPN su Apple TV (tvOS 17 o successivo) con un’app gratuita dell’App Store per il tuo server, oppure usa il gateway di casa su Linux senza installare app."
entrance: open
order: 20.8
---

# Apple TV tramite VPN

[English](apple-tv.md)

La nostra app non funziona su Apple TV. Hai due opzioni principali: installare un’app VPN gratuita di terze parti su Apple TV (tvOS 17 o successivo) in cui aggiungere il tuo server o il nostro elenco pubblico, oppure avviare il nostro [gateway di casa](home-gateway.it.md) su un computer Linux collegato via cavo senza installare nulla su Apple TV.

## 1. App gratuita dell’App Store su Apple TV (tvOS 17 o successivo)

### Lo stesso profilo sing-box che hai su iPhone o iPad

1. Installa [sing-box](https://apps.apple.com/app/sing-box-mt/id6785326793) dall’App Store su entrambi i dispositivi. Servono tvOS 17 o successivo, iOS o iPadOS 15 o successivo e la stessa versione dell’app su entrambi i dispositivi. La disponibilità dipende dal tuo App Store.
2. Sul telefono o sul tablet, [aggiungi il profilo con cambio automatico](iphone-auto-switch.it.md). Puoi inquadrare il codice in **Telefono e altri dispositivi → iPhone e Apple TV** sul computer. Salva il profilo e controlla che Aggiornamento automatico sia attivo.
3. Collega entrambi i dispositivi alla stessa rete di casa. Per il trasferimento, sing-box chiede di disattivare la VPN su entrambi: durante quel momento il traffico può passare direttamente. Rimanda il trasferimento se ti serve una protezione continua. Tieni sing-box aperto sul telefono o tablet sbloccato.
4. In sing-box su Apple TV scegli Nuovo profilo → Importa da iPhone o iPad → Seleziona dispositivo. Scegli il tuo dispositivo, conferma la richiesta sul telefono o tablet e seleziona il profilo sulla TV. Se il dispositivo non compare, controlla l’accesso alla rete locale per sing-box e verifica di non essere nella rete ospiti.
5. Seleziona il profilo importato su Apple TV, avvia la VPN, accetta la richiesta di tvOS e apri l’app che ti serve. Se avevi messo in pausa la VPN sul telefono o sul tablet, riattivala. Da ora la TV si connette senza telefono né computer. Per disconnetterti, disattiva la VPN in sing-box sulla TV.

[Pagina ufficiale di sing-box](https://sing-box.sagernet.org/en/docs/clients/apple/) · [Importazione su tvOS](https://sing-box.sagernet.org/en/docs/clients/apple/features/) · [Schermata di scelta del dispositivo](https://github.com/SagerNet/sing-box-for-apple/blob/dev/ApplicationLibrary/Views/Profile/ImportProfileView.swift)

### Altre app gratuite

Da [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes), Apple TV HD e Apple TV 4K supportano app VPN native. Puoi provare anche queste app gratuite (realizzate fuori da questo progetto). La disponibilità dipende dal tuo App Store:

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), sviluppatore Supernova Nebula LLC, tvOS 17.0 o successivo).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), sviluppatore Flyfrog LLC, tvOS 17.6 o successivo).

Passaggi:

1. Apri l’App Store su Apple TV e installa **Karing** o **Happ - Proxy Utility for TV**. Controlla il nome dello sviluppatore per non installare un’app simile.
2. Prepara un link per [il tuo server](i-have-a-key.it.md), oppure copia un link di un paese dalla [pagina dei server](https://proxyworkbench.com/servers.it.html).
3. Segui la schermata di importazione dell’app (da telefono o da indirizzo web) per aggiungere il link su Apple TV.
4. Avvia la connessione e accetta la richiesta VPN di tvOS.

I server gratuiti dell’elenco pubblico appartengono a sconosciuti che vedono quali siti vengono aperti: non accedere ad account sensibili o alla banca tramite loro ([È sicuro?](is-it-safe.it.md)).

## 2. Gateway di casa su Linux (nessuna app su Apple TV)

Funziona su qualsiasi modello di Apple TV, anche sui più vecchi, senza modificare il router. Ti serve un computer Linux sempre acceso, collegato al router con un cavo Ethernet e con Docker avviato. Prima controlla [se fa per me](home-gateway.it.md#fa-al-caso-mio).

1. Avvia il container ed esegui il comando `steps` da [VPN per tutta la casa](home-gateway.it.md#configurazione).
2. Su Apple TV apri **Impostazioni → Rete** e seleziona la connessione **Wi-Fi** o **Ethernet**.
3. Apri **Configura IP**, scegli **Manuale** e inserisci l’indirizzo IP del dispositivo, la subnet mask e il router (indirizzo del container) mostrati da `steps`.
4. Apri **Configura DNS**, scegli **Manuale** e inserisci l’indirizzo del container.
5. Disattiva IPv6 nelle impostazioni del router per evitare che il traffico aggiri il gateway solo IPv4 ([controlla IPv6](home-gateway.it.md#controlla-ipv6)).

Per riportare Apple TV alla connessione normale, rimetti **Configura IP** e **Configura DNS** su **Automatico**.

## Altri modi

- **Mirroring AirPlay dell’intero schermo:** attiva la VPN su Mac, iPhone o iPad e condividi l’intero schermo su Apple TV ([Apple AirPlay](https://support.apple.com/en-us/102661)). Il pulsante AirPlay dentro un lettore video salta la VPN perché Apple TV scarica il video da sé.
- **Cavo HDMI o router:** collega un computer via HDMI oppure configura un [router con un tuo server](tv-console-router.it.md#per-chi-se-ne-intende-un-router).

I modelli domestici di Apple TV non hanno un menu proxy manuale nelle impostazioni Wi-Fi; su tvOS i proxy manuali richiedono profili di configurazione MDM.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
