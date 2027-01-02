---
layout: guide
lang: es
title: "Un televisor, una consola o un router"
description: "Lleve la VPN a un televisor, una PlayStation, una Switch, una Xbox, un Apple TV o a toda la casa."
entrance: open
order: 16
---

# Un televisor, una consola o un router

[English](tv-console-router.md)

No siempre se puede instalar una VPN en una consola o un televisor. Un proxy es una dirección de su teléfono u ordenador que envía el tráfico web a través de la VPN. Puede ayudarle el ordenador, el teléfono Android o el router. Busque su dispositivo.

| Dispositivo | Qué puede ayudar | ¿Debe quedarse encendido el ordenador? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.es.md), [Nintendo Switch y Switch 2](nintendo-switch.es.md), televisor con ajustes de proxy | Una dirección y un puerto de un teléfono Android o del ordenador | Sí (o un teléfono) |
| [Un teléfono Android anterior a la versión 8](#old-phone) | Una dirección y un puerto desde un ordenador | Sí |
| [Android TV, Google TV, decodificadores y Fire TV](android-tv.es.md) | Nuestra aplicación directamente en el televisor | No |
| [Xbox (Series X, Series S, One)](xbox.es.md) | Wi-Fi temporal con un botón en Windows 11 24H2+, una zona Wi-Fi o un cable Ethernet desde Windows, un router o una [pasarela Linux por cable](home-gateway.es.md) | Sí, o un router / Linux |
| [Apple TV (tvOS)](apple-tv.es.md) | Una aplicación gratuita del App Store (tvOS 17+), una [pasarela Linux por cable](home-gateway.es.md), un router, duplicar pantalla con AirPlay o un cable HDMI | No (app/router) / Linux |
| [Televisores sin Android (Samsung, LG)](tv-samsung-lg.es.md) | Un cable HDMI, duplicar toda la pantalla, un router o una [pasarela Linux por cable](home-gateway.es.md) (proxy solo en muy pocos modelos) | Sí, o un router / Linux |
| Toda la casa | Un router y su propio servidor, o una [pasarela Linux por cable](home-gateway.es.md) | No (router) / Linux |

Guías breves por dispositivo: [PlayStation](playstation.es.md) · [Nintendo Switch](nintendo-switch.es.md) · [Xbox](xbox.es.md) · [Apple TV](apple-tv.es.md) · [Android TV, Fire TV, Apple TV, Samsung y LG](android-tv.es.md) · [VPN para toda la casa](home-gateway.es.md) · [Qué opción sirve para mi televisor](tv-brands.es.md) · [Fire TV Stick](fire-tv.es.md) · [Samsung y LG](tv-samsung-lg.es.md).

## PlayStation, Nintendo Switch o televisor con ajustes de proxy (desde un ordenador)

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala con seguridad](../program/download-warnings.md#if-your-system-warns-about-a-download). Pulse **Conectar**.
2. Pulse **Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router**, después **Televisor y consola** y **Consola o televisor con ajustes de proxy**.
3. Pulse **Mostrar dirección y puerto**. En esa página aparecen **Dirección** y **Puerto** (normalmente el puerto es `8888`, `8080` o `3128`). Si usa una red Wi-Fi pública sin contraseña, la aplicación se lo pregunta primero porque otras personas comparten esa red.
4. En la consola o el televisor, abra los ajustes de red, elija su red doméstica, active el servidor proxy e introduzca esa dirección y ese puerto. Deje vacíos el usuario y la contraseña.
5. Inicie la comprobación de internet en la consola. Puede fallar la primera vez. El ordenador le preguntará si el dispositivo es suyo: pulse **Sí, permitir**.
6. Vuelva a iniciar la comprobación en la consola.

El ordenador muestra **Funciona a través de este ordenador.** junto al dispositivo. Pueden usarlo hasta 8 dispositivos a la vez, y el acceso sigue guardado tras reiniciar si se conectan a la misma red doméstica. Pulse **Quitar** junto a un dispositivo o **Desactivar para todos** para detenerlo. Los dispositivos solo acceden a internet, nunca al propio ordenador ni al resto de su red doméstica.

La tienda, los vídeos y las descargas pasan por el ordenador. La mayoría de los juegos en línea pasan por fuera del proxy; para ellos necesita un router. Cuando apague el ordenador, desactive también el proxy en la consola o se quedará sin internet.

<a id="old-phone"></a>

## Un teléfono Android anterior a la versión 8

1. Siga los pasos 1 a 3 anteriores en el ordenador para obtener la **Dirección** y el **Puerto**.
2. En el teléfono, abra **Ajustes → Wi-Fi** (o **Red e Internet → Wi-Fi**). Mantenga pulsada su red Wi-Fi doméstica, o pulse su icono de ajustes, y elija **Modificar red**.
3. Abra **Opciones avanzadas**, cambie **Proxy** a **Manual**, introduzca la **Dirección** y el **Puerto** del ordenador y pulse **Guardar**.
4. Abra una página en el navegador del teléfono. Puede fallar la primera vez. En el ordenador, pulse **Sí, permitir** y recargue la página en el teléfono.

Algunas aplicaciones ignoran el proxy de Wi-Fi y no pasan por el ordenador. Cuando el ordenador esté apagado o salga de casa, vuelva a poner **Proxy** en **Ninguno** en los mismos ajustes de Wi-Fi, o el teléfono no tendrá internet en esa red.

## Desde un teléfono Android

En un Android TV, Google TV o decodificador, instale Workbench VPN directamente en el televisor. Para una PlayStation, Switch, otro televisor con un menú de proxy o una tableta conectada a la misma red Wi-Fi o a la zona Wi-Fi del teléfono, el teléfono puede compartir su VPN ([por qué el punto de acceso normal no comparte la VPN](android-hotspot-vpn.es.md)):

1. Conecte Workbench VPN en el teléfono a través de un servidor. No se puede compartir en modo directo sin servidor.
2. En la pantalla principal pulse **Compartir la VPN con un televisor** (o abra **Más → Compartir la VPN**) y pulse **Compartir**. En esa página aparecen **Dirección** y **Puerto** (normalmente el puerto es `8899`).
3. En el televisor, la consola o la tableta, abra los ajustes de red, conéctese a la misma red Wi-Fi o zona Wi-Fi, elija un proxy manual e introduzca esa dirección y ese puerto. Deje vacíos el usuario y la contraseña.
4. Cuando el dispositivo se conecte, el teléfono le preguntará si es suyo. Pulse **Sí, permitir**. El dispositivo aparecerá en **Dispositivos permitidos** y solo tendrá permiso durante esta sesión.

Con un proxy configurado en el televisor o la consola, la tienda, los vídeos y las descargas pasan por el teléfono (solo TCP), mientras que los juegos en línea y las aplicaciones que ignoran el proxy del dispositivo pasan por fuera. La conexión compartida se detiene automáticamente si se pierde la VPN o el Wi-Fi; puede pulsar **Desconectar** junto a cualquier dispositivo permitido o **Dejar de compartir** cuando quiera. Después, desactive el proxy en el televisor o la consola para que vuelva a tener internet.

## Compartir la VPN con cualquier dispositivo mediante un código QR

1. En el teléfono Android con una conexión VPN activa a través de un servidor, abra **Compartir la VPN** y active la conexión compartida. El teléfono muestra un código QR y la dirección y el puerto locales.
2. En el otro dispositivo, conéctese a la misma red Wi-Fi o a la zona Wi-Fi del teléfono.
3. En un teléfono o una tableta, apunte la cámara al código QR. Se abrirá una página con los pasos para este dispositivo y botones para copiar la dirección y el puerto. Un ordenador, un televisor o una consola no tienen cámara: escriba la dirección y el puerto que aparecen en la pantalla del teléfono.
   - **iPhone y iPad:** siga los pasos de **Ajustes → Wi-Fi → i → Configurar proxy → Automático** con la dirección `/proxy.pac` que aparece en la página, o configure un proxy manual.
   - **Otro teléfono Android:** si hace falta, descargue Workbench VPN directamente desde el primer teléfono y pulse **Conectar a través de este teléfono** para añadir este teléfono como servidor y conectarse. Las llamadas y los juegos en línea también funcionan a través del primer teléfono cuando el servidor actual admite UDP. También se muestran los pasos para configurar manualmente el proxy de Wi-Fi.
   - **Windows, macOS y Linux:** use la dirección del script de configuración automática (`/proxy.pac`) en los ajustes de proxy del sistema o configure un proxy manual.
   - **ChromeOS, televisores y navegadores de consolas:** introduzca manualmente la dirección y el puerto y deje vacíos el usuario y la contraseña.
4. Cuando el otro dispositivo use el proxy, el primer teléfono le preguntará si el dispositivo es suyo. Abrir la página de configuración o `/proxy.pac` no provoca esta pregunta. Pulse **Sí, permitir** una vez para esta sesión.

El archivo `/proxy.pac` envía los sitios públicos a través del teléfono sin recurrir a una conexión directa y mantiene directas solo las direcciones de la red doméstica. Los navegadores, los vídeos y las descargas pasan por el teléfono, mientras que la mayoría de los juegos en línea y algunas aplicaciones ignoran el proxy y pasan por fuera. Otro teléfono Android con Workbench VPN envía todas las aplicaciones a través del primer teléfono, incluidas las llamadas y los juegos por UDP cuando el servidor admite UDP. Cuando deje de compartir, desactive el proxy en el otro dispositivo para que vuelva a tener internet.

## Apple TV, Samsung, LG o Xbox

- **Xbox (Series X|S, One):** no tiene ajustes de proxy. Use el botón **Compartir la VPN por wifi** en Proxy Workbench en Windows 11 24H2+ (en **Televisor y consola**, ejecutándolo como administrador y poniendo manualmente el DNS `1.1.1.1` / `1.0.0.1` en la consola), una zona Wi-Fi móvil de Windows con **Todo el ordenador**, un cable Ethernet con la conexión compartida a internet de Windows o un router. Consulte [Xbox](xbox.es.md).
- **Apple TV (tvOS):** los modelos de consumo no tienen un menú de proxy manual en los ajustes de Wi-Fi (solo perfiles de configuración mediante MDM). Consulte [Apple TV a través de una VPN](apple-tv.es.md) para ver aplicaciones gratuitas del App Store (tvOS 17+), la pasarela doméstica de Linux, duplicación con AirPlay, HDMI o un router.
- **Samsung (Tizen) y LG (webOS):** los modelos de consumo normalmente no tienen un menú de proxy (solo IP y DNS). Conecte un ordenador con un cable HDMI y duplique toda la pantalla.
- El botón para enviar un vídeo o usar AirPlay dentro del reproductor no sirve: el televisor carga el vídeo por su cuenta, sin pasar por la VPN. Duplique toda la pantalla (algunos servicios de pago prohíben duplicarla).

## Para usuarios con experiencia: un router

El router necesita [un servidor propio](i-have-a-key.es.md). Los servidores gratuitos se interrumpen a menudo y, cuando eso pasa, toda la casa se quedaría sin internet. En **Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router → Router**, la aplicación crea un archivo para routers con WireGuard u OpenClash y explica qué hacer con él.

## Si no funciona

- **El teléfono o el ordenador no pregunta nada.** La consola debe estar en la misma red doméstica. Una red de invitados mantiene los dispositivos separados. Si el cortafuegos del ordenador pregunta por conexiones entrantes, permítalas.
- **Funcionó, pero dejó de hacerlo.** Es posible que el router haya asignado otra dirección al ordenador o al teléfono, o que se haya detenido la conexión compartida del teléfono. La página muestra la dirección actual: vuelva a introducirla en la consola.
- **No hay internet después de detenerlo.** Desactive el proxy en los ajustes de red de la consola o el televisor.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
