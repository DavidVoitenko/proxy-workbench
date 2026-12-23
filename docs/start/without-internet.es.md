---
layout: guide
lang: es
title: "Pase la aplicación y las claves sin internet"
description: "Lleve la aplicación y sus claves a otro ordenador en una memoria USB."
entrance: open
order: 11
---

# Pase la aplicación y las claves sin internet

[English](without-internet.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Necesita una versión posterior a la 3.3.3.** El número aparece al final de la página de la aplicación. Si en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases) no hay ninguna más nueva, estos botones todavía no están en la aplicación.
<!-- {% endcomment %} -->

La otra persona no puede abrir la página de descarga ni un mensaje con una clave. Llévele las dos cosas en una memoria USB. Las claves viajan en un archivo con contraseña.

> **¿Le traen a usted una memoria?** Acéptela solo de una persona que conozca. Un programa de la memoria de un desconocido puede hacer cualquier cosa en su ordenador. Quien la trae comprueba antes la aplicación: vea el paso 1.

**El botón que necesita: Crear un archivo**

## En su ordenador

1. Descargue la aplicación para el otro ordenador, Windows o Mac, desde la [página de descarga](https://davidvoitenko.github.io/proxy-workbench/download.es.html). [Compare su suma de comprobación](../download-warnings.md#step-2-compare-the-checksum) (en inglés) y copie el archivo en la memoria.
2. En Proxy Workbench, elija **Internet abierto**, después **El teléfono y otras personas** y **Dar la aplicación y las claves sin internet**.
3. En **Qué claves dar**, elija una clave o todas las que funcionan.
4. Pulse **Crear un archivo**. Verá dónde está el archivo, cuyo nombre termina en `.pwopen`, y una contraseña.
5. Copie ese archivo en la memoria. Apunte la contraseña en un papel y guárdelo separado de la memoria.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: El archivo con las claves está guardado y la aplicación muestra su contraseña -->

## En el otro ordenador

1. Copie la aplicación de la memoria al ordenador y [ábrala de forma segura](../download-warnings.md#step-3-open-the-file) (en inglés). Copie también el archivo `.pwopen`.
2. Vaya al mismo lugar de la aplicación y pulse **Me han dado un archivo**.
3. Haga clic en el campo **El archivo que te dieron (.pwopen)** y elija el archivo.
4. Escriba la contraseña. Pulse **Comprobar el archivo** y después **Añadir las claves y guardar los archivos**.
5. Pulse **Conectar**.

Aun así, la primera conexión descarga unos 20 MB de GitHub, así que ese ordenador necesita, una sola vez, una red sin bloqueos.

## Si no ha funcionado

- **No encuentra el archivo guardado.** Puede que su carpeta esté oculta. Pulse **Copiar** junto a la ruta. En un Mac, pulse Cmd+Mayús+G en el Finder y pegue. En Windows, pegue en la barra de direcciones de una carpeta, borre el nombre del archivo al final y pulse Intro.
- **«El componente para conectarse no se descargó».** Allí GitHub está bloqueado. Conecte ese ordenador una vez a otra red, por ejemplo en casa de un amigo.
- **La contraseña no vale.** Compárela con el papel, grupo por grupo. Nunca lleva las letras I, L, O ni U.
- **Los dos aparatos están en la misma habitación.** **Compartir por Wi-Fi** hace lo mismo sin memoria USB.
- **La otra persona tiene un teléfono.** Pase el archivo para Android al teléfono con un cable. [Funciona sin clave](phone-android.es.md). Una clave para un iPhone cabe en [un código en la pantalla de su ordenador](phone-iphone.es.md).

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
