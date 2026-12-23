---
layout: guide
lang: es
title: "Recupere Telegram en el ordenador"
description: "Recupere los mensajes de Telegram sin clave ni servidor. Funciona mientras la aplicación está abierta."
entrance: open
order: 4
---

# Recupere Telegram en el ordenador

[English](telegram.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Necesita una versión posterior a la 3.3.3.** El número aparece al final de la página de la aplicación. Si en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases) no hay ninguna más nueva, estos botones todavía no están en la aplicación.
<!-- {% endcomment %} -->

No necesita clave ni servidor. La aplicación lleva Telegram por la misma dirección que usa la web de Telegram, así que no hay ningún servidor de desconocidos por medio. Telegram cifra sus mensajes por su cuenta, como siempre. Esta forma sirve para los mensajes. Para las llamadas necesita [una clave](i-have-a-key.es.md).

**El botón que necesita: Activar para Telegram**

## Qué hacer

1. Abra Proxy Workbench y elija **Internet abierto** a la izquierda. La primera vez, pulse **Abrir sitios bloqueados**. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download) (en inglés).
2. Pulse **Opciones sin clave propia** y después **Telegram**.
3. Pulse **Activar para Telegram**. El botón cambia a **Abrir en Telegram**.
4. Pulse **Abrir en Telegram**. Si el navegador pregunta si quiere abrir Telegram, acepte.
5. Telegram muestra una ventana pequeña sobre un servidor proxy con la dirección `127.0.0.1`. Es su propio ordenador. Pulse **Conectar proxy**. En unos segundos, sus chats empiezan a actualizarse.

<!-- screenshot: ../assets/screenshots/open/telegram-on.png | alt: Telegram está activado; se ve el botón Abrir en Telegram -->

Proxy Workbench nunca le pide un código ni la contraseña de su cuenta de Telegram.

No cierre la aplicación mientras usa Telegram. La página del navegador sí puede cerrarla: la aplicación sigue funcionando hasta que elija **Salir (Quit)** en su menú, junto al reloj. Esto sirve solo para Telegram en este ordenador. Para un teléfono, consulte [Android](phone-android.es.md) o [iPhone](phone-iphone.es.md).

## Cuando ya no lo necesite

En Telegram, abra **Ajustes → Avanzados → Tipo de conexión** y elija **Desactivar proxy**. Si borra Proxy Workbench y olvida este paso, Telegram seguirá buscándolo y no se conectará.

## Si no ha funcionado

- **Telegram no termina de conectarse.** En la aplicación, pulse **Desactivar** y después otra vez **Activar para Telegram** y **Abrir en Telegram**.
- **Telegram dejó de funcionar al cerrar la aplicación.** Vuelva a abrirla o desactive el proxy como se explica arriba.
- **Nada ayuda.** Puede que su red bloquee también la web de Telegram. Entonces necesita [una clave](i-have-a-key.es.md) u [otra forma sin clave](no-key.es.md).

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
