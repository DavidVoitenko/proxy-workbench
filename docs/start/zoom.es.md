---
layout: guide
lang: es
title: "Zoom y videollamadas"
description: "Solucione los problemas cuando las llamadas de Zoom se congelan o no se conectan y elija un servidor adecuado para videollamadas."
entrance: open
order: 32
---

# Zoom y videollamadas

[English](zoom.md)

Las reuniones de Zoom se congelan, pierden el audio o no logran conectarse en su red.

## Qué hacer

1. La [guía de red de Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) recomienda no pasar el audio y el vídeo en tiempo real por proxies web porque añaden retraso. Si acepta que Zoom vea su dirección IP, puede excluirlo siguiendo [Un programa a través de la VPN](one-program.es.md).
2. Si su red bloquea Zoom, abra Proxy Workbench, elija **Internet**, pulse **Conectar** y active **Todo el ordenador** ([Elija qué pasa por la VPN](whole-computer.es.md)) para que los flujos multimedia UDP de Zoom (puertos 3478, 3479 y 8801 a 8810 según el [Soporte de Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)) pasen por la VPN.
3. Elija un país cercano en **País** ([Elija un país](choose-country.es.md)).
4. Pulse **Velocidad y limpieza** antes de la reunión para comprobar la velocidad y la estabilidad ([Compruebe la velocidad y la dirección](check-connection.es.md)).
5. Entre en una llamada de prueba breve para comprobar el micrófono y la cámara.

## En un teléfono Android

1. Abra [Workbench VPN](phone-android.es.md), toque **Para qué: todo** y elija **Llamadas**.
2. Toque **Conectar** y, si el sonido llega tarde, compruebe el retraso de UDP en **Más** → **Juegos y llamadas**.

Los servidores públicos gratuitos pueden ir lentos o desconectarse en mitad de una llamada. Para llamadas de trabajo o reuniones largas, [su propio servidor](own-server.es.md) es más estable.

## Si no ha funcionado

- Audio o vídeo entrecortados. Elija un país más cercano o pulse **Otro servidor**, y desactive el vídeo HD durante la llamada.
- Zoom muestra un error de red. Confirme que **Todo el ordenador** esté activado. En redes del trabajo o de centros educativos, los cortafuegos estrictos pueden bloquear UDP por completo.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
