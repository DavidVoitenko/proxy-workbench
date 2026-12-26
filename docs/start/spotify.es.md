---
layout: guide
lang: es
title: "Spotify a través de Proxy Workbench"
description: "Introduzca la dirección de proxy local en Spotify en un ordenador o conecte Spotify en Android."
entrance: open
order: 25
---

# Spotify a través de Proxy Workbench

[English](spotify.md)

Spotify no se abre en su red o quiere que solo la aplicación de escritorio de Spotify use Proxy Workbench.

## En un ordenador

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las opciones y ajustes** y luego **Elegir qué sitios pasan por la conexión**.
3. Elija **Solo los programas que configure yo** y pulse **Guardar** (o deje el modo VPN normal si otras aplicaciones también lo necesitan; consulte [Un programa a través de la VPN](one-program.es.md)).
4. Elija un **País** si lo necesita. Pulse **Conectar**. Las demás aplicaciones mantendrán su conexión habitual y pueden mostrar su dirección.
5. Abra **Detalles** y copie la **Dirección local** (`127.0.0.1` y el número de puerto).
6. En la aplicación de escritorio de Spotify, abra el menú de su perfil → Configuración, desplácese hasta Ajustes de proxy, elija HTTP o SOCKS5, introduzca `127.0.0.1` y ese puerto, y reinicie Spotify.

## En un teléfono Android

Spotify en Android no tiene campo de proxy. Abra [Workbench VPN](phone-android.es.md), elija un país compatible en **Países** y toque **Conectar**.

## Qué dicen las reglas de Spotify

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) señala que las VPN o proxies pueden provocar un error de protección y pide a los usuarios desactivarlos. El país de su cuenta está vinculado al lugar donde se registró y a su método de pago ([Configuración de país o región de Spotify](https://support.spotify.com/us/article/country-region-settings/)). No introduzca su contraseña de Spotify ni los datos de su tarjeta a través de servidores públicos gratuitos ([¿Es seguro?](is-it-safe.es.md)).

## Si no ha funcionado

- Spotify dice que no puede procesar la solicitud. Pulse **Otro servidor** o pruebe [su propio proxy](own-proxy.es.md) si una dirección compartida está marcada.
- No aparece la sección de proxy o no funciona. Vuelva a poner el proxy de Spotify en Sin proxy o Detección automática, luego cambie Proxy Workbench de nuevo a **Todos** y active **Todo el ordenador** ([Elija qué pasa por la VPN](whole-computer.es.md)).
- Spotify deja de funcionar al cerrar Proxy Workbench. Vuelva a poner la configuración de proxy de Spotify en Detección automática o Sin proxy cuando la aplicación no esté en ejecución.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
