---
layout: guide
lang: es
title: "Android TV, Google TV, TV boxes, Apple TV, Samsung y LG"
description: "Instale la aplicación en Android TV, Google TV y Fire TV, y vea qué funciona en Apple TV, Samsung y LG."
entrance: open
order: 20
---

# Android TV, Google TV, TV boxes, Apple TV, Samsung y LG

[English](android-tv.md)

En Android TV, Google TV, TV boxes y Fire TV (donde se pueden instalar archivos APK), la aplicación se instala directamente en el televisor. Para televisores sin Android y para Apple TV, use un router, la duplicación de toda la pantalla, un cable HDMI o los ajustes de proxy cuando estén disponibles.

¿No sabe qué sistema tiene su televisor? [Qué opción sirve para mi televisor](tv-brands.es.md). Para un Fire TV Stick consulte [Fire TV](fire-tv.es.md) (necesita Fire OS 7 o posterior). Para Tizen y webOS consulte [Samsung y LG](tv-samsung-lg.es.md).

**El botón que necesita: Conectar**

## En Android TV, Google TV, un TV box o Fire TV

Necesita Android 8 o posterior ([qué cambia en Android 8 y 9](../phone/old-android.md)). Descargue `android-arm64.apk`. Si el televisor no lo acepta, pruebe `android-armv7.apk`. Consulte [qué archivo elegir](../phone/personal-vpn-android.md#which-file-to-take).

### Cómo pasar el APK al televisor

- **Desde un ordenador en su red doméstica.** Conecte ambos dispositivos a la misma red de confianza de casa. En las Opciones para desarrolladores del televisor, active la depuración por red (o la depuración inalámbrica en versiones recientes de Android TV y Google TV, o la Depuración ADB en Fire TV con Fire OS 7 o posterior). Abra Proxy Workbench en el ordenador y vaya a **Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router → Televisor y consola → Android TV, Google TV o Fire TV → Buscar un televisor**. La búsqueda y el envío van directamente a los dispositivos locales, fuera de la VPN. La depuración inalámbrica con código de emparejamiento usa Android Platform Tools (`adb`) instalado en el ordenador. Compruebe la dirección del televisor, pulse **Instalar en el televisor** y apruebe la depuración en el televisor (elija permitir una sola vez y deje desactivada la opción «Permitir siempre»). El ordenador comprueba el SHA-256 y la firma del APK antes de enviarlo. Tras la instalación, desactive la depuración y elimine este ordenador de los dispositivos emparejados en el televisor.
- **Con un navegador o Downloader en el televisor.** Abra un navegador o la aplicación Downloader en el televisor, vaya a la [página de descargas](https://proxyworkbench.com/download.es.html) y descargue el APK de Android.
- **Con una memoria USB.** Descargue el APK en un ordenador, cópielo en una memoria USB, conecte la memoria al televisor y abra el archivo con un gestor de archivos.
- **Desde un teléfono Android con Compartir por Wi-Fi.** En el teléfono, abra **Workbench VPN** y pulse **Más → Compartir la aplicación → ¿No puede abrir GitHub? → Compartir por Wi-Fi**. En el navegador o Downloader del televisor, conectado a la misma red Wi-Fi, abra la dirección que aparece en el teléfono, introduzca el código y descargue el APK incluso sin internet.

### Permita la instalación y conéctese con el mando

Los nombres de los menús pueden variar un poco según la versión del sistema.

- En Android TV y Google TV, abra Ajustes → Sistema → Información (en versiones anteriores de Android TV: Ajustes → Preferencias del dispositivo → Información), seleccione Compilación del SO de Android TV (o Compilación) y pulse OK 7 veces para activar las Opciones para desarrolladores. Después, abra Ajustes → Aplicaciones → Seguridad y restricciones (o Acceso especial a aplicaciones → Instalar aplicaciones desconocidas) y permita la instalación desde el navegador, Downloader o el gestor de archivos.
- En Fire TV, abra Configuración → Mi Fire TV (o Dispositivo y software) → Acerca de, pulse Seleccionar 7 veces sobre el nombre del dispositivo para activar las Opciones para desarrolladores, pulse Atrás, abra Opciones para desarrolladores y active Instalar aplicaciones desconocidas (o Aplicaciones de fuentes desconocidas) para Downloader o el navegador.

1. Instale el APK y abra **Workbench VPN** desde la lista de aplicaciones del televisor.
2. Un borde brillante indica el elemento seleccionado. Al principio está seleccionado el botón grande **Conectar**: pulse **OK**.
3. Use las flechas para elegir **Entendido, conectar** o **Sin servidores de otras personas** y confirme el permiso de VPN de Android. Atrás vuelve a la pantalla anterior. Si pulsa abajo después de la última fila, llegará a las pestañas inferiores.
4. Después de instalar la aplicación, desactive el permiso para instalar aplicaciones desconocidas del navegador o Downloader.
5. Para que la VPN se inicie con el televisor después de reiniciarlo, abra **Más → Activar automáticamente** y active «VPN siempre activada» en los ajustes de Android.

Con el mando a distancia:

- Botones pequeños dentro de una fila, como la estrella y los tres puntos de un servidor: pulse la flecha derecha en esa fila. La flecha izquierda vuelve atrás.
- Páginas largas, como **Países** y **Más**: la flecha izquierda lleva desde cualquier fila directamente a las pestañas de abajo.
- Los textos largos se desplazan con la flecha abajo, incluso donde no hay nada que pulsar.
- **Enlaces.** Si el televisor no tiene navegador, muestra la dirección y un código para el teléfono.
- **Su propio servidor sin escribir en el televisor.** Abra **Más → Mi servidor o proxy → Escribir en el teléfono**. Conecte el teléfono al mismo Wi-Fi, escanee el código, pegue el enlace o la línea y pulse **Enviar al televisor**. El televisor muestra lo que ha llegado y pregunta antes de guardar nada. El texto viaja por Wi-Fi sin cifrar, así que hágalo solo en su red de casa. La página del teléfono funciona mientras el código esté en pantalla, durante un máximo de 15 minutos.

Cuando la aplicación funciona directamente en el televisor, la tienda, los vídeos, las descargas y las aplicaciones pasan por la VPN. Las aplicaciones desactivadas en **Más → Aplicaciones que usan la VPN** se conectan directamente. Los juegos en línea por UDP funcionan si el servidor elegido admite UDP.

Si no quiere instalar la aplicación, Android TV y Google TV también permiten configurar un proxy manual en Ajustes → Red e Internet → su red Wi-Fi → Ajustes de proxy → Manual. Comparta la conexión desde un teléfono o un ordenador como se describe en [un televisor, una consola o un router](tv-console-router.es.md), aunque es mejor instalar la aplicación directamente.

## Televisores sin Android: Samsung, LG y otros

La mayoría de los televisores domésticos Samsung (Tizen) y LG (webOS) no tienen ajustes de proxy en el menú de red: solo permiten configurar IP y DNS. El proxy manual solo está disponible en algunos modelos antiguos o comerciales.

- **Apple TV (tvOS).** Los modelos de Apple TV de consumo no tienen un menú de proxy manual en los ajustes de Wi-Fi o Red. En tvOS, los proxies solo se configuran mediante MDM o perfiles de configuración de Apple Configurator. Use una aplicación VPN gratuita del App Store (tvOS 17 o posterior), la pasarela doméstica, un router, la duplicación de toda la pantalla mediante AirPlay o un cable HDMI. Consulte [Apple TV a través de una VPN](apple-tv.es.md).
- **Si el televisor tiene ajustes de proxy.** Comparta la VPN desde un teléfono Android (**Más → Compartir la VPN**) o desde un ordenador (**Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router → Televisor y consola**). Escriba la dirección y el puerto en el menú de proxy del televisor, deje vacíos el usuario y la contraseña y pulse **Sí, permitir**. Con el proxy, la tienda, los vídeos y las descargas pasan por la VPN (solo TCP); los juegos en línea por UDP y las aplicaciones que ignoran el proxy del televisor pasan por fuera de la VPN. Cuando deje de compartir la conexión, desactive el proxy en el televisor para que vuelva a tener internet.
- **Cable HDMI o duplicación de toda la pantalla.** Conecte al televisor un ordenador con Proxy Workbench mediante un cable HDMI y reproduzca el vídeo en el ordenador. El botón de transmitir o AirPlay dentro de un reproductor de vídeo no sirve porque el televisor carga el vídeo por su cuenta, fuera de la VPN. En su lugar, duplique toda la pantalla. Algunos servicios de pago no permiten duplicarla.
- **Pasarela doméstica en Linux.** Si tiene un ordenador Linux siempre encendido conectado al router con cable Ethernet y Docker, puede ejecutar [VPN para toda la casa](home-gateway.es.md) e introducir solo IP, Puerta de enlace y DNS en un televisor Samsung, LG o Apple TV sin tocar el router.
- **Un router.** Un router con WireGuard u OpenClash y [su propio servidor](i-have-a-key.es.md) funciona aunque el ordenador esté apagado. Consulte [un televisor, una consola o un router](tv-console-router.es.md).

## Si no funciona

- **El APK no se instala.** Pruebe `android-armv7.apk` y compruebe que el dispositivo tenga Android 8 o posterior.
- **El TV box no muestra el permiso de VPN de Android.** Algunos TV box eliminan ese diálogo y la aplicación lo indica. Use un cable HDMI o un router.
- **Samsung, LG o Apple TV no tiene menú de proxy.** Es normal en los modelos domésticos con Tizen, webOS y tvOS. Use un router, duplique toda la pantalla o conecte un cable HDMI.
- **El televisor se quedó sin internet al dejar de compartir la conexión.** Desactive el proxy manual en los ajustes de red del televisor.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
