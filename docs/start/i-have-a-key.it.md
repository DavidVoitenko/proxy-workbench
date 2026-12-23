---
layout: guide
lang: it
title: "Per chi se ne intende: collega il tuo server"
description: "Incolla il link del tuo server, VLESS, Shadowsocks, Trojan e altri, e connettiti."
entrance: expert
order: 30
---

# Per chi se ne intende: collega il tuo server

[English](i-have-a-key.md)

Non ti serve per iniziare: [un pulsante](connect.it.md) trova da solo server gratuiti. Hai comprato una VPN? Usa l’app di quel servizio. Questa pagina è per chi gestisce un server.

Un server ti dà un link che inizia con `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://` o `wireguard://`. Un link che inizia con `https://` può contenere più server. Non hai ancora un server? [L’app te ne configura uno](own-server.it.md).

**Il pulsante che ti serve: Verifica e connetti**

## Cosa fare

1. Copia tutta la riga, dalla prima lettera all’ultima.
2. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Premi **Ho un proxy personale**. Il campo che si apre accetta anche i link di un server.
4. Incolla la riga. L’app ti dice che cosa ha riconosciuto.
5. Premi **Verifica e connetti**. La prima volta l’app scarica anche una parte mancante, circa 20 MB.
6. Quando vedi **Sei connesso**, apri il sito che prima non si apriva.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Il campo con un link incollato e il pulsante Verifica e connetti" width="440">

**Da sapere.** L’azienda che ospita il tuo server vede dove passa il traffico. Il link dà accesso al tuo server: tienilo per te.

## Più server

- Puoi incollarne quanti vuoi. L’app usa il più veloce e passa al successivo se smette di funzionare.
- I tuoi server vengono sempre prima di quelli gratuiti.
- Un link `https://` mostra anche quanto traffico resta e quando scade, se il server fornisce queste informazioni.
- Vuoi trasferirli sul telefono? Leggi [Android](phone-android.it.md) e [iPhone](phone-iphone.it.md).

## Se non ha funzionato

- **L’app non riconosce la riga.** Manca una parte. Copiala di nuovo.
- **È un file o un’immagine con un codice quadrato.** Su un telefono Android, premi **Altro**, poi **Il mio proxy** e **Inquadra un codice QR**. Sul computer incolla il link come testo. Un file con estensione `.pwopen` si apre nello stesso punto: premi **Cos'altro posso usare?**, poi **Apri il file**.
- **Nessun server ha risposto.** Il server è spento o bloccato sulla tua rete. Controllalo nel pannello dell’azienda di hosting oppure [configuralo di nuovo](own-server.it.md).
- **Il server non ti lascia entrare.** Il link non è più aggiornato. Prendine uno nuovo dal server.
- **Hai un proxy con nome utente e password.** Leggi [Il mio proxy](own-proxy.it.md).

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
