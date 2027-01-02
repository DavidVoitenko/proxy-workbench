---
layout: guide
lang: es
title: "Servicios de vídeo y streaming"
description: "Elija un servidor rápido para vídeo, compruebe qué abre y entienda por qué las apps de streaming bloquean las VPN."
entrance: open
order: 29
---

# Servicios de vídeo y streaming

[English](video-services.md)

Un sitio de vídeo o una aplicación de streaming se queda cargando, dice que el contenido no está disponible o le pide que desactive su VPN o proxy.

Las grandes plataformas de streaming bloquean activamente direcciones conocidas de VPN y centros de datos debido a licencias regionales. Por ejemplo, la [Ayuda de Netflix](https://help.netflix.com/en/node/277) explica por qué las VPN y los proxies provocan errores de proxy y señala que las VPN no son compatibles con los planes con anuncios ni con los eventos en directo. Ninguna VPN puede garantizar el acceso a todos los catálogos de vídeo.

## En un ordenador

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **País** y elija el país que necesite ([Elija un país](choose-country.es.md)).
3. Abra **Todas las opciones y ajustes** → **Indicar qué sitios deben abrirse** → **¿Qué sitios deben abrirse?**, escriba la dirección del sitio (por ejemplo `youtube.com`), pulse **Guardar** y pulse **Conectar**.
4. Haga clic en **Velocidad y limpieza** para comprobar el rendimiento y si la dirección del servidor está marcada como proxy ([Compruebe la velocidad y la dirección](check-connection.es.md)).
5. Si usa una aplicación de vídeo de escritorio en lugar del navegador, active **Todo el ordenador** ([Elija qué pasa por la VPN](whole-computer.es.md)).

## En un teléfono Android

1. Abra [Workbench VPN](phone-android.es.md), toque **Para qué: todo** y elija **Vídeo** para que la aplicación prefiera servidores más rápidos y estables.
2. Elija un país en **Países** si lo necesita y toque **Conectar**. Revise **Más** → **Qué se abre** para probar sitios habituales.

## Si no ha funcionado

- El servicio dice que usa una VPN o proxy. Los servidores públicos gratuitos suelen ser detectados. Pruebe **Otro servidor**, use [su propio proxy](own-proxy.es.md) o use **Todos excepto** solo si acepta compartir su dirección IP con el sitio y sus subdominios.
- El vídeo se sigue cortando. En un ordenador, [pruebe la conexión de vídeo](../vpn/network-modes.md) a través del servidor actual. Esto mide la velocidad y las pausas. No puede comprobar su acceso a una película en concreto.
- Para ver contenido en un televisor o una consola, consulte [Un televisor, una consola o un router](tv-console-router.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
