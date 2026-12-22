---
layout: guide
lang: es
title: "Abra sitios bloqueados en un teléfono Android"
description: "Instale una aplicación y pulse un botón. No necesita ordenador ni cuenta."
entrance: open
order: 2
---

# Abra sitios bloqueados en un teléfono Android

[English](phone-android.md)

El teléfono tiene su propia aplicación gratuita, Workbench VPN. No necesita ordenador ni cuenta. Está pensada para teléfonos con Android 10 o posterior.

> **La aplicación es nueva.** Nadie la ha probado en un teléfono real, así que puede que no funcione en el suyo. Puede borrarla cuando quiera.

**El botón que necesita: Conectar**

## Qué hacer

1. En el teléfono, abra la [página de descarga](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y pulse el archivo de Android, cuyo nombre termina en `.apk`. Descárguelo solo desde ahí, nunca desde un chat.
2. Abra el archivo descargado. Android le preguntará si permite que el navegador instale aplicaciones. Permítalo y pulse **Instalar**.
3. Abra **Workbench VPN** y pulse **Empezar** y después **Conectar**.
4. La aplicación le preguntará si quiere usar servidores gratuitos. Pulse **Entendido, conectar** o **Sin servidores de otros**.
5. Android le avisará de que la aplicación puede supervisar su tráfico. Lo indica con todas las VPN. Acepte.
6. Cuando aparezca **Conectado**, abra el sitio que antes no se abría.
7. Quite el permiso del paso 2: en los ajustes del teléfono, busque «aplicaciones desconocidas», elija su navegador y desactive el permiso.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN en un teléfono: conectado, país y velocidad" width="260">

**Tenga en cuenta.** Los servidores gratuitos pertenecen a desconocidos, y sus dueños pueden ver qué sitios abre. Puede usarlos para visitar sitios y ver vídeos; es mejor no usarlos para contraseñas ni para el banco. Cuando la aplicación usa una opción sin servidor, su proveedor de internet sigue viendo qué sitios visita.

## Qué más puede hacer la aplicación

- **Elegir otro país.** Pulse **Países** abajo y elija uno. Al principio está seleccionado **El más rápido**.
- **Dejar el banco fuera.** Pulse **Más** y después **Aplicaciones que usan la VPN**; desactive el banco en la lista.
- **Su propio proxy.** Pulse **Más** y después **Mi propio proxy**. Pegue la línea del vendedor y pulse **Compruebe y conecte**. [Más información](own-proxy.es.md)
- **Activar la conexión automática.** Pulse **Más** y después **Activar automáticamente**. La página muestra dos pasos en los ajustes de Android.
- **Compartir la aplicación con alguien cercano.** Pulse **Más** y después **Compartir la aplicación**. El otro teléfono necesita internet para usar el código. Sin internet, use **Compartir por Wi-Fi** o **Enviar como archivo**.

## Si no ha funcionado

- **El teléfono avisa sobre el archivo.** «Desarrollador desconocido» es normal en una aplicación que no viene de la tienda. Si el teléfono indica que hay un virus o que la aplicación es peligrosa, deténgase y no desactive la protección.
- **El archivo no se instala.** En los ajustes, abra **Información del teléfono** y compruebe que tiene Android 10 o posterior.
- **«Aún no se pudo conectar».** Pulse **Volver a intentarlo**. Si aparece el botón **Elegir otra red**, pruebe esa opción.
- **Un sitio no se abre.** Pulse **Más**, luego **Ayuda** y **¿No se abre un sitio?**. Escriba su dirección.
- **Hay otra VPN activada.** Android solo permite una. Desactive la otra.
- **Solo se abren algunos sitios, como los bancos.** Lea [Solo se abren los sitios permitidos](allowed-sites-only.es.md).
- **La aplicación se comporta de forma extraña.** [Cuéntenoslo](it-does-not-work.es.md#pida-ayuda). Así podremos mejorarla para los demás.

## Para usuarios con experiencia

- **Su propio servidor.** El campo de **Más → Mi propio proxy** también admite enlaces, por ejemplo `vless://…`. [Su propio servidor](i-have-a-key.es.md)
- **Sus servidores del ordenador.** En el ordenador, pulse **Conectar un teléfono**, elija **Android** y enfoque el código con la cámara: así se instala la aplicación. Pulse **La aplicación está instalada**. Escanee el siguiente código, el de sus servidores, desde la propia aplicación: **Más → Mi propio proxy → Escanear un código QR**.
