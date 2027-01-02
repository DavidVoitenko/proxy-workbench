---
layout: guide
lang: es
title: "Fire TV Stick: instale nuestra aplicación VPN"
description: "Instale Workbench VPN en un Fire TV con Fire OS 7 o posterior, úsela con el mando y bórrela cuando quiera."
entrance: open
order: 20.6
---

# Fire TV Stick: instale nuestra aplicación VPN

[English](fire-tv.md)

**El botón que necesita: Conectar**

## ¿Sirve para mi Fire TV?

Abra Configuración → Mi Fire TV (o Dispositivo y software) → Acerca de y mire la versión del sistema.

- **Fire OS 7 o posterior:** la aplicación se puede instalar. Según la [lista de Amazon](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html), entre estos se incluyen Fire TV Stick 4K (2023), 4K Max (2023) y 4K Plus (2025). También sirven el Stick de 3.ª generación, el Stick Lite y el primer 4K Max.
- **Fire OS 6 o anterior:** no se instalará, porque nuestra aplicación necesita Android 8 y [Fire OS 6 es Android 7.1](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** nuestro archivo de Android no se instala ahí. Entre esos sticks están, por ejemplo, 4K Select y los sticks de 2026; consulte [la lista](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Si no sirve para el suyo, use un cable HDMI desde un ordenador o un [router con su propio servidor](tv-console-router.es.md#para-usuarios-con-experiencia-un-router).

## Instale nuestra aplicación de Android

1. Abra Configuración → Mi Fire TV → Acerca de, elija el nombre del dispositivo y pulse el botón central 7 veces. Aparecerán las Opciones para desarrolladores.
2. En la tienda de aplicaciones de Amazon instale una aplicación que descargue archivos desde una dirección web, como Downloader.
3. En Opciones para desarrolladores [permita aplicaciones de orígenes desconocidos](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (o Instalar apps desconocidas) para esa aplicación.
4. Dentro de ella, abra la [página de descarga](https://proxyworkbench.com/download.es.html) y descargue el archivo `android-armv7.apk` ([qué archivo elegir](../phone/personal-vpn-android.md#which-file-to-take)). Si el Fire TV lo rechaza, pruebe con `android-arm64.apk`.
5. Instálelo, abra **Workbench VPN** y vuelva a desactivar el permiso del paso 3.
6. Pulse **Conectar**, elija **Entendido, conectar** (incluye servidores de desconocidos) o **Sin servidores de otras personas**, y acepte la solicitud de VPN.

No escriba contraseñas ni acceda a su banco a través de servidores de desconocidos.

## El mando en nuestra aplicación de Android

- Las flechas mueven el contorno brillante, el botón central confirma y Atrás vuelve a la pantalla anterior.
- Pulse hacia abajo desde la última fila para llegar a **Inicio**, **Países** y **Más**.
- Un televisor no tiene cámara: allí no se puede escanear el código QR de su propio servidor.
- Si la aplicación dice que Android no mostró la ventana de permiso, la VPN no puede arrancar. Desactive otra VPN configurada como permanente; si eso no ayuda, use el cable o el router.

## Eliminar la aplicación

Pulse **Desconectar** y después en el Fire TV abra Configuración → Aplicaciones → Gestionar aplicaciones instaladas → Workbench VPN → [Desinstalar](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
