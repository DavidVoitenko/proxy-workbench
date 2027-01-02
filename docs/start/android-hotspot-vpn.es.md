---
layout: guide
lang: es
title: "El punto de acceso de Android no comparte la VPN"
description: "Por qué el punto de acceso normal de Android se salta la VPN y cómo compartir Workbench VPN con un portátil, tableta, televisor o consola."
entrance: open
order: 2.2
---

# El punto de acceso de Android no comparte la VPN

[English](android-hotspot-vpn.md)

En un Android normal, el tráfico del punto de acceso va directamente a su operador móvil y se salta cualquier aplicación VPN ([punto de acceso de Android](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). Por eso los dispositivos conectados a su punto de acceso ven su dirección habitual. Para pasarlos por la VPN, active **Compartir la VPN** en **Workbench VPN**.

Cuando su punto de acceso está activo, **Workbench VPN** muestra esta línea en la pantalla principal: **«Estás compartiendo internet. Esos dispositivos pasan por fuera de la VPN.»**

**El botón que necesita: Compartir la VPN** (en Android)

## Cómo compartir la VPN en Android

1. Conecte **Workbench VPN** a través de un servidor. El modo sin servidor no permite compartirla.
2. Active el punto de acceso del teléfono o conecte ambos dispositivos a la misma red Wi-Fi.
3. En la pantalla principal, pulse **Compartir la VPN con un televisor** (o abra **Más → Compartir la VPN**) y pulse **Compartir**. Aparecerán un código QR, **Dirección** y **Puerto** (normalmente el puerto `8899`).
4. Conecte el otro dispositivo al mismo punto de acceso o Wi-Fi y configúrelo:
   - **Teléfono o tableta:** apunte la cámara al código QR. Se abrirá una página de configuración con pasos y botones para copiar. En iPhone y iPad, configure **Ajustes → Wi-Fi → i → Configurar proxy → Automático** con la dirección `/proxy.pac` de esa página. En otro teléfono Android con **Workbench VPN**, pulse **Conectar a través de este teléfono**.
   - **Ordenador, televisor o consola:** abra los ajustes de red, elija proxy manual e introduzca la **Dirección** y el **Puerto** que muestra el teléfono. Deje vacíos el usuario y la contraseña.
5. Cuando el otro dispositivo abra realmente un sitio a través del proxy, el primer teléfono preguntará si es suyo. Pulse **Sí, permitir**.

Abrir la página de configuración o `/proxy.pac` no activa el aviso de permiso. Cada dispositivo autorizado solo queda permitido durante esta sesión.

## Qué pasa por la VPN

- Mediante un ajuste de proxy (ordenador, iPhone, iPad, televisor, consola): navegadores, vídeo y descargas pasan por el teléfono (solo TCP). La mayoría de los juegos en línea por UDP y las aplicaciones que ignoran los ajustes de proxy pasan por fuera de la VPN.
- **En otro teléfono Android con Workbench VPN:** todas las aplicaciones pasan por el primer teléfono, incluidas las llamadas y los juegos por UDP si el servidor activo admite UDP.
- **Android TV o TV box:** es mejor instalar [Workbench VPN directamente en el televisor](android-tv.es.md).

Más detalles y solución de problemas: [Un televisor, una consola o un router: desde un teléfono Android](tv-console-router.es.md#desde-un-teléfono-android).

## Al terminar

1. Pulse **Desconectar** junto a un solo dispositivo, o **Dejar de compartir** en Android para detenerlo para todos. También se detiene automáticamente si se corta la VPN o el Wi-Fi.
2. En el otro dispositivo, vuelva a poner el proxy manual o automático en **Desactivado**, o se quedará sin internet.

No abra el banco ni escriba contraseñas a través de servidores gratuitos de desconocidos ([¿Es seguro?](is-it-safe.es.md)).

Para un segundo teléfono, un ordenador por cable USB, usar el teléfono como proxy o tres opciones con un iPhone, consulte [Compartir la VPN de un teléfono con otro teléfono u ordenador](share-from-phone.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
