---
layout: guide
lang: es
title: "VPN en un Chromebook: proxy o aplicación de Android"
description: "Conecte un Chromebook mediante un proxy de teléfono u ordenador, o instale Workbench VPN con Linux y ADB en un dispositivo no administrado."
entrance: open
order: 3.6
---

# VPN en un Chromebook: proxy o aplicación de Android

[English](chromebook.md)

Quiere una VPN en un Chromebook, pero ChromeOS no instala archivos `.apk` con solo pulsarlos como en un teléfono Android.

## La forma más sencilla: proxy desde un teléfono u ordenador

No hace falta Linux ni activar opciones de desarrollador ([ajustes de Wi-Fi de ChromeOS](https://support.google.com/chromebook/answer/1047420)):

1. Empiece a compartir desde un [teléfono Android](share-from-phone.es.md) o un [ordenador](tv-console-router.es.md) en la misma red Wi-Fi (no una red de invitados).
2. En el Chromebook, haga clic en la hora abajo a la derecha → Configuración → Red → Wi-Fi → el nombre de su red.
3. Despliegue Proxy. Para la configuración automática, pegue el enlace completo `/proxy.pac` si la pantalla de uso compartido muestra uno, y pase al paso 5.
4. Para la configuración manual, seleccione Usar el mismo proxy para todos los protocolos. Escriba la **Dirección** y el **Puerto** que aparecen en el teléfono Android o el ordenador, y deje vacíos el usuario y la contraseña.
5. Abra un sitio y pulse **Sí, permitir** en el teléfono Android o el ordenador.

Las aplicaciones que ignoran el proxy pueden mostrar su dirección real. Cuando termine, restablezca los ajustes anteriores del proxy.

## Instale la aplicación de Android mediante Linux y ADB

En un Chromebook personal (no administrado) compatible con [aplicaciones de Android](https://support.google.com/chromebook/answer/7021273) y [Linux](https://support.google.com/chromebook/answer/9145439), puede instalar Workbench VPN mediante [depuración ADB](https://chromeos.dev/en/android-environment/deploying-apps):

Antes de activar ADB, haga una copia de seguridad de los archivos locales. Desactivarlo después puede exigir un restablecimiento de fábrica (Powerwash).

1. Abra Configuración → Desarrolladores → Entorno de desarrollo Linux y seleccione Activar.
2. Dentro de Entorno de desarrollo Linux, abra Desarrollar aplicaciones de Android y active Depuración ADB. El Chromebook se reiniciará.
3. Descargue el archivo `.apk` desde la [página de descarga](https://proxyworkbench.com/download.es.html#android): elija `x86-64` para Chromebooks Intel/AMD o `ARM64` para Chromebooks ARM. Guárdelo en Archivos de Linux.
4. En la terminal de Linux, instale el paquete `adb` si hace falta. Ejecute `adb connect arc`, confirme el aviso y ejecute `adb install filename.apk`.
5. Abra Workbench VPN desde el menú de aplicaciones, pulse **Empezar** y **Conectar**.

Los Chromebooks del colegio o del trabajo suelen bloquear tanto los cambios de proxy como ADB.

## Si no ha funcionado

- La opción de ADB no aparece o está desactivada. Los Chromebooks administrados de colegios o empresas desactivan ADB local; use el método del proxy si está permitido o un [router con su propio servidor](home-router.es.md).
- La aplicación no se instala. Asegúrese de que el archivo coincide con el procesador (`x86-64` o `ARM64`).
- Nota de privacidad. No introduzca contraseñas ni abra su banco a través de servidores gratuitos de desconocidos ([¿Es seguro?](is-it-safe.es.md)).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
