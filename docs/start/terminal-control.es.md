---
layout: guide
lang: es
title: "Controle Proxy Workbench desde una terminal"
description: "Conéctese, compruebe el estado y los sitios y desconéctese sin abrir la ventana de la aplicación."
entrance: expert
order: 35
---

# Controle Proxy Workbench desde una terminal

[English](terminal-control.md)

Quiere conectarse, comprobar si un sitio se abre y desconectarse desde una terminal sin abrir la ventana, o controlar una conexión que ya está en marcha.

Con el paquete de Python, el comando es `proxy-workbench`. Con el instalador de Windows es `proxy-workbench-cli`.

1. Instale el componente de conexión una sola vez si falta: `proxy-workbench unblock install`. Si la descarga está bloqueada, indique un archivo comprimido de Mihomo guardado o un archivo `.pwopen` con `--file FILE`.
2. Opcional: guarde su propia clave o proxy con `proxy-workbench unblock add` (pegue la línea y pulse Ctrl+D) o `proxy-workbench unblock add --file FILE`. Omita este paso para el modo automático.
3. Conéctese y mantenga abierta esta terminal:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Añada `--agree` para permitir servidores públicos sin preguntar, o indique `--own` para usar solo sus propias claves. Omita `--system-proxy` para obtener únicamente un proxy local `127.0.0.1:PORT` (HTTP y SOCKS5). Añada `--try-minutes 5` para desconectarse automáticamente al cabo de cinco minutos.
4. En una segunda terminal, compruebe el estado y los sitios:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Sin nombre de sitio, `check` prueba los servicios de IA.
5. Desconéctese pulsando `Ctrl+C` en la primera terminal o ejecutando `proxy-workbench unblock down` desde otra terminal.
6. Para scripts, añada `--json` a `up`, `status`, `check` o `down`.

## Si no ha funcionado

- **Falta el componente (`core_missing`).** Ejecute primero `proxy-workbench unblock install`, o añada `--archive FILE` a `up`.
- **No hay claves guardadas.** Ejecute `proxy-workbench unblock add` o pase `--auto --agree` a `up`.
- **Otra terminal no ve la conexión.** Pase el mismo `--data FOLDER` a ambos comandos.
- **Los ajustes de red quedaron cambiados tras un fallo.** Ejecute `proxy-workbench unblock recover`.
- **Más opciones.** Consulte [Todo sobre la conexión](../vpn/connection-control.md) y [Un servidor Linux sin pantalla](../vpn/linux-server.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
