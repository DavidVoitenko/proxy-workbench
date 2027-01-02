---
layout: guide
lang: it
title: "VPN gratis per Linux senza registrazione"
description: "Avvia l’AppImage senza FUSE, installa con pipx, mostra l’icona nella barra su Wayland e ripristina le impostazioni del proxy su GNOME e KDE Plasma."
entrance: open
order: 64
---

# VPN gratis per Linux senza registrazione

[English](free-vpn-linux.md)

Puoi avviare Proxy Workbench senza account né installazione. Su Ubuntu, Debian, Fedora, Arch Linux, Linux Mint e openSUSE parti dall’AppImage. Basta un browser per aprire l’interfaccia.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.it.html">Scarica Proxy Workbench</a></p>

## Avviare l’AppImage senza FUSE

1. Scegli il file per il tuo processore dalla [pagina di download](https://proxyworkbench.com/download.it.html). Esegui `uname -m` per verificare: scegli x86_64 per `x86_64` oppure ARM64 per `aarch64`.
2. Salvalo in una cartella di tua proprietà su cui hai permessi di scrittura. Negli esempi viene usato il nome `Workbench.AppImage`. Confronta il risultato di `sha256sum Workbench.AppImage` con il checksum pubblicato per il tuo download.
3. Apri un terminale in quella cartella ed esegui questi comandi con il tuo utente normale.

```sh
chmod u+x Workbench.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
```

Il primo comando serve una volta sola. Il secondo estrae il programma per questo avvio. Se FUSE è disponibile, puoi aprire il file direttamente. I tuoi dati restano accanto ad esso in `Workbench.AppImage.profile`. Mantieni entrambi i nomi quando sposti la coppia di file.

Preferisci installarlo? Prova l’[installazione con un comando](connect.it.md#one-command). Con Python 3.11 o successivo e pipx, esegui `pipx install proxy-workbench`, poi `proxy-workbench`.

## Connettersi e ripristinare le impostazioni

1. Su **GNOME**, avvia l’app come al solito. Usa un utente normale che abbia il permesso di modificare le impostazioni di GNOME. L’AppImage richiede i comandi `gsettings` e `gdbus`.
2. Su **KDE Plasma**, il proxy di sistema è disattivato all’inizio. Per attivarlo, chiudi completamente l’app e avviala con il comando qui sotto. Con pipx usa `PROXY_WORKBENCH_SYSTEM_PROXY=1 proxy-workbench`.

   ```sh
   PROXY_WORKBENCH_SYSTEM_PROXY=1 APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
   ```

3. Apri **Internet** e premi **Connetti**. Leggi l’avviso. Per usare solo i tuoi server, scegli **Solo senza server altrui**. Chi gestisce i server gratuiti può vedere le destinazioni e i dati non cifrati. [Leggi i dettagli sui rischi](is-it-safe.it.md).
4. **Disconnetti** ripristina le impostazioni precedenti. Su KDE, ometti `PROXY_WORKBENCH_SYSTEM_PROXY=1` al prossimo avvio per lasciare questa opzione disattivata.

Il proxy di sistema riguarda solo le app che seguono le impostazioni HTTP e HTTPS del desktop. Le eccezioni dei siti restano attive. Le altre app e le richieste DNS possono comunque passare direttamente. KDE richiede la normale cartella `~/.config` senza un proxy già configurato né criteri di amministratore. Riavvia le app che usano ancora il vecchio indirizzo.

Dopo un arresto anomalo, un processo separato prova a ripristinare le impostazioni. Se resta un avviso, riapri la stessa copia con lo stesso account. Per una connessione avviata tramite **Gateway**, scegli **Verifica ripristino** se compare, poi **Ripristina impostazioni precedenti**. L’app conserva le modifiche fatte a mano. Controllale nelle impostazioni di rete del desktop.

## Tutto il computer e sospensione

Per gli strumenti da terminale e le app con impostazioni proprie, apri **Internet → Tutti i metodi e le impostazioni → [Tutto il computer](whole-computer.it.md)** e conferma la richiesta di sistema. Servono `pkexec` e la finestra di dialogo di polkit. Avvia l’app desktop con il tuo utente normale. Se c’è un’altra VPN, controlla il suo stato prima di cambiare.

Controlla la connessione dopo la sospensione o quando cambi Wi-Fi. Per restare protetto durante le interruzioni, attiva prima **Resta offline se la connessione cade**. Su un server senza schermo parti dalla [prova di cinque minuti](linux-whole-system.it.md). Per un file WireGuard, vedi [WireGuard su Linux con finestra](wireguard-linux-window.it.md).

## Far passare una sola app dalla VPN

Nelle impostazioni di percorso scegli **Programmi → Solo questi programmi via VPN**, aggiungi il file del programma e attiva **Tutto il computer**. Da terminale passa `--device --only-app /path/to/program`. Le altre app e le loro richieste DNS passano direttamente. [Leggi come scegliere le app](whole-computer.it.md#solo-alcuni-programmi).

## Icona nella barra su Wayland

Se vuoi l’icona, installa con `pipx install --system-site-packages 'proxy-workbench[tray]'`. Così l’app può usare le librerie Python di sistema. Servono GTK 3, PyGObject, AppIndicator e un pannello con supporto StatusNotifier. In **Come funziona** attiva **Mostra l’icona nella barra delle applicazioni** e premi **Applica**. Senza un pannello, riapri l’interfaccia con lo stesso file o comando.

## Aggiornare o disinstallare

- Prima di aggiornare, disconnettiti e chiudi l’app. Fai una copia di backup dell’AppImage insieme alla sua cartella `.profile`. Per aggiornare in una cartella separata, usa i [comandi che controllano entrambe le copie](../program/portable.md#manage-a-linux-appimage-without-a-python-installation). Per un’installazione standard con pipx, esegui `pipx upgrade proxy-workbench`.
- Prima di disinstallare, [ripristina le impostazioni del computer](remove-the-app.it.md). Poi elimina l’AppImage oppure esegui `pipx uninstall proxy-workbench`. Se hai usato l’installazione con un comando, esegui `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall`. Puoi conservare i dati separatamente.

## Se non ha funzionato

- **L’AppImage non si apre.** Controlla lo spazio libero e il permesso di esecuzione dei file sia nella cartella dell’app sia in quella temporanea. Per un controllo offline, esegui `APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage doctor --json --api-port 0 --gateway-port 0`.
- **Non si risolvono solo i nomi dei siti.** Controlla quale servizio gestisce il DNS. Usa `resolvectl status` per systemd-resolved oppure `nmcli device show` per NetworkManager. Questi comandi mostrano solo lo stato. Non condividere l’output completo.
- **I server gratuiti cadono spesso.** Per un uso quotidiano puoi collegare [un tuo server](own-server.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
