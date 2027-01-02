---
layout: guide
lang: es
title: "VPN para tableta: Android e iPad"
description: "Instale Workbench VPN en una tableta Android (Android 8 o posterior) o use una app gratuita del App Store con nuestra lista abierta en iPad."
entrance: open
order: 3.5
---

# VPN para tableta: Android e iPad

[English](tablet.md)

Sí, funciona en tabletas. Una tableta Android (Android 8 o posterior) ejecuta nuestra aplicación gratuita **Workbench VPN** directamente. Un iPad (iPadOS 15 o posterior) se conecta con una aplicación gratuita del App Store y nuestra lista abierta de servidores, o a través de un ordenador o un teléfono Android.

**El botón que necesita: Conectar**

## En una tableta Android

Necesita Android 8 o posterior, sin cuenta.

1. En la tableta, abra la [página de descarga](https://proxyworkbench.com/download.es.html#android) y pulse el archivo de Android (`.apk`). Elija primero `ARM64`; si la tableta lo rechaza, use `ARMv7` (o `x86-64` en un Chromebook o emulador).
2. Abra el archivo descargado. Cuando se lo pida, permita al navegador instalar aplicaciones y pulse **Instalar**.
3. Abra **Workbench VPN**, pulse **Empezar** y luego **Conectar**.
4. Elija **Entendido, conectar** para incluir servidores gratuitos de desconocidos, o **Sin servidores de otras personas** para omitirlos.
5. Confirme la solicitud de permiso de VPN de Android ([Google](https://support.google.com/android/answer/9089766)).
6. Espere a que aparezca **Conectado** y luego desactive el permiso de instalar aplicaciones desconocidas para el navegador en los ajustes de Android.

Para errores de instalación en Android (incluido el **Bloqueador automático** de Samsung), instalación por USB y opciones extra, vea [Abra sitios bloqueados en un teléfono Android](phone-android.es.md#does-not-install).

## En un iPad

Nuestra propia aplicación no está en el App Store. En su lugar, instale una aplicación gratuita de terceros (ajena a este proyecto) y añada nuestra lista abierta de servidores, que se comprueba cada 3 horas:

1. Instale **Hiddify Proxy & VPN** desde el [App Store](https://apps.apple.com/app/id6596777532) (desarrollador Holistic Resilience, iPadOS 15.5 o posterior). Si no está disponible en su región, instale **Karing** desde el [App Store](https://apps.apple.com/app/id6472431552) (desarrollador Supernova Nebula LLC, iPadOS 15.0 o posterior).
2. Abra la [página de servidores](https://proxyworkbench.com/servers.es.html) en el iPad y baje hasta **Países**.
3. En Hiddify, pulse **Hiddify** en la fila de cualquier país menos el suyo, confirme **¿Añadir perfil?** → **Aceptar** y pulse **Toca para conectar**. En Karing, pulse **Copiar enlace** e impórtelo como se indica en [la guía de iPhone y iPad](iphone-without-computer.es.md#si-hiddify-no-está-en-su-app-store).
4. Permita la configuración VPN cuando iPadOS se lo pida ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) y espere a que aparezca **Conectado**.

También puede conectar un iPad [a través de un ordenador](phone-iphone.es.md) o [desde un teléfono Android](android-hotspot-vpn.es.md).

## Qué conviene saber

- Los servidores gratuitos pertenecen a desconocidos y sus dueños ven qué sitios abre. Sirven para páginas y vídeo, pero no para contraseñas, bancos ni documentos. Vea [¿Es seguro?](is-it-safe.es.md).
- Para pasar sus propios servidores entre dispositivos Android, use **Más → Pasar a otro teléfono** (también funciona en tabletas).
- Los servidores gratuitos aparecen y desaparecen. Para una conexión estable cada día, añada [su propio servidor](i-have-a-key.es.md) o [su propio proxy](own-proxy.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
