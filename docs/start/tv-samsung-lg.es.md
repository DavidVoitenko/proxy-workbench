---
layout: guide
lang: es
title: "Televisores Samsung y LG a través de una VPN"
description: "Nuestra aplicación VPN no se instala en Tizen ni en webOS. Use una pasarela doméstica o un ordenador o teléfono junto al televisor."
entrance: open
order: 20.3
---

# Televisores Samsung y LG a través de una VPN

[English](tv-samsung-lg.md)

Los televisores Samsung usan Tizen y los LG usan webOS. Nuestra aplicación no se puede instalar en ellos. Sus ajustes de red permiten escribir la dirección, la máscara, la puerta de enlace y el DNS ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), pero no tienen menú para un proxy HTTP, así que no se puede introducir una dirección y un puerto de nuestro programa.

## A través de la pasarela doméstica

**Qué necesita:** un ordenador Linux que esté siempre encendido y conectado al router por cable. [Configure primero la pasarela](home-gateway.es.md): le mostrará los cuatro números para el televisor.

1. Samsung: abra Configuración → General (o Conexión) → Red → Estado de la red → Config. IP. Cambie Ajuste de IP y Ajuste de DNS a Introducir manualmente.
2. LG con webOS 6 o posterior: abra Todos los ajustes → General → Red, elija la conexión por cable o Wi-Fi y luego Editar (en Wi-Fi: Ajustes avanzados de Wi-Fi). Desactive Establecer automáticamente. En modelos anteriores, empiece en Todos los ajustes → Red o Conexión.
3. Escriba la dirección IP, la máscara de subred, la puerta de enlace y el DNS que muestra la pasarela y conéctese.
4. Para volver atrás, póngalo todo en automático otra vez.

Además, [compruebe IPv6](home-gateway.es.md#compruebe-ipv6) en el router o parte del tráfico se saltará la VPN.

<a id="through-a-windows-computer"></a>

## A través de un ordenador Windows

El televisor se conecta al propio Wi-Fi del ordenador.

1. En Proxy Workbench elija **Internet**, pulse **Conectar**, abra **Todas las opciones y ajustes** y active **Todo el ordenador**. Pulse **Sí** cuando Windows lo pida.
2. En Windows abra Configuración → Red e internet → Zona con cobertura inalámbrica móvil y actívela.
3. En el televisor, conéctese a esa red Wi-Fi.

Algunas versiones de Windows comparten la conexión normal por fuera de la VPN. Si el televisor sigue mostrando su país habitual, use la pasarela o un [cable desde el ordenador](xbox.es.md#cable-ethernet-desde-un-ordenador-windows).

## Mostrar la pantalla de un ordenador o teléfono

Así el vídeo se reproduce en su dispositivo, a través de su VPN, y el televisor solo muestra la imagen.

- Lo más sencillo es un cable HDMI desde un ordenador.
- Sin cable: desde Windows pulse [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display), desde Mac use [duplicación de pantalla](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac) y desde un teléfono use [duplicación en Samsung](https://www.samsung.com/us/support/answer/ANS10001896/) o [duplicación en LG](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809). No todos los modelos admiten cada opción.
- Duplique toda la pantalla. El botón de enviar dentro de un vídeo hace que el televisor cargue el vídeo por su cuenta, fuera de la VPN.
- Samsung aconseja desactivar la VPN si la duplicación muestra un error de configuración VPN. En ese caso, use el cable. Algunos servicios de pago no permiten duplicar pantalla.

El punto de acceso de un teléfono no sirve aquí: nuestra aplicación móvil comparte la VPN mediante dirección y puerto, y estos televisores no tienen dónde escribirlos.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
