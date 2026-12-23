---
layout: guide
lang: it
title: "Collegare un iPhone"
description: "Passa una chiave dal computer all’iPhone inquadrando un codice."
entrance: open
order: 6
---

# Collegare un iPhone

[English](phone-iphone.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Serve una versione successiva alla 3.3.3.** Il numero è in fondo alla pagina dell’app. Se nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases) non c’è niente di più recente, questi pulsanti non sono ancora nell’app.
<!-- {% endcomment %} -->

**Senza [una chiave](i-have-a-key.it.md) un iPhone non si può collegare.** Proxy Workbench non ha una sua app per iPhone. Il computer mostra un codice e un’app dell’App Store lo legge. Dopo, il telefono funziona senza il computer.

**Il pulsante che ti serve: Mostra codice QR**

## Cosa fare

1. Sull’iPhone installa un’app dell’[elenco qui sotto](#quale-app-installare). Confronta il nome dello sviluppatore: ci sono imitazioni.
2. Sul computer apri Proxy Workbench. Scegli **Internet aperto**, poi **Il telefono e altre persone** e **Connetti un telefono**.
3. In **App sul telefono** scegli la stessa app dall’elenco per iPhone. In **Chiave** scegli la tua chiave.
4. Premi **Mostra codice QR**. Compare un quadrato bianco e nero.
5. Apri l’app sul telefono, tocca il segno più e scegli di scansionare un codice. Inquadra il quadrato con la fotocamera.
6. Attiva la connessione in quell’app. L’iPhone chiede se può aggiungere una configurazione VPN. Dai il permesso.
7. Apri il sito che prima non si apriva.

<!-- screenshot: ../assets/screenshots/open/phone-qr.it.png | alt: Il computer mostra un codice QR con una chiave per il telefono -->

## Quale app installare

- **Hiddify Proxy & VPN**, sviluppatore Holistic Resilience. Gratuita, scansiona il codice.
- **Happ - Proxy Utility**, sviluppatore Flyfrog LLC. Gratuita, scansiona il codice.
- **Streisand**, sviluppatore ARCADIA ODYSSEY INC. Gratuita, scansiona il codice.
- **Shadowrocket**, sviluppatore Shadow Launch Technology Limited. $2.99, scansiona il codice. C’è anche nell’App Store russo.
- **Karing**, sviluppatore Supernova Nebula LLC. Gratuita, la chiave si incolla. C’è anche nell’App Store russo.

È quello che mostravano l’App Store americano e quello russo il 22 dicembre 2026. Il prezzo è quello americano.

> Il codice è la tua chiave. Non mostrarlo a estranei e non pubblicarne una foto. Queste app le fanno altre persone e questo progetto non le controlla.

## Se non ha funzionato

- **Non c’è nessun codice.** Per Karing il computer non lo mostra. Mandati la chiave, per esempio via email, e copiala sull’iPhone. In Karing apri le impostazioni, aggiungi una configurazione, incolla la chiave, torna indietro e connettiti.
- **Non hai un computer.** Copia la chiave sull’iPhone e incollala allo stesso modo in una di queste app.
- **Nell’App Store questa app non c’è.** Prendine un’altra dall’elenco.
- **Un’app gratuita chiede subito soldi.** Probabilmente è quella sbagliata. Confronta lo sviluppatore.
- **«Chiavi non supportate da questa app».** Scegli un’altra app o un’altra chiave.
- **Il telefono si connette, ma i siti non si aprono.** Prova un’altra chiave. Se si aprono solo banche e servizi pubblici, leggi [Si aprono solo pochi siti consentiti](allowed-sites-only.it.md).

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
