---
layout: guide
lang: it
title: "Giocare a Minecraft con un amico"
description: "Giocare a Minecraft con un amico: Java, Bedrock, LAN. Lascia il computer acceso. Con CGNAT può servire un nodo intermedio."
entrance: open
order: 34.5
---

# Giocare a Minecraft con un amico su invito

[English](minecraft-with-friend.md)

Per un mondo LAN, sostituisci 51234 con la porta mostrata nella chat del gioco. Avvia il mondo prima di connetterti. Per i server pubblici vedi [Minecraft](minecraft.it.md).

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## Dalla finestra dell’app

Il percorso rapido è in **Internet → Tutti i metodi e le impostazioni → Giochi → Invita un amico a Minecraft**:

1. Scegli **Minecraft Java** o **Minecraft Bedrock**. Se vuoi, inserisci una porta LAN personalizzata (per esempio `51234`) e un indirizzo WireGuard raggiungibile (`host:port`).
2. Conferma il consenso e premi **Crea invito**. La finestra mostra l’indirizzo nel gioco (`10.66.0.1:port`), i pulsanti per copiare il link `wireguard://` e la configurazione client, e un codice QR WireGuard per il tuo amico (il link non viene mostrato sullo schermo perché contiene una chiave privata). Il tuo amico vedrà l’indirizzo di questo computer.
3. Tieni la configurazione host su questo computer. Prima consenti nel firewall solo la porta del gioco per gli indirizzi `10.66.0.0/24`, poi applica la configurazione in WireGuard. WireGuard da solo non limita le porte. Senza questa regola il tuo amico vede tutto ciò che questo computer apre sulla rete. Invia in privato al tuo amico solo il link, il codice QR o la configurazione client.
4. Vedi la connessione del tuo amico nell’app WireGuard. Lo stato **Amico connesso** nell’elenco degli inviti compare solo se la connessione passa dalla porta locale dell’app.
5. Dopo aver giocato, spegni il tunnel in WireGuard e premi **Chiudi l'accesso**. L’app revoca tutti gli inviti di Minecraft, ma non ferma un tunnel già attivo. Le modalità di protezione attive (interruttore di emergenza, Nascondi sempre il mio indirizzo, protezione aggiuntiva o Tor) hanno sempre la precedenza e bloccano gli inviti.

**Il tunnel WireGuard funziona separatamente dall’app.** Quando il tempo scade o quando hai chiuso l’accesso nella finestra, spegni il tunnel anche in WireGuard oppure inserisci lì il nuovo profilo: quello vecchio resta attivo finché non lo rimuovi. Le altre porte sono chiuse dal firewall di questo computer, quindi configuralo prima di connetterti.

## 1. WireGuard · UDP 51820

Tieni acceso il computer di casa e non mandarlo in sospensione. Sostituisci HOST con un indirizzo WireGuard raggiungibile dall’esterno. Con CGNAT può servire un nodo intermedio già esistente (`--relay HOST:PORT` al posto di `--endpoint`). L’anteprima controlla i dati inseriti senza aprire porte e senza verificare se l’indirizzo è raggiungibile. Se non indichi un indirizzo, usa quello locale di questo computer.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

Sullo stesso computer di casa e con la stessa cartella dei dati, sostituisci CODE con il codice di conferma mostrato dall’anteprima entro due minuti. Esegui i due comandi nell’ordine indicato. Incolla l’invito monouso quando il secondo comando attende un valore. Per impostazione predefinita scade dopo 15 minuti.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Invia in privato solo il profilo client generato all’altro dispositivo e importalo in WireGuard. Tieni sul computer di casa il profilo host del comando successivo. Applicalo lì e limita l’accesso con il firewall prima di connetterti. Questi comandi preparano solo i file: WireGuard, l’instradamento e il blocco delle porte vanno configurati a parte. Questa connessione diretta passa fuori dalla VPN attuale: lasciala spenta se entra in conflitto con la tua protezione.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Ferma il tunnel, cerca l’ID e sostituisci PEER_ID. Dopo la revoca o la scadenza, applica il profilo host aggiornato oppure rimuovi il dispositivo in WireGuard. Una copia importata in precedenza resta attiva finché non la aggiorni.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Il server Minecraft rifiuta VPN o proxy](minecraft.it.md) · [Usare la connessione di casa in viaggio](home-exit.it.md)

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
