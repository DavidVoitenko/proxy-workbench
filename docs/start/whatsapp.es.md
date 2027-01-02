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

1. Abra [Workbench VPN](phone-android.es.md), toque **Para qué: todo** y elija **Llamadas** para que la aplicación seleccione servidores que pasan UDP con un retraso pequeño y estable.
2. Toque **Conectar** y asegúrese de conectarse mediante un servidor, no **Sin servidor**.
3. Si las llamadas siguen entrecortadas, abra **Más** → **Juegos y llamadas** y toque **Buscar servidor para jugar** para comparar los tiempos de respuesta UDP.

## Llamadas y mensajes en un ordenador

1. Abra Proxy Workbench, elija **Internet**, pulse **Conectar** y active **Todo el ordenador** ([Elija qué pasa por la VPN](whole-computer.es.md)).
2. Las llamadas de WhatsApp necesitan los puertos UDP y TCP 3478, 3480 y 3484 ([Preguntas frecuentes sobre llamadas de WhatsApp](https://faq.whatsapp.com/1318057905455179)). Un proxy solo para el navegador no sirve para llamadas.

## Proxy para mensajes sin VPN en el teléfono

1. En su servidor Linux con Docker, sustituya el ejemplo por su dirección IPv4 privada. Use una red de confianza. Cualquiera que pueda acceder a los puertos TCP 443 y 587 puede usar el proxy.

   ```sh
   proxy-workbench chat-proxy whatsapp --host 192.168.40.2 --confirm
   ```

2. Lea el plan y escriba `yes` para descargar la imagen oficial e iniciarla. Si solo quiere ver una vista previa, omita `--confirm`. Guarde el comando con `--stop` que aparece en pantalla.
3. Escanee el código QR con un teléfono que pueda acceder al servidor. Al abrir el enlace, la dirección puede enviarse a WhatsApp. Para configurarlo a mano, vaya a **Ajustes → Almacenamiento y datos → Proxy** ([ayuda de WhatsApp](https://faq.whatsapp.com/520504143274092)).
4. Para terminar, desactive el proxy en el teléfono y ejecute el comando guardado. Para archivos de configuración privados y el comando `whatsapp-proxy` existente, consulte la [guía del servidor](../gateway/whatsapp-proxy.md).

El proxy de chat integrado de WhatsApp sirve para texto y archivos multimedia, no para llamadas de voz ni de vídeo. Los mensajes siguen cifrados de extremo a extremo por WhatsApp.

## Si no ha funcionado

- Las llamadas se siguen reconectando. Algunos servidores gratuitos bloquean o descartan UDP. Pulse **Otro servidor** o elija un país más cercano. Para llamadas habituales, [su propio servidor](own-server.es.md) es más estable.
- WhatsApp Web funciona, pero la aplicación de escritorio no. Asegúrese de que **Todo el ordenador** esté activado.
- Los mensajes se detienen tras parar el proxy de Docker. Desactive el ajuste de proxy en WhatsApp.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
