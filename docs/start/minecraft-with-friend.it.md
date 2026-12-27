---
layout: guide
lang: it
title: "Giocare a Minecraft con un amico"
description: "Lascia il computer acceso e sostituisci HOST con un indirizzo raggiungibile dall’esterno. L’anteprima non apre porte. Con CGNAT può servire un nodo intermedio."
entrance: open
order: 34.5
---

# Giocare a Minecraft con un amico

[English](minecraft-with-friend.md)

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

Lascia il computer acceso e sostituisci HOST con un indirizzo raggiungibile dall’esterno. L’anteprima non apre porte. Con CGNAT può servire un nodo intermedio.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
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

[Il server Minecraft rifiuta VPN o proxy](minecraft.it.md) · [Usare la connessione di casa in viaggio](home-exit.it.md)

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
