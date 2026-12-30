---
layout: guide
lang: es
title: "Jugar a Minecraft con un amigo"
description: "Deje el equipo encendido y sustituya HOST por una dirección accesible desde fuera. La vista previa no abre puertos. Con CGNAT puede necesitar un intermediario."
entrance: open
order: 34.5
---

# Jugar a Minecraft con un amigo

[English](minecraft-with-friend.md)

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

Deje el equipo encendido y sustituya HOST por una dirección accesible desde fuera. La vista previa no abre puertos. Con CGNAT puede necesitar un intermediario.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

En el mismo equipo, sustituya CODE por el código de confirmación antes de dos minutos. Cuando el segundo comando espere datos, introduzca la invitación de un solo uso.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Envíe en privado solo el perfil del cliente al otro dispositivo. Aplique el siguiente perfil en casa. Configure WireGuard y el cortafuegos en ambos extremos. La conexión directa pasa fuera de la VPN.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Detenga el túnel. Sustituya PEER_ID por el identificador del dispositivo. Al revocar o caducar el acceso, aplique el nuevo perfil en casa.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Un servidor de Minecraft rechaza una VPN o un proxy](minecraft.es.md) · [Usar la conexión de casa al viajar](home-exit.es.md)

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
