---
layout: guide
lang: it
title: "Accedere al computer di casa"
description: "Accedere al computer di casa: Moonlight, Steam Link, TCP. Lascia il computer acceso. Con CGNAT può servire un relay."
entrance: open
order: 34.4
---

# Accedere al computer di casa

[English](home-pc-remote.md)

| Profilo predefinito | Porte consentite | Cosa resta chiuso |
| --- | --- | --- |
| `desktop` | TCP `3389` (o una porta a scelta, es. `5900` per VNC) | Tutte le altre porte, rete di casa, internet |
| `files` | TCP `22` (o una porta a scelta, es. `445` per SMB) | Tutte le altre porte, rete di casa, internet |
| `single` | Una porta a tua scelta (`tcp`, `udp` o `both`) | Tutte le altre porte, rete di casa, internet |
| `moonlight` | TCP `47984, 47989, 48010`; UDP `47998, 47999, 48000` | Tutte le altre porte, rete di casa, internet |
| `steam_link` | TCP `27036`; UDP `27031, 27036` | Tutte le altre porte, rete di casa, internet |

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## Gestire dalla finestra

Apri **Internet → Tutti i metodi e le impostazioni → Computer di casa da un’altra città** (oppure cerca **Computer di casa** nella pagina **Strumenti**).

1. **Chiuso per impostazione predefinita.** Finché non controlli l’anteprima e attivi l’accesso, l’app non crea alcun file di archivio e non apre porte.
2. **Scegli cosa aprire:** desktop (`RDP · TCP 3389` o `VNC · TCP 5900`), file (`SFTP / SSH · TCP 22` o `SMB · TCP 445`), **Moonlight**, **Steam Link** oppure una porta personalizzata (`TCP`, `UDP` o entrambi).
3. **Imposta una scadenza obbligatoria.** L’accesso non può essere attivato senza una durata tra 1 ora e 30 giorni (720 ore). Alla scadenza l’app revoca il dispositivo e dovrai toglierlo tu da WireGuard (passo 7).
4. **Controlla l’anteprima.** Seleziona **Guarda cosa cambierà**, verifica porte, durata, nota sul NAT e cosa possono vedere gli altri (il tuo provider vede l’indirizzo di casa e la connessione diretta fuori dalla VPN attuale, mentre il traffico dentro WireGuard resta cifrato). Poi seleziona **Attiva l’accesso e ottieni il codice**.
5. **Collega il secondo dispositivo.** Invia il codice monouso in privato, oppure seleziona **Prepara profilo WireGuard** e importa il file `.conf` (o il codice QR) in WireGuard sul secondo dispositivo. Puoi anche usare un codice monouso esistente creato dal terminale in **Attiva un codice monouso esistente**.
6. **Chiudi le altre porte e avvia il tunnel a casa.** Seleziona **Profilo per questo computer**. Prima consenti solo le porte scelte per gli indirizzi `10.66.0.0/24` nel firewall di questo computer, poi applica il profilo in WireGuard. WireGuard da solo non limita le porte: senza questa regola il secondo dispositivo vede tutto quello che questo computer espone in rete.
7. **Disattiva l’accesso.** **Disconnetti** revoca un singolo dispositivo, **Disattiva accesso** li revoca tutti. Un tunnel WireGuard già attivo non viene avvisato: spegnilo in WireGuard oppure applica il nuovo profilo per questo computer. Fai lo stesso alla scadenza. L’elenco mostra quali dispositivi attendono l’attivazione e quali hanno un accesso valido; le connessioni attive dentro WireGuard non compaiono qui, le vedi nell’app WireGuard.

Se sono attive modalità di protezione (interruttore di emergenza, «Nascondi sempre», doppia protezione o Tor), l’app rifiuta nuovi accessi e ferma la propria sessione. Se hai avviato un tunnel direttamente in WireGuard, disattivalo lì. Dietro il NAT del provider le connessioni dirette in ingresso possono non riuscire; in quel caso usa un tuo relay raggiungibile (`HOST:PORT`).

## Dal terminale

### 1. WireGuard · UDP 51820

Lascia il computer di casa acceso e attivo. Sostituisci HOST con un indirizzo WireGuard raggiungibile dall’esterno. Dietro CGNAT può servire un relay esistente (`--relay HOST:PORT` al posto di `--endpoint`). L’anteprima controlla i dati inseriti senza aprire porte né verificare la raggiungibilità. Senza indirizzo, usa un valore locale a questo computer.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

### 2. CODE → WireGuard

Sullo stesso computer di casa e con la stessa cartella dati, sostituisci CODE con il codice di conferma dell’anteprima entro due minuti. Esegui i due comandi nell’ordine. Incolla l’invito monouso quando il secondo comando te lo chiede: per impostazione predefinita scade dopo 15 minuti.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Invia in privato solo il profilo client risultante all’altro dispositivo e importalo in WireGuard. Conserva sul computer di casa il profilo host del comando successivo, applicalo lì e limita l’accesso con il firewall prima di collegarti. I comandi preparano solo i file: WireGuard, routing e restrizioni delle porte vanno configurati a parte. Questa connessione diretta passa fuori dalla VPN attuale: lasciala disattivata se è in conflitto con la tua protezione.

```sh
proxy-workbench peers wg-host
```

### 3. PEER_ID

Ferma il tunnel, cerca l’ID e sostituisci PEER_ID. Dopo la revoca o la scadenza, applica il profilo host aggiornato oppure rimuovi il peer in WireGuard. Una copia importata in precedenza resta attiva finché non la aggiorni.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Usare la connessione di casa in viaggio](home-exit.it.md) · [Giocare a Minecraft con un amico](minecraft-with-friend.it.md)

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
