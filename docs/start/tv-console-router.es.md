---
layout: guide
lang: es
title: "Un televisor, una consola o un router"
description: "Lleve la VPN a un televisor, una PlayStation, una Switch, una Xbox o a toda la casa."
entrance: open
order: 18
---

# Un televisor, una consola o un router

[Русский](tv-console-router.ru.md)

No siempre se puede instalar una VPN en una consola o un televisor. Puede ayudarle el ordenador, el teléfono Android o el router. Busque su dispositivo.

| Dispositivo | Qué puede ayudar | ¿Debe quedarse encendido el ordenador? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.es.md), [Nintendo Switch y Switch 2](nintendo-switch.es.md), televisor con ajustes de proxy | Una dirección de un teléfono Android o del ordenador | Sí (o un teléfono) |
| [Android TV, Google TV y dispositivos Fire TV](android-tv.es.md) | Nuestra aplicación directamente en el televisor | No |
| [Xbox](xbox.es.md), [televisores sin Android (Samsung, LG)](android-tv.es.md#televisores-sin-android-samsung-lg-y-otros) | Un punto de acceso de Windows, un cable desde el ordenador o un router | Sí, o un router |
| Toda la casa | Un router y su propio servidor | No |

Guías breves por dispositivo: [PlayStation](playstation.es.md) · [Nintendo Switch](nintendo-switch.es.md) · [Xbox](xbox.es.md) · [Android TV, Samsung y LG](android-tv.es.md).

## PlayStation, Nintendo Switch o televisor con ajustes de proxy

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.html) y [ábrala con seguridad](../program/download-warnings.md#if-your-system-warns-about-a-download). Pulse **Conectar**.
2. Pulse **Teléfono y otros dispositivos**, después **Televisor y consola** y **Consola o televisor con ajustes de proxy**.
3. Pulse **Mostrar dirección y puerto**.
4. En la consola, abra los ajustes de red, elija su red doméstica, active el servidor proxy y escriba esta dirección y este puerto. Deje vacíos el usuario y la contraseña.
5. Inicie la comprobación de internet en la consola. El ordenador le preguntará si el dispositivo es suyo: pulse **Sí, permitir**.
6. Vuelva a iniciar la comprobación en la consola.

La tienda, los vídeos y las descargas pasarán por el ordenador. La mayoría de los juegos en línea lo evitan; para ellos necesita un router. Cuando apague el ordenador, desactive también el proxy en la consola o se quedará sin internet.

## Desde un teléfono Android

En un Android TV o un decodificador, instale Workbench VPN directamente en el televisor. Para una PlayStation, Switch, otro televisor o una tableta conectados a la misma red Wi-Fi o al punto de acceso del teléfono, puede compartir la VPN del teléfono:

1. Conecte Workbench VPN en el teléfono a través de un servidor. El modo de conexión directa no se puede compartir.
2. Abra **Compartir la VPN con un televisor** y active la opción. La página muestra una dirección local y un puerto.
3. En el televisor, la consola o la tableta, abra los ajustes de red, conéctese a la misma red Wi-Fi o al punto de acceso, elija un proxy manual e introduzca esa dirección y ese puerto. Deje vacíos el usuario y la contraseña.
4. Cuando el dispositivo se conecte, el teléfono preguntará si es suyo. Pulse **Sí, permitir**. El dispositivo solo tendrá permiso durante esta sesión.

La tienda, los vídeos y las descargas pasan por el teléfono. Los juegos en línea y las aplicaciones que ignoran el proxy del dispositivo pasan por fuera. La conexión compartida se detiene automáticamente si se pierde la VPN o el Wi-Fi, y puede desconectar cualquier dispositivo permitido cuando quiera. Después, desactive el proxy en el televisor o la consola para que vuelva a tener internet.

## Otro televisor o una Xbox

- Conecte el ordenador al televisor con un cable HDMI y reproduzca el vídeo en el ordenador.
- El botón para enviar un vídeo a la tele no sirve: el televisor lo descarga por su cuenta y evita la VPN. Duplique la pantalla completa.
- La Xbox no tiene ajustes de proxy. Para ella solo sirve un router.

## Para usuarios con experiencia: un router

El router necesita [un servidor propio](i-have-a-key.es.md). Los servidores gratuitos se interrumpen a menudo y dejarían sin internet a toda la casa. En **Teléfono y otros dispositivos → Router**, la aplicación crea un archivo para routers con WireGuard u OpenClash y explica qué hacer con él.

## Si no funciona

- **El ordenador no pregunta nada.** La consola debe estar en la misma red doméstica. Una red de invitados mantiene los dispositivos separados. Si el ordenador pregunta por conexiones entrantes, permítalas.
- **Funcionó, pero dejó de hacerlo.** El router ha asignado otra dirección al ordenador. La página muestra la nueva: escríbala en la consola.

¿Algo no funciona? Pregúntele a una IA o [escriba al proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
