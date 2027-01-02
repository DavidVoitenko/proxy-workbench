---
layout: guide
lang: es
title: "Compartir la VPN de un teléfono con otro teléfono u ordenador"
description: "Envíe una VPN de Android a un segundo teléfono, por cable USB o como proxy, y tres opciones que funcionan con un iPhone."
entrance: open
order: 2.25
---

# Compartir la VPN de un teléfono con otro teléfono u ordenador

[English](share-from-phone.md)

Tiene una VPN funcionando en su teléfono y quiere compartirla con un segundo teléfono o un ordenador, o intentó compartirla desde un iPhone y no funcionó.

## De Android a un segundo teléfono

1. En el primer teléfono Android, conecte Workbench VPN mediante un servidor. El modo directo sin servidor no permite compartir.
2. Active el punto de acceso Wi-Fi del teléfono o conecte ambos teléfonos a la misma red Wi-Fi (que no sea de invitados).
3. Abra **Más → Compartir la VPN** y pulse **Compartir**. Aparecerán un código QR, **Dirección** y **Puerto** (normalmente `8899`).
4. En el segundo teléfono, escanee el código QR:
   - Android con Workbench VPN: pulse **Conectar a través de este teléfono**. Todas las aplicaciones pasan por el primer teléfono, incluidas llamadas y juegos por UDP cuando el servidor admite UDP.
   - iPhone: abra la página de configuración, copie la dirección `/proxy.pac`, luego abra Ajustes → Wi-Fi → i → Configurar proxy → Automático y péguela en URL (o introduzca **Dirección** y **Puerto** manualmente).
   - Android sin la aplicación: abra los ajustes de esta red Wi-Fi, elija un proxy manual e introduzca **Dirección** y **Puerto**.
5. Intente abrir un sitio en el segundo teléfono. Pulse **Sí, permitir** en el primer teléfono Android y vuelva a cargar la página en el segundo.

Con el proxy manual o `/proxy.pac`, las aplicaciones que ignoran el proxy pueden mostrar su dirección. Restaure los ajustes anteriores del proxy cuando termine.

## De Android a un ordenador por USB o Wi-Fi

De forma predeterminada, el [punto de acceso y el anclaje por USB de Android](https://support.google.com/android/answer/9059108) omiten las aplicaciones VPN ([VpnService](https://developer.android.com/reference/android/net/VpnService)). Use **Compartir la VPN** en su lugar:

1. Conecte Workbench VPN mediante un servidor en el teléfono Android.
2. Para un cable USB (Windows, Linux o macOS cuando se admite Ethernet por USB), conecte un cable de datos y active primero el anclaje por USB en los ajustes de red de Android. Para uso inalámbrico, active el punto de acceso Wi-Fi o use la misma red Wi-Fi.
3. Abra **Más → Compartir la VPN** y pulse **Compartir**. La aplicación muestra la **Dirección** local, el **Puerto** (normalmente `8899`) y el enlace `/proxy.pac`.
4. En el ordenador, configure esa URL `/proxy.pac` o un proxy manual HTTP/HTTPS con **Dirección** y **Puerto** (usuario y contraseña vacíos): Windows (Configuración → Red e Internet → Proxy), macOS (Ajustes del Sistema → Red → Detalles → Proxies), los ajustes de red de Linux o un solo programa.
5. Abra cualquier sitio en el ordenador y pulse **Sí, permitir** en el teléfono Android.

Solo las aplicaciones que usan el proxy envían tráfico TCP por el teléfono. Los juegos que usan UDP y las aplicaciones que ignoran el proxy pueden mostrar su dirección. Restaure el ajuste anterior del proxy cuando termine. Si la función de compartir se detiene, el teléfono intenta reanudarla cuando vuelve la VPN. Una dirección nueva del punto de acceso Wi-Fi puede requerir permiso de nuevo.

## Tres opciones si tiene un iPhone

El [Punto de acceso personal](https://support.apple.com/en-us/111785) de iOS comparte los datos móviles directamente y no envía el tráfico de aplicaciones VPN de terceros a otros dispositivos. Use una de estas tres opciones en su lugar:

1. Active Punto de acceso personal en el iPhone solo para internet y ejecute [Proxy Workbench en el ordenador](connect.es.md) o [Workbench VPN en Android](phone-android.es.md).
2. Ejecute [Proxy Workbench en un ordenador](phone-iphone.es.md) en la misma red Wi-Fi y comparta la VPN con el iPhone y otros dispositivos (o use una [pasarela doméstica en Linux](home-gateway.es.md)).
3. Configure una conexión a [su propio servidor](i-have-a-key.es.md) en un [router](home-router.es.md) y compruebe la conexión en cada dispositivo.

## Si no ha funcionado

- El teléfono Android no pide permiso. Active el anclaje por USB o el punto de acceso Wi-Fi antes de pulsar **Compartir**, y evite redes Wi-Fi de invitados que aíslen los dispositivos.
- No hay internet después de detenerlo. Restaure los ajustes anteriores del proxy en el segundo teléfono u ordenador.
- Nota de privacidad. No introduzca contraseñas ni abra la banca en línea a través de servidores gratuitos de desconocidos ([¿Es seguro?](is-it-safe.es.md)).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
