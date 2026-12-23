---
layout: guide
lang: es
title: "No se abre un sitio o una aplicación de mensajería"
description: "Escriba la dirección, averigüe por qué no se abre y reciba un botón que puede ayudar."
entrance: open
order: 1
---

# No se abre un sitio o una aplicación de mensajería

[English](site-does-not-open.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Necesita una versión posterior a la 3.3.3.** El número aparece al final de la página de la aplicación. Si en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases) no hay ninguna más nueva, estos botones todavía no están en la aplicación.
<!-- {% endcomment %} -->

Escriba la dirección. La aplicación averigua por qué no se abre y le ofrece un botón que puede ayudar. Esta página es para un ordenador. Si usa un teléfono, empiece por [Android](phone-android.es.md) o [iPhone](phone-iphone.es.md).

**El botón que necesita: Averiguar**

## Qué hacer

1. Abra Proxy Workbench. Aparece como una página en su navegador. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download) (en inglés).
2. A la izquierda, elija **Internet abierto**. La primera vez, la aplicación pregunta qué quiere hacer: pulse **Abrir sitios bloqueados**.
3. Pulse **¿Por qué no se abre este sitio?** Aparece un cuadro para la dirección.
4. En **Dirección del sitio**, escriba el sitio, por ejemplo `example.org`. Para una aplicación de mensajería, escriba su web: `whatsapp.com`, `signal.org` o `discord.com`. Telegram tiene [su propio botón](telegram.es.md).
5. Pulse **Averiguar**. Tras una breve espera verá el motivo, en palabras sencillas, y un botón verde debajo.
6. Pulse ese botón verde y siga las indicaciones que aparecen al lado.
7. Recargue la página del sitio.

<!-- screenshot: ../assets/screenshots/open/why-result.png | alt: El motivo por el que no se abre un sitio y un botón verde que puede ayudar -->

## Qué botón puede aparecer

- **Abrir un sitio sin servidor.** La aplicación busca una forma gratis de esquivar el bloqueo. Cuando diga que está activada, pulse **Usar para el navegador y la mayoría de los programas**.
- **Añadir una clave.** Este sitio solo se abre a través de un servidor de otro país. [Tengo una clave](i-have-a-key.es.md) · [No tengo clave](no-key.es.md)
- **Abrir a través de la conexión.** Ya tiene una clave, y la aplicación la usará.
- **Cambiar la dirección IP.** La red funciona bien. Es el propio sitio el que no le deja entrar.

## Si no ha funcionado

- **«El sitio se abre desde aquí».** Su red no lo bloquea. Recargue la página o desactive las extensiones del navegador.
- **La web se abre, pero la aplicación de mensajería no.** Estas aplicaciones usan también otras direcciones. [Conéctese con una clave](i-have-a-key.es.md).
- **«Es una suposición».** Algunas pruebas no tuvieron respuesta. Espere un minuto y pulse otra vez **Averiguar**.
- **Solo se abren los bancos y las páginas del Estado.** Lea [Solo se abren algunos sitios permitidos](allowed-sites-only.es.md).
- **A la izquierda no aparece «Internet abierto».** Solo existe en las versiones posteriores a la 3.3.3. El número de la suya está al final de la página de la aplicación. Las versiones nuevas aparecen en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases).
- **Otra cosa.** Lea [No funciona: qué hacer](it-does-not-work.es.md).

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
