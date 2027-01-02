---
layout: guide
lang: es
title: "Un programa a través de la VPN"
description: "Haga que un programa evite la VPN o que solo uno pase por ella."
entrance: open
order: 9
---

# Un programa a través de la VPN

[English](one-program.md)

¿Un juego o la aplicación del banco no funciona con la VPN? Permítale conectarse directamente. O al revés: quizá solo un programa necesita la VPN.

## Un programa sin VPN, en un ordenador

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las opciones y ajustes** y después **Elegir qué sitios pasan por la conexión**.
3. En **Programas sin VPN**, pulse **Elegir un programa** y seleccione su archivo. Se guardará al momento.
4. ¿El programa abre otro, como un juego desde un lanzador? Añada también ese otro.

En esos programas, los sitios verán su dirección real. La lista no se aplica mientras esté activado **Ocultar siempre mi dirección**. En un Mac con macOS 27 no aparece ese botón: el sistema no distingue entre programas. Elija **Todos excepto** y escriba los sitios en su lugar.

## Solo un programa por la VPN, en un ordenador

1. En el mismo sitio, elija **Solo los programas que configure yo** y pulse **Guardar**.
2. Pulse **Conectar** y abra **Detalles**. Copie la **Dirección local**.
3. En los ajustes del programa, busque el proxy y escriba esa dirección.

El navegador y los demás programas seguirán conectándose como siempre.

## En un teléfono Android

1. En [Workbench VPN](phone-android.es.md), pulse **Más** y después **Aplicaciones que usan la VPN**.
2. Desactive las aplicaciones que deban quedar fuera. Puede elegir hasta 50.

## Si no funciona

- **El programa sigue pasando por la VPN.** Ciérrelo y vuelva a abrirlo. En Linux, elija el archivo del programa, normalmente en `/usr/lib` o `/opt`. Este método no funciona con Snap, Flatpak ni AppImage.
- **La fila dice «no encontrado».** Una actualización ha movido el programa. Quite la fila y vuelva a seleccionarlo.
- **El programa no tiene un campo para el proxy.** En ese caso, es más fácil usar [**Todo el ordenador**](whole-computer.es.md) y dejar fuera una lista de programas.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
