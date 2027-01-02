---
layout: guide
lang: it
title: "Controllare Proxy Workbench da terminale"
description: "Connettiti, controlla lo stato e i siti e disconnettiti senza aprire la finestra dell’app."
entrance: expert
order: 35
---

# Controllare Proxy Workbench da terminale

[English](terminal-control.md)

Vuoi connetterti, verificare se un sito si apre e disconnetterti dal terminale senza aprire la finestra, oppure gestire una connessione già attiva.

Con il pacchetto Python il comando è `proxy-workbench`. Con il programma di installazione per Windows è `proxy-workbench-cli`.

1. Se manca il componente di connessione, installalo una sola volta: `proxy-workbench unblock install`. Se il download è bloccato, indica un archivio Mihomo salvato o un file `.pwopen` con `--file FILE`.
2. Facoltativo: salva la tua chiave o il tuo proxy con `proxy-workbench unblock add` (incolla la riga e premi Ctrl+D) oppure `proxy-workbench unblock add --file FILE`. Salta questo passaggio per la modalità automatica.
3. Connettiti e lascia aperto questo terminale:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Aggiungi `--agree` per consentire i server pubblici senza chiedere conferma, oppure usa `--own` solo per le tue chiavi. Togli `--system-proxy` per avere solo un proxy locale `127.0.0.1:PORT` (HTTP e SOCKS5). Aggiungi `--try-minutes 5` per disconnetterti automaticamente dopo cinque minuti.
4. In un secondo terminale, controlla lo stato e i siti:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Senza il nome di un sito, `check` prova i servizi di IA.
5. Disconnettiti premendo `Ctrl+C` nel primo terminale, oppure esegui `proxy-workbench unblock down` da un altro terminale.
6. Per gli script, aggiungi `--json` a `up`, `status`, `check` o `down`.

## Se non ha funzionato

- **Componente mancante (`core_missing`).** Esegui prima `proxy-workbench unblock install`, oppure aggiungi `--archive FILE` a `up`.
- **Nessuna chiave salvata.** Esegui `proxy-workbench unblock add` oppure passa `--auto --agree` a `up`.
- **Un altro terminale non vede la connessione.** Passa lo stesso `--data FOLDER` a entrambi i comandi.
- **Le impostazioni di rete sono rimaste modificate dopo un arresto anomalo.** Esegui `proxy-workbench unblock recover`.
- **Altre opzioni.** Vedi [Tutto sulla connessione](../vpn/connection-control.md) e [Un server Linux senza schermo](../vpn/linux-server.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
