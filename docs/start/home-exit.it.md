---
layout: guide
lang: it
title: "Usare la connessione di casa in viaggio"
description: "Lascia il computer acceso e sostituisci HOST con un indirizzo raggiungibile dall’esterno. L’anteprima non apre porte. Con CGNAT può servire un nodo intermedio."
entrance: open
order: 34.3
---

# Usare la connessione di casa in viaggio

[English](home-exit.md)

IPv4 passa da casa. IPv6 può uscire direttamente. Configura inoltro, NAT e DNS a casa.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Lascia il computer acceso e sostituisci HOST con un indirizzo raggiungibile dall’esterno. L’anteprima non apre porte. Con CGNAT può servire un nodo intermedio.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

Sullo stesso computer sostituisci CODE con il codice di conferma entro due minuti. Inserisci l’invito monouso quando il secondo comando attende un valore.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Invia in privato solo il profilo client all’altro dispositivo. Applica il profilo successivo a casa. Configura WireGuard e il firewall su entrambi i lati. La connessione diretta passa fuori dalla VPN.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Ferma il tunnel. Sostituisci PEER_ID con l’ID del dispositivo. Dopo la revoca o la scadenza applica il nuovo profilo a casa.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[VPN per tutta la casa: console, TV, iPhone](home-gateway.it.md) · [Configura un tuo server](own-server.it.md)

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
