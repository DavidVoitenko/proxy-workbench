---
layout: guide
lang: it
title: "Passa l’app senza internet"
description: "Dai l’app e i tuoi server a una persona vicina: via Wi-Fi, con codici o su una chiavetta USB."
entrance: open
order: 11
---

# Passa l’app senza internet

[English](without-internet.md)

L’altra persona non riesce ad aprire la pagina di download. Puoi passarle tu l’app e i server funzionanti.

> **Qualcuno ti passa l’app?** Accettala solo da una persona che conosci. Un programma ricevuto da uno sconosciuto può fare qualsiasi cosa sul tuo dispositivo.

**Il pulsante che ti serve: Condividi l'app**

## Siete nella stessa stanza: via Wi-Fi

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutti i metodi e le impostazioni**, poi **Condividi l'app**. Apri **GitHub non si apre?** e premi **Passala senza internet**.
3. In **Aggiungi l’app per**, scegli il sistema dell’altro dispositivo.
4. Premi **Condividi via Wi-Fi**. Vedrai un codice QR e un numero.
5. L’altra persona si collega alla stessa rete Wi-Fi, inquadra il codice QR con la fotocamera e apre la pagina. Il browser potrebbe avvisare che il certificato della pagina non è valido: è normale, la pagina è sul tuo computer. Poi inserisce il numero.
6. Da quella pagina scarica l’app e la apre.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Codice e numero da usare sull’altro dispositivo" width="440">

Con un telefono Android è più semplice: tocca **Altro**, poi **Condividi l’app**, **GitHub non si apre?** e **Condividi via Wi-Fi**. Il Wi-Fi non deve essere collegato a internet: basta l’hotspot di un telefono.

## La porti su una chiavetta USB

1. Scarica l’app per l’altro computer dalla [pagina dei download](https://davidvoitenko.github.io/proxy-workbench/download.it.html). [Confronta il checksum](../program/download-warnings.md#step-2-compare-the-checksum) e copia il file sulla chiavetta.
2. Apri Proxy Workbench, scegli **Internet**, poi **Tutti i metodi e le impostazioni** e **Condividi l'app**. Apri **GitHub non si apre?**, premi **Passala senza internet** e scegli i server in **Quali server dare**.
3. Premi **Crea un file**. Vedrai un file con nome che finisce in `.pwopen` e una password.
4. Copia il file sulla chiavetta. Scrivi la password su un foglio e conservala separatamente.
5. Sull’altro computer, copia entrambi i file dalla chiavetta e [apri l’app in sicurezza](../program/download-warnings.md#step-3-open-the-file).
6. Nell’app sull’altro computer, apri lo stesso percorso: **Condividi l'app → GitHub non si apre? → Passala senza internet**. Premi **Ho ricevuto un file**, scegli il file che finisce in `.pwopen` e inserisci la password.
7. Premi **Verifica il file**, poi **Aggiungi i server e salva i file**. Infine premi **Connetti**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: File salvato e password mostrata dall’app -->

**Da sapere.** Chi riceve i tuoi server li usa come fai tu. Passali solo a persone fidate.

## Se non ha funzionato

- **Non trovi il file salvato.** Premi **Copia** accanto al percorso. Su Mac, nel Finder premi Cmd+Shift+G e incolla il percorso. Su Windows, incollalo nella barra degli indirizzi di una cartella, cancella il nome del file in fondo e premi Invio.
- **Sull’altro computer compare un messaggio che dice che manca una parte dell’app.** Probabilmente l’ha rimossa un antivirus: [ecco cosa fare](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Oppure premi **Prendilo da un file** e scegli il file `.pwopen`, se avevi incluso l’app per quel sistema.
- **La password non viene accettata.** Confrontala con quella sul foglio, un gruppo alla volta. Non contiene mai le lettere I, L, O o U.
- **Il browser avvisa che il certificato della pagina non è valido.** È normale: la pagina è sul tuo computer. Controlla il numero.
- **L’altra persona ha un iPhone.** Vedi [Collegare un iPhone](phone-iphone.it.md).

Non ha funzionato? Chiedi a un’IA o scrivi all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
