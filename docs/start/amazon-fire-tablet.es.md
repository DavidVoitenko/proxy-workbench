---
layout: guide
lang: es
title: "VPN en una tableta Amazon Fire"
description: "Compruebe si su tableta Fire usa Fire OS 7 o una versión anterior e instale Workbench VPN o use un proxy Wi-Fi."
entrance: open
order: 3.7
---

# VPN en una tableta Amazon Fire

[English](amazon-fire-tablet.md)

Las tabletas Amazon Fire no incluyen Google Play y las versiones antiguas de Fire OS son demasiado antiguas para Workbench VPN (la aplicación de Android).

## Compruebe su versión de Fire OS

Abra **Settings → Device Options → System Updates** para ver su versión de Fire OS (consulte la [lista de modelos de tabletas de Amazon](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (basado en Android 11, API 30) cumple el requisito de versión de Android. Algunos ejemplos son Fire 7 (12.ª generación, 2022), Fire HD 8 (12.ª generación, 2022 y 2024), Fire HD 10 (13.ª generación, 2023) y Fire Max 11 (13.ª generación, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (basado en Android 9) también sirve.
- Fire OS 6 (basado en Android 7.1) o anterior: Workbench VPN requiere Android 8 o posterior y no se instalará. Use un proxy Wi-Fi desde un [teléfono](share-from-phone.es.md) o un [ordenador](tv-console-router.es.md), o un [router](home-router.es.md).

## Instale la aplicación de Android en Fire OS 7+

1. Abra Silk Browser en la tableta, vaya a la [página de descarga](https://proxyworkbench.com/download.es.html#android) y descargue el archivo `.apk` `ARM64`. Si no se instala, pruebe `ARMv7`.
2. Abra **Settings → Security & Privacy → Apps from Unknown Sources** (o Install unknown apps).
3. Permita que Silk Browser (o la aplicación Files con la que abrirá el `.apk`) instale aplicaciones.
4. Abra el archivo `.apk` descargado y pulse **Instalar**.
5. Vuelva al mismo ajuste del paso 2 y desactive el permiso otra vez.
6. Abra Workbench VPN, pulse **Empezar**, luego **Conectar**, y confirme la solicitud de VPN.

Los servidores gratuitos pertenecen a desconocidos, que pueden ver qué sitios visita. Evite la banca y las contraseñas en ellos ([¿Es seguro?](is-it-safe.es.md)).

## Si no ha funcionado

- **«There was a problem parsing the package».** Lo más habitual es que la tableta use Fire OS 6 o anterior (Android 7.1 o anterior), o que la descarga esté incompleta. Borre el archivo y compruebe primero su versión de Fire OS.
- Error de arquitectura incorrecta. Pruebe el archivo `.apk` `ARMv7` de la misma página de descarga.
- Aviso sobre un desarrollador desconocido. Es normal fuera de Amazon Appstore. Si el aviso habla de malware o virus, deténgase y no desactive las comprobaciones de seguridad.
- Necesita otra opción. Comparta la VPN mediante un proxy Wi-Fi desde un [ordenador](tv-console-router.es.md) o un [teléfono Android](share-from-phone.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
