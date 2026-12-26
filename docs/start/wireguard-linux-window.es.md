---
layout: guide
lang: es
title: "WireGuard en Linux con ventana"
description: "Conecte su archivo .conf de WireGuard o AmneziaWG en la ventana de Proxy Workbench en Linux."
entrance: expert
order: 37
---

# WireGuard en Linux con ventana

[English](wireguard-linux-window.md)

Tiene un archivo `.conf` de WireGuard en Linux y quiere conectarse desde la ventana de Proxy Workbench en lugar de ejecutar `wg-quick` manualmente.

Proxy Workbench ya admite dos formas de usar un archivo `.conf` en Linux: pegarlo en la ventana **Internet** (admite tanto WireGuard como AmneziaWG) o registrar un perfil temporal en NetworkManager.

1. Abra Proxy Workbench en Linux y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Abra su archivo `.conf` en un editor de texto y copie todo el contenido (tanto `[Interface]` como `[Peer]`). Si prefiere leer el archivo una sola vez desde una terminal, ejecute `proxy-workbench unblock add --file tunnel.conf` y omita el paso 3.
3. Pulse **Tengo mi propio proxy**, pegue el contenido en el campo y pulse **Compruebe y conecte**.
4. Espere a que aparezca **Está conectado**. Para que las aplicaciones fuera del navegador también pasen por WireGuard, abra **Todas las opciones y ajustes** y active **Todo el ordenador** (consulte [Elija qué pasa por la VPN](whole-computer.es.md)).
5. Pulse **Desconectar** cuando quiera volver a su internet normal.

## Modo nativo de NetworkManager (sin pegar claves)

Si quiere que NetworkManager de Linux gestione el túnel sin pegar claves en un cuadro de texto, inicie Desktop con `PROXY_WORKBENCH_HOST_VPN=1` (necesita NetworkManager, `nmcli`, `busctl` con JSON y PyGObject). Desactive el acceso LAN a la pasarela, abra **Pasarela → WireGuard temporal**, escriba la ruta completa a su archivo `.conf` (permisos `0400` o `0600`), y luego pulse **Revisar el registro → Registrar perfil** y **Revisar la conexión → Conectar VPN**. Requisitos completos: [guía del perfil de WireGuard](../vpn/wireguard-profile.md) (en ruso).

## Si no ha funcionado

- **No se reconoce el texto.** Asegúrese de haber copiado por completo tanto `[Interface]` (`PrivateKey`, `Address`) como `[Peer]` (`PublicKey`, `Endpoint`).
- **Todo el ordenador está oculto en Linux.** Instale `polkit` (`pkexec`) y reinicie Proxy Workbench.
- **WireGuard temporal rechaza el archivo.** Ejecute `chmod 600 file.conf`, desactive el acceso LAN a la pasarela y elimine los comandos `PreUp`/`PostUp` o los campos de AmneziaWG. Para AmneziaWG, use los pasos de la pestaña **Internet** de arriba.
- **Necesita mantener privadas las claves.** Nunca envíe un archivo `.conf` ni sus claves en chats ni en informes públicos.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
