---
layout: guide
lang: es
title: "Android TV, Google TV, TV boxes, Samsung y LG"
description: "Cómo instalar la aplicación en Android TV, Google TV y Fire TV, y qué hacer con televisores sin Android."
entrance: open
order: 18.4
---

# Android TV, Google TV, TV boxes, Samsung y LG

[English](android-tv.md)

En Android TV, Google TV, TV boxes y Fire TV, si permiten instalar archivos APK, la aplicación se instala directamente en el televisor. Para televisores sin Android, use los ajustes de proxy si están disponibles, un cable HDMI o un router.

**El botón que necesita: Conectar**

## En Android TV, Google TV, un TV box o Fire TV

Necesita Android 10 o posterior. Descargue `android-arm64.apk`. Si el televisor no lo acepta, pruebe `android-armv7.apk`. Consulte [qué archivo elegir](../phone/personal-vpn-android.md#which-file-to-take).

### Cómo pasar el APK al televisor

- **Con un navegador o Downloader en el televisor.** Abra un navegador o la aplicación Downloader, visite la [página de descargas](https://davidvoitenko.github.io/proxy-workbench/download.html) y descargue el APK de Android.
- **Con una memoria USB.** Descargue el APK en un ordenador, cópielo en una memoria USB, conéctela al televisor y abra el archivo con un gestor de archivos.
- **Desde un teléfono Android con Compartir por Wi-Fi.** En el teléfono, abra **Workbench VPN**, pulse **Más → Compartir la aplicación → Compartir por Wi-Fi**. En el navegador o Downloader del televisor, conectado a la misma red Wi-Fi, abra la dirección que aparece en el teléfono, escriba el código y descargue el APK, incluso sin internet.

### Permita la instalación y use el mando

Los nombres de los menús pueden variar un poco según la versión del sistema.

- En Android TV y Google TV, abra Ajustes → Aplicaciones → Seguridad y restricciones (o Acceso especial a aplicaciones → Instalar aplicaciones desconocidas) y permita la instalación desde el navegador, Downloader o el gestor de archivos. Si no aparece esa opción, abra Ajustes → Sistema → Información, pulse OK siete veces en Compilación del SO Android TV y vuelva a comprobarlo.
- En Fire TV, abra Ajustes → Mi Fire TV (o Dispositivo y software) → Acerca de. Pulse Seleccionar siete veces sobre el nombre del dispositivo para activar Opciones para desarrolladores. Después, permita Instalar aplicaciones desconocidas (o Aplicaciones de fuentes desconocidas) para Downloader o el navegador.

1. Instale el APK y abra **Workbench VPN** desde la lista de aplicaciones del televisor.
2. Un borde brillante indica el elemento seleccionado. Al principio está seleccionado el botón grande **Conectar**: pulse **OK**.
3. Use las flechas para elegir **Entendido, conectar** o **Solo sin servidores ajenos** y confirme el permiso de VPN de Android. Atrás vuelve a la pantalla anterior. Si pulsa abajo después de la última fila, llegará a las pestañas inferiores.
4. Después de instalarla, desactive el permiso para instalar aplicaciones desconocidas del navegador o Downloader.
5. Para que la VPN se inicie con el televisor, abra **Más → Activar automáticamente** y active **VPN siempre activada** en los ajustes de Android.

Si la aplicación funciona directamente en el televisor, la tienda, los vídeos, las descargas y las aplicaciones pasan por la VPN. Las aplicaciones desactivadas en **Más → Aplicaciones que usan la VPN** se conectan directamente. Los juegos en línea por UDP funcionan si el servidor elegido admite UDP.

## Televisores sin Android: Samsung, LG y otros

La mayoría de los televisores domésticos Samsung (Tizen) y LG (webOS) no tienen ajustes de proxy en el menú de red: solo permiten configurar IP y DNS. El proxy manual solo está disponible en algunos modelos antiguos o comerciales.

- **Si el televisor tiene ajustes de proxy.** Comparta la VPN desde un teléfono Android (**Más → Compartir la VPN con un televisor**) o desde un ordenador (**Teléfono y otros dispositivos → Televisor y consola**). Escriba la dirección y el puerto en el menú de proxy del televisor, deje vacíos el usuario y la contraseña y pulse **Sí, permitir**. Con el proxy, la tienda, los vídeos y las descargas pasan por la VPN. Los juegos en línea por UDP y las aplicaciones que ignoran el proxy del televisor no pasan por ella. Cuando deje de compartir la VPN, desactive el proxy en el televisor para recuperar internet.
- **Cable HDMI.** Conecte a la tele un ordenador con Proxy Workbench y reproduzca el vídeo en el ordenador. El botón para enviar el vídeo desde el reproductor no sirve, porque el televisor carga el vídeo por su cuenta y no pasa por la VPN. Duplique toda la pantalla. Algunos servicios de pago no permiten duplicarla.
- **Router.** Un router con WireGuard u OpenClash y [su propio servidor](i-have-a-key.es.md) funciona aunque el ordenador esté apagado. Consulte [un televisor, una consola o un router](tv-console-router.es.md).

## Si no funciona

- **El APK no se instala.** Pruebe `android-armv7.apk` y compruebe que el dispositivo tenga Android 10 o posterior.
- **El TV box no muestra el permiso de VPN de Android.** Algunos TV box eliminan ese diálogo y la aplicación lo indica. Use un cable HDMI o un router.
- **El Samsung o LG no tiene menú de proxy.** Es normal en los modelos domésticos con Tizen y webOS. Use un cable HDMI o un router.
- **El televisor se quedó sin internet al dejar de compartir la VPN.** Desactive el proxy manual en los ajustes de red del televisor.

¿Algo no funciona? Pregunte a una IA o [escriba al proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
