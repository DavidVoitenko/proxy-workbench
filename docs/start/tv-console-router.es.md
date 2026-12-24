---
layout: guide
lang: es
title: "Un televisor, una consola o un router"
description: "Lleve la VPN a un televisor, una PlayStation, una Switch, una Xbox, un Apple TV o a toda la casa."
entrance: open
order: 18
---

# Un televisor, una consola o un router

[Русский](tv-console-router.ru.md)

No siempre se puede instalar una VPN en una consola o un televisor. Un proxy es una dirección de su teléfono u ordenador que envía el tráfico web a través de la VPN. Puede ayudarle el ordenador, el teléfono Android o el router. Busque su dispositivo.

| Dispositivo | Qué puede ayudar | ¿Debe quedarse encendido el ordenador? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.es.md), [Nintendo Switch y Switch 2](nintendo-switch.es.md), televisor con ajustes de proxy | Una dirección y un puerto de un teléfono Android o del ordenador | Sí (o un teléfono) |
| [Android TV, Google TV, decodificadores y Fire TV](android-tv.es.md) | Nuestra aplicación directamente en el televisor | No |
| [Xbox (Series X, Series S, One)](xbox.es.md) | Una zona Wi-Fi de Windows, un cable Ethernet desde Windows o un router | Sí, o un router |
| [Apple TV (tvOS)](android-tv.es.md#televisores-sin-android-samsung-lg-y-otros) | Un router, duplicar toda la pantalla con AirPlay o un cable HDMI | Sí, o un router |
| [Televisores sin Android (Samsung, LG)](android-tv.es.md#televisores-sin-android-samsung-lg-y-otros) | Un cable HDMI, duplicar toda la pantalla o un router (proxy solo en algunos modelos) | Sí, o un router |
| Toda la casa | Un router y su propio servidor | No |

Guías breves por dispositivo: [PlayStation](playstation.es.md) · [Nintendo Switch](nintendo-switch.es.md) · [Xbox](xbox.es.md) · [Android TV, Fire TV, Apple TV, Samsung y LG](android-tv.es.md).

## PlayStation, Nintendo Switch o televisor con ajustes de proxy (desde un ordenador)

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala con seguridad](../program/download-warnings.md#if-your-system-warns-about-a-download). Pulse **Conectar**.
2. Pulse **Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router**, después **Televisor y consola** y **Consola o televisor con ajustes de proxy**.
3. Pulse **Mostrar dirección y puerto**. En esa página aparecen **Dirección** y **Puerto** (normalmente el puerto es `8888`, `8080` o `3128`). Si usa una red Wi-Fi pública sin contraseña, la aplicación se lo pregunta primero porque otras personas comparten esa red.
4. En la consola o el televisor, abra los ajustes de red, elija su red doméstica, active el servidor proxy e introduzca esa dirección y ese puerto. Deje vacíos el usuario y la contraseña.
5. Inicie la comprobación de internet en la consola. Puede fallar la primera vez. El ordenador le preguntará si el dispositivo es suyo: pulse **Sí, permitir**.
6. Vuelva a iniciar la comprobación en la consola.

El ordenador muestra **Funciona a través de este ordenador.** junto al dispositivo. Pueden usarlo hasta 8 dispositivos a la vez, y el acceso sigue guardado tras reiniciar si se conectan a la misma red doméstica. Pulse **Quitar** junto a un dispositivo o **Desactivar para todos** para detenerlo. Los dispositivos solo acceden a internet, nunca al propio ordenador ni al resto de su red doméstica.

La tienda, los vídeos y las descargas pasan por el ordenador. La mayoría de los juegos en línea pasan por fuera del proxy; para ellos necesita un router. Cuando apague el ordenador, desactive también el proxy en la consola o se quedará sin internet.

## Desde un teléfono Android

En un Android TV, Google TV o decodificador, instale Workbench VPN directamente en el televisor. Para una PlayStation, Switch, otro televisor con un menú de proxy o una tableta conectada a la misma red Wi-Fi o a la zona Wi-Fi del teléfono, el teléfono puede compartir su VPN:

1. Conecte Workbench VPN en el teléfono a través de un servidor. No se puede compartir en modo de conexión directa.
2. Abra **Más → Compartir la VPN** y pulse **Compartir**. En esa página aparecen **Dirección** y **Puerto** (normalmente el puerto es `8899`).
3. En el televisor, la consola o la tableta, abra los ajustes de red, conéctese a la misma red Wi-Fi o zona Wi-Fi, elija un proxy manual e introduzca esa dirección y ese puerto. Deje vacíos el usuario y la contraseña.
4. Cuando el dispositivo se conecte, el teléfono le preguntará si es suyo. Pulse **Sí, permitir**. El dispositivo aparecerá en **Dispositivos permitidos** y solo tendrá permiso durante esta sesión.

La tienda, los vídeos y las descargas pasan por el teléfono (solo TCP). Los juegos en línea y las aplicaciones que ignoran el proxy del dispositivo lo evitan. La conexión compartida se detiene automáticamente si se pierde la VPN o el Wi-Fi; puede pulsar **Desconectar** junto a cualquier dispositivo permitido o **Dejar de compartir** cuando quiera. Después, desactive el proxy en el televisor o la consola para que vuelva a tener internet.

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

- **Xbox (Series X|S, One):** no tiene ajustes de proxy. Use una zona Wi-Fi móvil de Windows con **Todo el ordenador**, un cable Ethernet con la conexión compartida a internet de Windows o un router. Consulte [Xbox](xbox.es.md).
- **Apple TV (tvOS):** los modelos de consumo no tienen un menú de proxy manual en los ajustes de Wi-Fi (solo perfiles de configuración mediante MDM). Use un router con su propio servidor, duplique toda la pantalla desde un ordenador o teléfono conectado a la VPN mediante AirPlay, o use un cable HDMI.
- **Samsung (Tizen) y LG (webOS):** los modelos de consumo normalmente no tienen un menú de proxy (solo IP y DNS). Conecte un ordenador con un cable HDMI y duplique toda la pantalla.
- El botón para enviar un vídeo o usar AirPlay dentro del reproductor no sirve: el televisor carga el vídeo por su cuenta y evita la VPN. Duplique toda la pantalla (algunos servicios de pago prohíben duplicarla).

## Para usuarios con experiencia: un router

El router necesita [un servidor propio](i-have-a-key.es.md). Los servidores gratuitos se interrumpen a menudo y, cuando eso pasa, toda la casa se quedaría sin internet. En **Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router → Router**, la aplicación crea un archivo para routers con WireGuard u OpenClash y explica qué hacer con él.

## Si no funciona

- **El teléfono o el ordenador no pregunta nada.** La consola debe estar en la misma red doméstica. Una red de invitados mantiene los dispositivos separados. Si el cortafuegos del ordenador pregunta por conexiones entrantes, permítalas.
- **Funcionó, pero dejó de hacerlo.** Es posible que el router haya asignado otra dirección al ordenador o al teléfono, o que se haya detenido la conexión compartida del teléfono. La página muestra la dirección actual: vuelva a introducirla en la consola.
- **No hay internet después de detenerlo.** Desactive el proxy en los ajustes de red de la consola o el televisor.

¿Algo no funciona? Pregúntele a una IA o [escriba al proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
