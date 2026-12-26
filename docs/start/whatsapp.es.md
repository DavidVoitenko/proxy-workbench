---
layout: guide
lang: es
title: "Mensajes y llamadas de WhatsApp"
description: "Solucione las llamadas de WhatsApp con una VPN con UDP o ejecute el proxy oficial de chat de WhatsApp para mensajes."
entrance: open
order: 30
---

# Mensajes y llamadas de WhatsApp

[English](whatsapp.md)

Los mensajes de WhatsApp no se envían o las llamadas de voz y vídeo se quedan reconectando y se cortan.

## Llamadas y mensajes en un teléfono Android

1. Abra [Workbench VPN](phone-android.es.md), toque **Para qué: todo** y elija **Llamadas** para que la aplicación seleccione servidores que pasan UDP con una latencia baja y estable.
2. Toque **Conectar** y asegúrese de conectarse mediante un servidor, no **Sin servidor**.
3. Si las llamadas siguen entrecortadas, abra **Más** → **Juegos y llamadas** y toque **Buscar servidor para jugar** para comparar los tiempos de respuesta UDP.

## Llamadas y mensajes en un ordenador

1. Abra Proxy Workbench, elija **Internet**, pulse **Conectar** y active **Todo el ordenador** ([Elija qué pasa por la VPN](whole-computer.es.md)).
2. Las llamadas de WhatsApp necesitan los puertos UDP y TCP 3478, 3480 y 3484 ([Preguntas frecuentes sobre llamadas de WhatsApp](https://faq.whatsapp.com/1318057905455179)). Un proxy solo para el navegador no transporta llamadas.

## Proxy para mensajes sin VPN en el teléfono

1. En un ordenador con Linux y Docker, use `proxy-workbench whatsapp-proxy`. Revise el plan (`plan`), verifique la imagen, inicie el proxy (`start`) y obtenga las instrucciones de configuración (`guide`) ([guía de proxy de WhatsApp](../gateway/whatsapp-proxy.md)).
2. Use una red de confianza. Cualquiera que pueda alcanzar los puertos abiertos puede usar el proxy. En su teléfono, abra Ajustes de WhatsApp → Almacenamiento y datos → Proxy e introduzca la dirección ([Preguntas frecuentes sobre proxy de WhatsApp](https://faq.whatsapp.com/520504143274092)).

El proxy de chat integrado de WhatsApp transporta texto y archivos multimedia, no llamadas de voz ni de vídeo. Los mensajes siguen cifrados de extremo a extremo por WhatsApp.

## Si no ha funcionado

- Las llamadas se siguen reconectando. Algunos servidores gratuitos bloquean o descartan UDP. Pulse **Otro servidor** o elija un país más cercano. Para llamadas habituales, [su propio servidor](own-server.es.md) es más estable.
- WhatsApp Web funciona, pero la aplicación de escritorio no. Asegúrese de que **Todo el ordenador** esté activado.
- Los mensajes se detienen tras parar el proxy de Docker. Desactive el ajuste de proxy en WhatsApp.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
