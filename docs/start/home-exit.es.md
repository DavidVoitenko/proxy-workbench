---
layout: guide
lang: es
title: "Usar la conexión de casa al viajar"
description: "Deje el equipo encendido y sustituya HOST por una dirección accesible desde fuera. La vista previa no abre puertos. Con CGNAT puede necesitar un intermediario."
entrance: open
order: 34.3
---

# Usar la conexión de casa al viajar

[English](home-exit.md)

IPv4 sale por casa. IPv6 podría salir directamente. Configure el reenvío, NAT y DNS en casa.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Deje el equipo encendido y sustituya HOST por una dirección accesible desde fuera. La vista previa no abre puertos. Con CGNAT puede necesitar un intermediario.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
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

[VPN para toda la casa: consola, televisor, iPhone](home-gateway.es.md) · [Configure su propio servidor](own-server.es.md)

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
