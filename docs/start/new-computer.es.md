---
layout: guide
lang: es
title: "Cambiar de ordenador"
description: "Sus proxies, ajustes y resultados están en una carpeta. Cópiela y la aplicación seguirá donde lo dejó."
entrance: open
order: 12
---

# Cambiar de ordenador

[English](new-computer.md)

Sus proxies, servidores, ajustes y resultados están en una carpeta. Cópiela y la aplicación seguirá donde lo dejó.

## Qué hacer

1. En el ordenador antiguo, cierre la aplicación: en Mac, desde el menú junto al reloj; en Windows, con **Salir de Proxy Workbench** en el menú Inicio. Cerrar su página no basta.
2. Abra la carpeta de la tabla y suba un nivel. Copie toda la carpeta `proxy-workbench` en una memoria USB.
3. En el ordenador nuevo, [descargue la aplicación](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [prepárela](../program/download-warnings.md#if-your-system-warns-about-a-download), pero no la abra todavía.
4. Ponga la carpeta `proxy-workbench` en el lugar indicado en la tabla.
5. Abra la aplicación. Allí estarán sus proxies y ajustes. Pulse **Conectar**.
6. Borre la copia de la memoria USB.

| Sistema | Dónde está la carpeta | Cómo abrirla |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\proxy-workbench` | Pegue la ruta en la barra de direcciones de cualquier carpeta y pulse Intro |
| Mac | `~/Library/Application Support/proxy-workbench` | En Finder, pulse Cmd+Mayús+G y pegue la ruta |
| Linux | Junto al archivo AppImage, con el mismo nombre y `.profile` al final | Copie juntos el archivo y esta carpeta |

**Un detalle importante.** La carpeta contiene sus enlaces y contraseñas. No la envíe por correo ni deje la memoria USB por ahí.

## Si algo no funciona

- **No encuentra la carpeta.** ¿Usa la versión portátil para Windows? Sus datos están en la carpeta `data`, junto al programa: copie esa carpeta. O quizá eligió otra ubicación: la aplicación se la muestra en **Cómo funciona**.
- **La aplicación está vacía en el ordenador nuevo.** La carpeta está en un lugar equivocado o dentro de otra carpeta con el mismo nombre. Cierre la aplicación, compruebe la tabla y vuelva a intentarlo.
- **La aplicación vuelve a pedirle que inicie sesión.** Los datos de acceso que guarda el propio sistema se quedan en el ordenador antiguo. Vuelva a escribirlos.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
