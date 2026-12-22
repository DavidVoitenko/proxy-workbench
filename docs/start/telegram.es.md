---
layout: guide
lang: es
title: "Recupere Telegram en un ordenador"
description: "Active los mensajes de Telegram sin servidor ni cuenta, mientras la aplicación esté abierta."
entrance: open
order: 6
---

# Recupere Telegram en un ordenador

[English](telegram.md)

No necesita un servidor. La aplicación hace pasar Telegram por la dirección que usa su propio sitio web, así que nadie se interpone. Telegram cifra sus mensajes por sí mismo, como siempre. Esta opción sirve para los mensajes. Para las llamadas, [conéctese con un botón](connect.es.md) y active [**Todo el ordenador**](whole-computer.es.md).

**El botón que necesita: Activar para Telegram**

## Qué hacer

1. Abra Proxy Workbench y elija **Internet abierto** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las formas y ajustes**, después **Conectar sin mi propio servidor** y **Telegram**.
3. Pulse **Activar para Telegram**. El botón cambia a **Abrir en Telegram**.
4. Pulse **Abrir en Telegram**. Si el navegador le pregunta si quiere abrir Telegram, acepte.
5. Telegram muestra una pequeña ventana sobre un servidor proxy con la dirección `127.0.0.1`. Es su propio ordenador. Pulse **Conectar proxy**.
6. En unos segundos, sus chats empezarán a actualizarse.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram está activado y se ve el botón Abrir en Telegram" width="440">

**Una cosa que debe saber.** Proxy Workbench nunca le pide un código ni la contraseña de su cuenta de Telegram.

Mantenga la aplicación abierta mientras use Telegram. Puede cerrar su página en el navegador: seguirá funcionando hasta que elija **Salir** en su menú, junto al reloj. Esto solo sirve para Telegram en este ordenador. Para un teléfono, consulte [Android](phone-android.es.md) o [iPhone](phone-iphone.es.md).

## Cuando ya no lo necesite

En Telegram, abra **Ajustes → Avanzado → Tipo de conexión** y elija **Desactivar proxy**. Si elimina Proxy Workbench y olvida este paso, Telegram seguirá intentando conectarse a él y no podrá conectarse.

## Si no ha funcionado

- **Telegram se queda intentando conectar.** En la aplicación, pulse **Desactivar** y luego vuelva a pulsar **Activar para Telegram** y **Abrir en Telegram**.
- **Telegram dejó de funcionar después de cerrar la aplicación.** Vuelva a abrirla o desactive el proxy como se explica arriba.
- **Nada ayuda.** Es posible que su red también bloquee el sitio web de Telegram. Entonces [conéctese con un botón](connect.es.md).
