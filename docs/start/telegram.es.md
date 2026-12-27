---
layout: guide
lang: es
title: "Recupere Telegram"
description: "Active los mensajes de Telegram sin servidor ni cuenta, mientras la aplicación esté abierta."
entrance: open
order: 7
---

# Recupere Telegram

[English](telegram.md)

En un ordenador no necesita servidor. La aplicación inicia un proxy web local en `127.0.0.1` (MTProto/SOCKS5) y transporta Telegram dentro de TLS WebSocket hasta el acceso web oficial (`web.telegram.org`, [transportes MTProto de Telegram](https://core.telegram.org/mtproto/mtproto-transports)), sin usar servidores de otras personas. Cuando hay un modo de evasión sin servidor activo, envía el acceso web a través de él; y si las direcciones web fallan mientras la VPN está conectada, recurre a la VPN activa. Su proveedor puede ver esa dirección. Telegram cifra sus mensajes por sí mismo, como siempre. Esta opción sirve para los mensajes. Para las llamadas, [conéctese con un botón](connect.es.md) y active [**Todo el ordenador**](whole-computer.es.md). ¿Necesita en su lugar un proxy SOCKS5 comprobado? Consulte [proxies gratuitos que funcionan para Telegram](free-telegram-proxy.es.md).

**El botón que necesita: Activar para Telegram**

## En un ordenador

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las opciones y ajustes**, luego **Opciones gratis: sin servidor, Telegram** y **Telegram**.
3. Pulse **Activar para Telegram**. Cuando el botón cambie a **Abrir en Telegram**, púlselo otra vez.
4. Telegram muestra una pequeña ventana sobre un servidor proxy con la dirección `127.0.0.1`. Es su propio ordenador. Pulse **Conectar proxy**.
5. En unos segundos, sus chats empezarán a actualizarse.

<img src="../assets/screenshots/open/telegram-on.es.webp" alt="Telegram está activado y se ve el botón Abrir en Telegram" width="440">

**Una cosa que debe saber.** Proxy Workbench nunca le pide un código ni la contraseña de su cuenta de Telegram.

Mantenga la aplicación abierta mientras use Telegram. Puede cerrar su página en el navegador: seguirá funcionando hasta que cierre la aplicación (en Mac, desde el menú junto al reloj; en Windows, con **Salir de Proxy Workbench** en el menú Inicio). Cada vez que abra la aplicación, vuelva a activarlo aquí. Esto solo sirve para Telegram en este ordenador.

## En un teléfono Android

1. Abra [Workbench VPN](phone-android.es.md) y pulse **Conectar**.
2. Espere a que aparezca **Conectado** y mire la línea de abajo. ¿Indica un país? Entonces Telegram pasa por un servidor. Ábralo.
3. ¿La línea dice **Sin servidor**? Puede que otros sitios se abran, pero Telegram puede seguir sin abrirse. Pulse **Países**, elija un país y vuelva a conectarse: así la aplicación usará solo servidores.

En un iPhone, pruebe una de [estas tres opciones](phone-iphone.es.md).

## Cuando ya no lo necesite

En Telegram, abra **Ajustes → Avanzado → Tipo de conexión** y elija **Desactivar proxy**. Si elimina Proxy Workbench y olvida este paso, Telegram seguirá intentando conectarse a él y no podrá conectarse.

## Si no ha funcionado

- **Telegram se queda intentando conectar.** En la aplicación, pulse **Desactivar** y luego vuelva a pulsar **Activar para Telegram** y **Abrir en Telegram**.
- **Telegram dejó de funcionar al cerrar la aplicación o reiniciar el ordenador.** Abra la aplicación, vuelva al mismo sitio y pulse **Activar para Telegram**. Telegram se conectará de nuevo automáticamente. También puede desactivar el proxy como se explica arriba.
- **Nada ayuda.** Es posible que su red también bloquee el sitio web de Telegram. Entonces [conéctese con un botón](connect.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
