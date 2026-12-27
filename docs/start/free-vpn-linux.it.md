---
layout: guide
lang: it
title: "VPN gratis per Linux senza registrazione"
description: "Usa Proxy Workbench su Linux tramite AppImage, installazione con un comando o CLI, con regole per app e supporto server senza schermo."
entrance: open
order: 64
---

# VPN gratis per Linux senza registrazione

[English](free-vpn-linux.md)

Proxy Workbench è una VPN gratuita e open source (AGPL-3.0-only) per computer e server Linux, senza account né pubblicità. Usa l’AppImage, l’installazione con un comando o la CLI da terminale per instradare il browser, un solo programma o l’intero sistema.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.it.html">Scarica Proxy Workbench</a></p>

## Come installare e connettersi su Linux

1. Scarica l’AppImage per Linux dalla [pagina di download](https://proxyworkbench.com/download.it.html) e verificalo con `sha256sum 'FILE'`. Oppure installalo con un comando: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([dettagli](connect.it.md#one-command)).
2. Se usi direttamente l’AppImage, esegui `chmod u+x 'FILE'` e avvialo. L’app si apre nel browser.
3. Scegli **Internet** a sinistra e premi **Connetti**.
4. Leggi l’avviso iniziale sui server gratuiti e scegli **Capito, connetti** oppure **Solo senza server altrui** per saltarli.
5. Per gli strumenti da terminale e le app che ignorano il proxy di sistema, attiva [**Tutto il computer**](whole-computer.it.md) e conferma la richiesta di `polkit`/`pkexec`.

I server gratuiti sono gestiti da sconosciuti: evita password, banca e chiavi di lavoro su di essi ([È sicuro?](is-it-safe.it.md)). Se preferisci una finestra desktop WireGuard, vedi [WireGuard su Linux con finestra](wireguard-linux-window.it.md).

## Funziona su un server Linux senza schermo?

Sì. Con kernel 5.12 o successivo, `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` instrada l’intero server tramite il tuo indirizzo e mantiene raggiungibile la porta SSH. Passaggi completi e configurazione `systemd`: [Invia tutto Linux da un solo indirizzo](linux-whole-system.it.md).

## Posso far passare un solo programma Linux dalla VPN?

Sì. Nell’app desktop scegli **Solo questi programmi via VPN** in **Scegliere quali siti passano dalla connessione → Programmi** e attiva **Tutto il computer**. Da terminale usa `--device --only-app /path/to/program` ([dettagli](whole-computer.it.md#solo-alcuni-programmi)).

## Come disinstallo Proxy Workbench in modo pulito?

Esegui `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` per rimuovere l’app conservando i tuoi dati, dopo aver ripristinato il proxy di sistema. Vedi [Rimuovi l’app](remove-the-app.it.md) se serve qualche pulizia manuale.

## Se non ha funzionato

- **L’interruttore Tutto il computer è nascosto.** Installa `polkit` (`pkexec` su alcune distribuzioni) e riavvia l’app.
- **È attiva un’altra VPN (WireGuard, Tailscale).** `--device` rifiuta di sovrascriverla; disconnettila prima oppure usa la modalità solo browser.
- **L’AppImage non si avvia.** Controlla `chmod u+x 'FILE'` e se il sistema supporta FUSE, oppure prova la CLI da terminale.
- **I server gratuiti cadono spesso.** Per server usati ogni giorno o macchine di lavoro è più stabile [un tuo server](own-server.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
