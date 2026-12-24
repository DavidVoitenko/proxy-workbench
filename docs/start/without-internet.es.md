---
layout: guide
lang: es
title: "Pase la aplicación sin internet"
description: "Lleve la aplicación y sus servidores a otra persona: por Wi-Fi, con códigos o en una memoria USB."
entrance: open
order: 11
---

# Pase la aplicación sin internet

[English](without-internet.md)

La otra persona no puede abrir la página de descarga. Llévele la aplicación y servidores que funcionen.

> **¿Le pasan la aplicación a usted?** Acéptela solo de alguien que conozca. Un programa de un desconocido puede hacer cualquier cosa en su dispositivo.

**El botón que necesita: Comparta la aplicación**

## Están en la misma habitación: por Wi-Fi

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las opciones y ajustes** y después **Comparta la aplicación**. Abra **¿No se abre GitHub?** y pulse **Compartir sin internet**.
3. En **Añadir la aplicación para**, elija el sistema del otro dispositivo.
4. Pulse **Compartir por Wi-Fi**. Verá un código QR y un número.
5. La otra persona se conecta a la misma red Wi-Fi, apunta la cámara al código QR y abre la página. El navegador puede avisar del certificado: es normal, la página está en su ordenador. Después escribe el número.
6. Descarga la aplicación desde esa página y la abre.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Código y número para el otro dispositivo" width="440">

Desde un teléfono Android es más sencillo: pulse **Más**, luego **Compartir la aplicación**, **¿No puedes abrir GitHub?** y **Compartir por Wi-Fi**. El Wi-Fi no necesita internet; basta con el punto de acceso de un teléfono.

## Llévela en una memoria USB

1. Descargue la aplicación para el otro ordenador desde la [página de descarga](https://davidvoitenko.github.io/proxy-workbench/download.es.html). [Compare su suma de comprobación](../program/download-warnings.md#step-2-compare-the-checksum) (en inglés) y copie el archivo en la memoria.
2. Abra Proxy Workbench, elija **Internet**, luego **Todas las opciones y ajustes** y **Comparta la aplicación**. Abra **¿No se abre GitHub?**, pulse **Compartir sin internet** y elija los servidores en **Qué servidores dar**.
3. Pulse **Crear un archivo**. Aparecerá un archivo cuyo nombre termina en `.pwopen` y una contraseña.
4. Copie el archivo en la memoria USB. Apunte la contraseña en un papel y guárdelo por separado.
5. En el otro ordenador, copie los dos archivos de la memoria y [abra la aplicación de forma segura](../program/download-warnings.md#step-3-open-the-file) (en inglés).
6. En la aplicación de ese ordenador, abra la misma sección: **Compartir la aplicación → ¿No se abre GitHub? → Compartir sin internet**. Pulse **Me han dado un archivo**, elija el archivo que termina en `.pwopen` y escriba la contraseña.
7. Pulse **Comprobar el archivo** y después **Añadir los servidores y guardar los archivos**. Ahora pulse **Conectar**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: El archivo está guardado y la aplicación muestra la contraseña -->

**Tenga en cuenta.** Quien reciba sus servidores podrá usarlos como usted. Compártalos solo con personas de confianza.

## Si no ha funcionado

- **No encuentra el archivo guardado.** Pulse **Copiar** junto a la ruta. En Mac, pulse Cmd+Mayús+G en Finder y pegue la ruta. En Windows, péguela en la barra de direcciones de una carpeta, borre el nombre del archivo al final y pulse Intro.
- **El otro ordenador dice que falta una parte de la aplicación.** Probablemente la haya quitado un antivirus: [qué hacer](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). O pulse **Tomarlo de un archivo** y elija el archivo `.pwopen`, si incluyó en él la aplicación para ese sistema.
- **La contraseña no coincide.** Compárela con lo que apuntó, grupo por grupo. No contiene las letras I, L, O ni U.
- **El navegador avisa del certificado de la página.** Es normal: la página está en su ordenador. Compare el número.
- **La otra persona tiene un iPhone.** Consulte [Conectar un iPhone](phone-iphone.es.md).

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
