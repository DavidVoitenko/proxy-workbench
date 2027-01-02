---
layout: guide
lang: it
title: "VPN gratis per Mac senza registrazione"
description: "Usa Proxy Workbench su macOS (Apple Silicon e Intel) senza account né pubblicità, incluso Safari e la modalità per tutto il Mac."
entrance: open
order: 62
---

# VPN gratis per Mac senza registrazione

[English](free-vpn-mac.md)

Proxy Workbench è una VPN gratuita e open source per macOS (Apple Silicon e Intel), senza account, senza pubblicità e senza registrazione. Per impostazione predefinita imposta il proxy di sistema di macOS così Safari e gli altri browser funzionano subito, e ripristina le impostazioni quando ti disconnetti.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.it.html">Scarica Proxy Workbench</a></p>

## Come connettersi su un Mac

1. Scarica il file `.dmg` per il tuo Mac dalla [pagina di download](https://proxyworkbench.com/download.it.html) (oppure installa da Terminale: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) e controlla prima il checksum SHA-256.
2. Apri l’immagine disco e trascina Proxy Workbench in **Applicazioni**.
3. Avvia l’app. Se macOS dice che non ha potuto verificare l’app, fai clic su **Fine**, apri **Impostazioni di Sistema → Privacy e sicurezza → Sicurezza** e fai clic su **Apri comunque** ([dettagli](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Scegli **Internet** a sinistra e premi **Connetti**. Conferma con la password di amministratore di macOS se il sistema chiede di modificare le impostazioni del proxy.
5. Aspetta **Sei connesso** oppure **Attivo, senza server**. Disconnettiti dall’app o dall’icona nella barra dei menu accanto all’orologio.

I server gratuiti sono gestiti da sconosciuti: non aprire l’home banking, non inserire password e non gestire documenti di lavoro tramite questi server ([È sicuro?](is-it-safe.it.md)). Per i programmi che ignorano il proxy di sistema attiva [**Tutto il computer**](whole-computer.it.md).

## Perché macOS dice che non ha potuto verificare l’app?

La versione per Mac non ha ancora una firma Apple Developer a pagamento, quindi Gatekeeper mostra un avviso anche per i file autentici. Quel messaggio non significa che sia stato trovato un malware. Controlla il checksum SHA-256 nella pagina di download prima di usare **Apri comunque**.

## Funziona con Safari?

Sì. Nella modalità predefinita **Browser e la maggior parte dei programmi**, Proxy Workbench aggiorna le impostazioni proxy HTTP e HTTPS di macOS, quindi Safari usa la connessione senza alcuna estensione ([guida Safari su Mac](safari-mac.it.md)).

## Posso scegliere singole app da far passare dalla VPN su Mac?

No. macOS non comunica in modo affidabile quale programma abbia aperto una connessione, quindi l’elenco per app è nascosto su Mac. Usa invece **Tutti tranne** oppure **Solo i siti del mio elenco** in **Scegliere quali siti passano dalla connessione** ([dettagli](whole-computer.it.md#solo-alcuni-siti)).

## Se non ha funzionato

- **Safari mostra ancora il tuo vecchio paese.** Metti in pausa iCloud Private Relay nelle impostazioni di macOS oppure attiva [**Tutto il computer**](whole-computer.it.md) ([guida Safari](safari-mac.it.md)).
- **Manca il pulsante Apri comunque.** Avvia prima l’app una volta così macOS registra il tentativo; il pulsante compare per circa un’ora.
- **Manca il pulsante Fine.** Hai macOS 14 o una versione precedente. Premi **Annulla**, poi in **Applicazioni** fai clic sull’app tenendo premuto Ctrl, scegli **Apri** e di nuovo **Apri**.
- **È attiva un’altra VPN.** Disconnetti prima l’altra VPN, oppure leggi [Connesso, ma non si apre nulla](connected-but-nothing-opens.it.md).
- **Niente internet dopo un arresto anomalo.** Riapri Proxy Workbench per ripristinare le impostazioni del proxy, oppure segui [Ripristina internet dopo una VPN](fix-internet.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
