---
layout: guide
lang: es
title: "VPN gratis para Android sin registro"
description: "Instale Workbench VPN en Android 8 o superior sin cuenta, sin anuncios y con permisos mínimos, directamente desde el APK."
entrance: open
order: 63
---

# VPN gratis para Android sin registro

[English](free-vpn-android.md)

**Workbench VPN** es una aplicación gratuita y de código abierto (GPL-3.0) para teléfonos y tabletas con Android 8 o superior. No pide cuenta, no muestra anuncios, no necesita ordenador y le permite conectarse con un toque.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.es.html">Descargar Proxy Workbench</a></p>

## Cómo instalar y conectarse en Android

1. En su teléfono, abra la [página de descarga](https://proxyworkbench.com/download.es.html#android) y descargue el archivo `.apk`. `ARM64` sirve para casi todos los teléfonos modernos; los dispositivos más antiguos y algunos TV Box necesitan `ARMv7`.
2. Abra el archivo. Permita que su navegador instale aplicaciones cuando Android lo pida y luego pulse **Instalar**.
3. Abra **Workbench VPN**, pulse **Empezar** y luego **Conectar**. Lea la nota sobre los servidores gratuitos y elija **Entendido, conectar** o **Sin servidores de otras personas**.
4. Confirme el aviso de VPN de Android. Cuando vea **Conectado**, abra el sitio o la aplicación que necesite.
5. Después, abra los ajustes de Android, busque «aplicaciones desconocidas» y desactive el permiso de instalación para su navegador.

Guía completa con **Países**, **Para qué** (Vídeo, Llamadas, Juegos, IA), protección **Sellada** y **Doble**, y **Compartir la VPN**: [guía para teléfono Android](phone-android.es.md). Los servidores gratuitos pertenecen a desconocidos: evite usar la banca o introducir contraseñas a través de ellos ([¿Es seguro?](is-it-safe.es.md)).

## ¿Por qué la aplicación es un APK y no está en Google Play?

La aplicación se publica en GitHub Releases como un APK firmado con sumas de comprobación SHA-256, sin cuenta de tienda ni anuncios. Descárguela únicamente desde la página de descarga del proyecto, nunca desde chats. Si Android exige verificación del desarrollador para aplicaciones no verificadas, también puede [instalarla por cable USB](phone-android.es.md#by-cable).

## ¿Qué versión de Android y qué permisos necesita?

Necesita Android 8 o superior. Solo pide permiso de VPN, permiso de cámara únicamente al escanear un código QR y permiso para instalar sus propias actualizaciones. Nunca pide contactos, ubicación, archivos ni mensajes ([permisos explicados](android-permissions.es.md)).

## ¿Cómo dejo mi aplicación bancaria fuera de la VPN?

Abra **Más → Aplicaciones que usan la VPN** y desactive su aplicación bancaria en la lista. También puede buscar aplicaciones por nombre y dejar Android Auto, SMS/RCS o las llamadas por Wi-Fi fuera de la VPN.

## Si no ha funcionado

- **Samsung bloquea la instalación.** Desactive **Auto Blocker** en **Ajustes → Seguridad y privacidad** durante la instalación y vuelva a activarlo después.
- **«No se ha podido analizar el paquete».** Compruebe **Ajustes → Información del teléfono**: se requiere Android 8 o superior. Los teléfonos más antiguos pueden usar una VPN compartida desde un ordenador ([detalles](tv-console-router.es.md)).
- **«La aplicación no es compatible».** Pruebe el APK `ARMv7` de la página de descarga (o `x86-64` para un Chromebook o emulador).
- **Hay otra VPN activa.** Android solo permite una VPN a la vez. Desconecte primero la otra aplicación.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
