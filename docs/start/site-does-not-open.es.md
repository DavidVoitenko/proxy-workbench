---
layout: guide
lang: es
title: "No se abre un sitio o una aplicación de mensajería"
description: "Escriba la dirección, averigüe qué lo impide y obtenga un botón que puede ayudar."
entrance: both
order: 2
---

# No se abre un sitio o una aplicación de mensajería

[English](site-does-not-open.md)

Escriba la dirección. La aplicación averiguará qué lo impide y le ofrecerá un botón que puede ayudar.

**El botón que necesita: Averiguar por qué no abre un sitio**

## Qué hacer

1. Abra Proxy Workbench y, a la izquierda, elija **Internet**. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download). En un teléfono Android, abra [Workbench VPN](phone-android.es.md), pulse **Más** y después **¿No se abre un sitio?** Escriba el sitio y pulse **Comprobar**: la aplicación le dirá qué hacer.
2. Pulse **Todas las opciones y ajustes** y después **Averiguar por qué no abre un sitio**.
3. Escriba el sitio, por ejemplo `example.org`. Si es una aplicación de mensajería, escriba su sitio web: `whatsapp.com`, `signal.org` o `discord.com`. Telegram tiene [su propio botón](telegram.es.md).
4. Pulse **Averiguar**. Tras unos instantes verá el motivo explicado con palabras sencillas, por ejemplo **Su red bloquea este sitio**.
5. Pulse el botón verde grande de debajo; por ejemplo, **Abrir a través de un servidor**.
6. Recargue la página del sitio.

<img src="../assets/screenshots/open/why-result.webp" alt="El motivo por el que no se abre un sitio y un botón verde que puede ayudar" width="440">

## Qué botón puede aparecer

- **Abrir a través de un servidor.** El sitio está bloqueado aquí. La aplicación se conectará y lo abrirá.
- **Abrir un sitio sin servidor**, en **Otras opciones**. La aplicación busca una forma gratuita de esquivar el bloqueo sin usar un servidor intermedio. En ese caso, el sitio verá su propia dirección.
- **Cambiar la dirección IP**, o **Formas sin servidor propio** si no tiene uno. La red funciona bien, pero el propio sitio no le deja entrar. Puede que otra dirección ayude.

**Tenga en cuenta.** Para comprobar el sitio, la aplicación accede a él desde su ordenador. Su red lo verá como una visita normal.

## Si no ha funcionado

- **«El sitio se abre desde aquí».** Su red no lo bloquea. Recargue la página o desactive las extensiones del navegador.
- **La página web se abre, pero la aplicación de mensajería no.** Estas aplicaciones también usan otras direcciones. Pulse [**Conectar**](connect.es.md).
- **«Es una suposición».** Algunas comprobaciones no recibieron respuesta. Espere un minuto y vuelva a pulsar **Averiguar**.
- **Solo se abren algunos sitios, como los bancos.** Lea [Solo se abren los sitios permitidos](allowed-sites-only.es.md).
- **Un servicio de IA no le deja entrar.** Consulte [ChatGPT y otros servicios de IA](ai-services.es.md).
- **Otra cosa.** Lea [No funciona: qué hacer](it-does-not-work.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
