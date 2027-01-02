---
layout: guide
lang: it
title: "WireGuard su Linux con una finestra"
description: "Connetti il tuo file WireGuard o AmneziaWG .conf dalla finestra di Proxy Workbench su Linux."
entrance: expert
order: 37
---

# WireGuard su Linux con una finestra

[English](wireguard-linux-window.md)

Hai un file WireGuard `.conf` su Linux e vuoi connetterti dalla finestra di Proxy Workbench invece di eseguire `wg-quick` a mano.

Proxy Workbench può aprire un file `.conf` direttamente dalla finestra con il pulsante **Ho un file .conf** nella scheda **Internet** (supporta sia WireGuard sia AmneziaWG), incollando il testo oppure registrando un profilo temporaneo in NetworkManager.

1. Apri Proxy Workbench e scegli **Internet** a sinistra. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Ho un file .conf**, poi scegli il tuo file `.conf` oppure trascinalo nel riquadro.
3. Controlla il paese (quando viene rilevato offline o dal nome del file) e l’indirizzo del server. Chi gestisce questo server vedrà quali siti apri. Le chiavi restano nascoste e non vengono mai scritte nei log. Se il file contiene un errore, l’app lo spiega con parole semplici.
4. Premi **Connetti** per salvare il server e collegarti con la normale procedura di connessione, oppure **Aggiungi solo** per tenerlo in elenco per dopo.
5. Aspetta **Sei connesso**. Per far passare anche le app fuori dal browser tramite WireGuard, apri **Tutti i metodi e le impostazioni** e attiva **Tutto il computer** (vedi [Scegli cosa passa dalla VPN](whole-computer.it.md)).
6. Premi **Disconnetti** quando vuoi tornare alla connessione normale.

Se preferisci incollare il testo a mano, apri **Ho un proxy personale**, incolla il contenuto del file (sia `[Interface]` sia `[Peer]`) e premi **Verifica e connetti**. Da terminale puoi anche leggere il file una sola volta con `proxy-workbench unblock add --file tunnel.conf`.

## Modalità nativa NetworkManager (senza incollare le chiavi)

Se vuoi che NetworkManager su Linux gestisca il tunnel senza incollare le chiavi in una casella di testo, avvia Desktop con `PROXY_WORKBENCH_HOST_VPN=1` (servono NetworkManager, `nmcli`, `busctl` con JSON e PyGObject). Disattiva l’accesso LAN al gateway, apri **Gateway → WireGuard temporaneo**, inserisci il percorso completo del tuo file `.conf` (permessi `0400` o `0600`), poi premi **Verifica la registrazione → Registra profilo** e **Rivedi connessione → Connetti VPN**. Requisiti completi: [guida al profilo WireGuard](../vpn/wireguard-profile.md) (in russo).

## Se non ha funzionato

- **Il testo non viene riconosciuto.** Assicurati di aver copiato completamente sia `[Interface]` (`PrivateKey`, `Address`) sia `[Peer]` (`PublicKey`, `Endpoint`).
- **Tutto il computer non appare su Linux.** Installa `polkit` (`pkexec`) e riavvia Proxy Workbench.
- **WireGuard temporaneo rifiuta il file.** Esegui `chmod 600 file.conf`, disattiva l’accesso LAN al gateway e rimuovi i comandi `PreUp`/`PostUp` o i campi AmneziaWG. Per AmneziaWG usa i passaggi della scheda **Internet** qui sopra.
- **Tieni private le chiavi.** Non inviare mai un file `.conf` o le sue chiavi in chat o segnalazioni pubbliche.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
