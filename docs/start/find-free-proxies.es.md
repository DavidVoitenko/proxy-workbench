---
layout: guide
lang: es
title: "Encuentre proxies gratis que funcionen"
description: "Reúna proxies gratis de listas públicas y conserve solo los que abren el sitio que necesita."
entrance: proxies
order: 20
---

# Encuentre proxies gratis que funcionen

[English](find-free-proxies.md)

Un proxy es el ordenador de otra persona que reenvía sus solicitudes. El sitio ve su dirección en lugar de la suya. Las listas públicas contienen miles de proxies gratis, y la mayoría ya no funciona. La aplicación los comprueba hasta reunir suficientes que sí funcionan.

Primero, la aplicación lee una lista de proxies HTTP y SOCKS5 que se comprueba en GitHub cada tres horas; si no está disponible, recurre a las demás listas públicas. La aplicación sigue comprobando cada proxy en su dispositivo con el mismo consentimiento y las mismas advertencias.

> **¿Solo quiere abrir sitios bloqueados?** Entonces [pulse un botón](connect.es.md): es más fácil y rápido.

Esto funciona en un [ordenador y un teléfono Android](#en-un-teléfono-android).

**El botón que necesita: Buscar**

## Qué hacer

1. Abra Proxy Workbench y elija **Prueba** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Escriba el sitio que deben abrir los proxies o deje el campo vacío. Compruebe solo sitios que tenga permiso para comprobar.
3. Pulse **Buscar**. La línea de abajo lleva la cuenta: **Encontrados 7 / 20**. La búsqueda tarda hasta tres minutos.
4. Pulse **Copiar**. Las direcciones que funcionan ya están en el portapapeles, una por línea.
5. Pegue una dirección en la configuración de proxy de su programa. O deje que la aplicación vaya cambiando entre ellas: [Una dirección para mi programa](one-address.es.md).

![La aplicación ha encontrado proxies que funcionan](../assets/screenshots/open/quick-start-found.webp)

**Una cosa que debe saber.** Los proxies gratis los gestionan desconocidos: no escriba contraseñas ni acceda a su banco a través de ellos.

## En un teléfono Android

1. En [Workbench VPN](phone-android.es.md), pulse **Más** y después **Proxies gratis**.
2. Pulse **Buscar proxies**. Los primeros suelen aparecer en diez segundos. La búsqueda termina al encontrar 30 proxies, tras cuatro minutos o al salir de la página.
3. ¿Necesita un país concreto o solo **HTTP** o **SOCKS5**? Elíjalo encima de la lista.
4. Pulse un proxy para copiar su dirección o conectarse a través de él. **Copiar todos** copia la lista entera.

## Si no ha funcionado

- **Se han encontrado pocos o ninguno.** Abra **Más ajustes**, vacíe el campo **Países**, marque **Todas las fuentes activas** y vuelva a pulsar **Buscar**.
- **No abren Telegram ni YouTube.** Abra **Más ajustes**, elija esa opción en **¿Para qué necesitas el proxy?** y vuelva a buscar.
- **Son lentos o algunos sitios lo toman por un robot.** Marque **Solo rápidas** o **Solo limpias** debajo de **Buscar** y vuelva a buscar. La búsqueda tardará más.
- **«Servicio no disponible».** El propio sitio no responde o le pide que espere. Compruebe su dirección e inténtelo más tarde.
- **Funcionaban hace una hora y ahora ya no.** Es normal en los proxies gratis. Vuelva a comprobarlos justo antes de usarlos.
- **Quiere saber por qué ha fallado un proxy.** Elija **Proxies** a la izquierda, abra **Más ajustes** y elija **Fallida**.
- **Internet va lento en casa durante la búsqueda.** Muchas conexiones simultáneas sobrecargan un router pequeño. La aplicación reduce la velocidad cuando el router las rechaza. Espere a que termine la búsqueda.
- **Los nombres de la izquierda son distintos.** Está activado el **Modo avanzado**. Púlselo arriba para volver a la vista sencilla que se explica en esta página.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
