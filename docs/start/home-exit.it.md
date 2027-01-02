---
layout: guide
lang: it
title: "Usare la connessione di casa in viaggio"
description: "Usare la connessione di casa in viaggio. IPv4 passa da casa. IPv6 può uscire direttamente. Configura inoltro, NAT e DNS a casa."
entrance: open
order: 34.3
---

# Usare la connessione di casa in viaggio

[English](home-exit.md)

Quando sei in viaggio, potresti volere che i siti vedano la tua connessione di casa invece del Wi-Fi dell’hotel. La [guida al gateway domestico](home-gateway.it.md) riguarda i dispositivi dentro la rete di casa. Questa pagina spiega come, quando sei fuori casa, far passare il portatile o il telefono dal computer domestico.

Qui tutto parte spento. Lo attivi solo dopo aver controllato l’anteprima e confermato.

## Nella finestra dell’app

Qui non servono comandi, diritti di amministratore né WireGuard. L’app apre una porta sul router, assegna un codice dedicato a ciascuno dei tuoi dispositivi e mostra chi è connesso.

Servono un computer di casa che resti acceso e attivo (non in sospensione) e il telefono o portatile che porti con te. Inizia da casa, prima di partire.

1. Apri **Internet → Tutti i metodi e le impostazioni → Per chi se ne intende → Usa internet di casa in viaggio**.
2. Premi **Controlla la rete di casa**. L’app chiede l’indirizzo di casa al router e al server `stun.cloudflare.com`. Il controllo non apre nulla. Se è attiva una VPN per tutto il computer, disattivala prima.
3. Se la rete di casa è raggiungibile dall’esterno, dai un nome al dispositivo e premi **Guarda cosa cambierà**. L’app mostra le porte. Poi premi **Attiva**.
4. Appare un codice QR. Sul telefono scansionalo con Workbench VPN o un’altra app VPN compatibile con VLESS. Per un portatile, premi **Copia l’invito** e aggiungilo in Proxy Workbench come chiave tua.
5. Provalo prima di partire: disattiva il Wi-Fi sul telefono e connettiti con la rete mobile. La finestra mostra allora «Verificato dall’esterno».

Premi **Aggiungi un dispositivo** per ogni dispositivo successivo. I tuoi dispositivi non hanno limiti di traffico né di tempo. Un codice funziona al massimo da due indirizzi contemporaneamente.

L’elenco mostra quali dispositivi sono connessi, l’ultima connessione e quanti dati hanno trasferito. L’app non mostra né registra i siti che apri. Se perdi il telefono, premi **Rimuovi** accanto al nome e il suo codice smette subito di funzionare. **Disattiva** scollega tutti i dispositivi e chiude la porta sul router, conservando i codici per la prossima volta.

Spunta **Si attiva da solo all’avvio dell’app** se temi un’interruzione di corrente. Dopo un riavvio l’app attende la rete e il router e riapre da sola l’accesso. L’app deve però avviarsi insieme al computer, opzione che si attiva nelle sue impostazioni.

### Cosa vedono gli altri

- I siti vedono il tuo indirizzo di casa. Tutto quello che fanno i tuoi dispositivi sembra fatto da casa.
- I tuoi dispositivi non accedono alla rete di casa, al router né a questo computer. La porta e-mail 25 è chiusa.
- Il traffico passa due volte dal provider di casa: prima verso casa e poi verso il sito. Il limite è la velocità di upload della connessione domestica.

### Quando la tua rete di casa non è raggiungibile

| Risposta del controllo | Cosa significa | Cosa fare |
| --- | --- | --- |
| Il router non apre le porte da solo | UPnP e NAT-PMP sono disattivati nel router | Attivane uno nelle impostazioni del router e controlla di nuovo. Oppure apri la porta a mano come descritto sotto |
| Molte case dietro un solo indirizzo (CGNAT) | Il provider non ti assegna un indirizzo IPv4 proprio | Chiedi al provider un indirizzo IPv4 pubblico |
| Doppio NAT | Il tuo router sta dietro un altro router o il modem del provider | Metti il dispositivo esterno in modalità bridge oppure apri la porta su entrambi |
| Solo reti con IPv6 | Casa tua non è raggiungibile via IPv4, ma solo via IPv6 | Attivalo. Le reti senza IPv6, come molti hotel, non riusciranno a connettersi |

Per aprire una porta a mano, cerca “Port forwarding” (o “Inoltro porte”) nella pagina del router. Inserisci il numero di porta e l’indirizzo del computer indicati dall’app, con TCP e UDP. Il numero è lo stesso all’esterno e all’interno. Poi spunta **Ho aperto io la porta sul router** nella finestra. Nella stessa pagina del router confronta l’indirizzo internet (WAN) con quello mostrato nella finestra: se sono diversi, casa tua è dietro l’indirizzo del provider e aprire una porta non servirà.

Se non puoi cambiare la rete, ci sono altre due strade. [Tailscale](#metodo-2-exit-node-di-tailscale) attraversa da solo queste reti. [Un server tutto tuo](buy-own-vpn.it.md) non dipende dalla connessione di casa, ma i siti vedono l’indirizzo del server e non quello domestico.

### Quando l’indirizzo di casa cambia

Il provider può assegnare un nuovo indirizzo alla tua rete di casa. In questo caso i vecchi codici smettono di funzionare e il dispositivo nell’elenco ne chiede uno nuovo. È scomodo farlo in viaggio, quindi configura prima un nome che segua l’indirizzo (DDNS): molti router lo supportano. Inseriscilo in **Nome di casa su internet (DDNS), se c’è** prima di attivare l’uscita.

## Metodo 1: comandi per WireGuard

Puoi usare la connessione del tuo computer di casa in viaggio in due modi integrati:

Il dispositivo in viaggio invia il traffico IPv4 attraverso il computer di casa. Configura prima inoltro, NAT e DNS a casa. IPv6 può continuare a uscire direttamente. Disattiva il tunnel per tornare alla rete normale.

`0.0.0.0/0` · DNS `10.66.0.1`

### 1. WireGuard · UDP 51820

Lascia il computer di casa acceso e attivo. Sostituisci HOST con un indirizzo WireGuard raggiungibile dall’esterno. Dietro CGNAT può servire un relay esistente (`--relay HOST:PORT` al posto di `--endpoint`). L’anteprima controlla i dati inseriti senza aprire porte né verificare la raggiungibilità. Senza indirizzo, usa un valore locale a questo computer.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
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

## Metodo 2: exit node di Tailscale

Se usi già Tailscale sui tuoi dispositivi, gestisce da solo l’attraversamento del NAT senza toccare il router:

1. Installa Tailscale sul computer di casa e accedi al tuo account personale.
2. Nelle impostazioni di Tailscale sul computer di casa attiva **Advertise exit node** (su Linux: `tailscale set --advertise-exit-node`).
3. Approva il computer di casa come exit node nella console di amministrazione di Tailscale. Tienilo personale e senza tag se vuoi che Workbench su Linux lo gestisca.
4. Sul dispositivo in viaggio:
   - **Linux con Proxy Workbench:** segui [Usa un exit node Tailscale personale](../gateway/tailnet-exit.md) oppure esegui `proxy-workbench tailnet-exit list`, poi `preview`, poi `apply --confirm`. Puoi anche aprire **Gateway → Uscita domestica tramite Tailscale** nell’app desktop.
   - **Windows, macOS, Android, iPhone:** apri l’app Tailscale, scegli **Exit Node** e seleziona il tuo computer di casa.
5. Quando hai finito, disattiva l’exit node in Tailscale (oppure esegui `proxy-workbench tailnet-exit clear --node <NODE_ID> --confirm` su Linux).

[VPN per tutta la casa: console, TV, iPhone](home-gateway.it.md) · [Configura un tuo server](own-server.it.md)

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
