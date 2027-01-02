---
layout: guide
lang: it
title: "Una VPN gratuita con proxy gratuiti"
description: "L’app trova proxy gratuiti, li prova sui tuoi siti e si connette a uno che funziona."
entrance: open
order: 11
---

# Una VPN gratuita con proxy gratuiti

[English](free-proxies-vpn.md)

Quando non trova niente di meglio, il pulsante **Connetti** prova già i proxy gratuiti. Usa questa pagina se vuoi proprio quelli, per esempio per un solo sito.

**Il pulsante che ti serve: Trova e connetti**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutti i metodi e le impostazioni**, poi **Gratis: senza server o con Telegram**.
3. Apri **Proxy gratuiti trovati e verificati dall’app**.
4. Scrivi il sito che ti serve oppure lascia il campo vuoto.
5. Seleziona **Capisco il rischio e non inserirò password** e premi **Trova e connetti**. L’app legge gli elenchi pubblici e mostra l’avanzamento: **Verifica di quelli che funzionano**.
6. Quando vedi **Sei connesso**, apri il sito.

<img src="../assets/screenshots/open/free-proxies.webp" alt="L’app conta i proxy gratuiti già controllati" width="440">

## Cosa controlla l’app

- Che il sito indicato si apra davvero tramite il proxy.
- Che nessuno sostituisca in quel momento il certificato del sito. Se l’app rileva che un proxy lo fa, lo esclude.
- Che il proxy funzioni ancora. Quando smette, l’app passa al successivo e ti avvisa se ne restano pochi.

## Cosa vede il proprietario del proxy

Questi proxy sono gestiti da sconosciuti. Il proprietario vede il tuo indirizzo e i siti che apri. Quello che leggi o scrivi su un sito con `https://` resta nascosto al proprietario. Anche il tuo provider internet vede quali siti apri.

**Quando evitarli:** per la banca, la posta, il lavoro e tutto ciò che richiede una password. Per queste cose usa [il tuo proxy](own-proxy.it.md).

## Se non ha funzionato

- **Non è stato trovato nessun proxy.** Lascia vuoto il campo del sito e premi di nuovo il pulsante.
- **È lento.** Con i proxy gratuiti è normale. Premi **Cerca altri proxy gratuiti**.
- **Funzionava, poi ha smesso.** I proxy gratuiti durano ore, non mesi. Cercane altri.
- **Ti servono gli indirizzi dei proxy.** Leggi [Trova proxy gratuiti funzionanti](find-free-proxies.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
