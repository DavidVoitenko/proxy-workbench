---
layout: guide
lang: es
title: "VPN gratis para Smart TV y TV Box"
description: "Instale Workbench VPN directamente en Android TV, Google TV y Fire TV (Fire OS 7+), o vea opciones claras para Samsung, LG y Apple TV."
entrance: open
order: 65
---

# VPN gratis para Smart TV y TV Box

[English](free-vpn-tv.md)

En Android TV, Google TV (Android 8+) y Fire TV (Fire OS 7+), puede instalar **Workbench VPN** directamente en el televisor de forma gratuita y sin cuenta. En Samsung (Tizen), LG (webOS), Apple TV (tvOS) y Roku nuestra aplicación no se puede instalar, así que use duplicación de pantalla por HDMI, un router u otra opción de las de abajo.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.es.html">Descargar Proxy Workbench</a></p>

## Cómo instalar en Android TV, Google TV o Fire TV

1. Compruebe qué sistema lleva su televisor en **Ajustes → Información** ([guía de marcas](tv-brands.es.md)). Necesita Android 8 o superior, o Fire OS 7 o superior ([guía de Fire TV](fire-tv.es.md)).
2. Pase el APK (`android-arm64.apk`, o `android-armv7.apk` si lo rechaza) al televisor mediante un navegador de TV o Downloader desde la [página de descarga](https://proxyworkbench.com/download.es.html), una memoria USB o **Compartir por Wi-Fi** desde un teléfono Android ([detalles](android-tv.es.md)).
3. Active las opciones para desarrolladores (pulse OK 7 veces en Compilación o nombre del dispositivo) y permita instalar aplicaciones desconocidas para su navegador, Downloader o gestor de archivos.
4. Instale y abra **Workbench VPN**. El botón **Conectar** ya aparece seleccionado: pulse **OK**, elija **Entendido, conectar** o **Sin servidores de otras personas** y confirme el aviso de VPN de Android.
5. Desactive después el permiso de aplicaciones desconocidas. Use **Más → Activar automáticamente** si quiere que la VPN esté siempre activa tras reiniciar.

Los servidores gratuitos los gestionan desconocidos y pueden cortarse durante un vídeo: no inicie sesión en cuentas importantes a través de ellos ([¿Es seguro?](is-it-safe.es.md)). Para ver vídeo a diario con estabilidad, [su propio servidor](own-server.es.md) funciona mejor.

## ¿Puedo instalar la aplicación en Samsung, LG o Apple TV?

No. Los modelos domésticos de Samsung (Tizen), LG (webOS), Apple TV (tvOS), Roku, VIDAA y Titan OS no pueden ejecutar archivos APK de Android. Use un cable HDMI o duplicación de toda la pantalla desde un ordenador, un router con [su propio servidor](tv-console-router.es.md), la [pasarela doméstica](home-gateway.es.md) en Linux o una VPN gratuita de App Store en tvOS 17+ ([Samsung y LG](tv-samsung-lg.es.md), [Apple TV](apple-tv.es.md)).

## ¿Qué archivo APK sirve para mi TV Box?

Pruebe primero `android-arm64.apk`. Si el televisor o el TV Box lo rechaza por incompatible, instale `android-armv7.apk` desde la misma [página de descarga](https://proxyworkbench.com/download.es.html#android).

## ¿Enviar vídeo desde el reproductor del teléfono usa la VPN del teléfono?

Normalmente no. El botón de enviar o AirPlay dentro de un reproductor indica al televisor que cargue el vídeo directamente, saltándose la VPN del teléfono. Duplique toda la pantalla o conecte un ordenador por HDMI (algunos servicios de pago bloquean la duplicación).

## Si no ha funcionado

- **El APK no se instala.** Verifique que sea Android 8 o superior y pruebe `android-armv7.apk`.
- **No aparece el aviso de VPN de Android.** Algunos TV Box eliminan el diálogo de VPN del sistema. Use en su lugar un cable HDMI o un router.
- **El televisor perdió internet tras detener el proxy manual compartido.** Desactive el proxy manual en los ajustes de red del televisor.
- **El vídeo se corta o se detiene en servidores gratuitos.** Cambie a otro país o use [su propio servidor](own-server.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
