---
layout: guide
lang: es
title: "VPN en un teléfono o tableta Huawei"
description: "Compruebe si su dispositivo Huawei usa EMUI/HarmonyOS 2 a 4 o HarmonyOS NEXT (5+) para instalar Workbench VPN o usar un proxy."
entrance: open
order: 2.3
---

# VPN en un teléfono o tableta Huawei

[English](huawei.md)

Quiere usar Workbench VPN en un dispositivo Huawei y no está claro si el archivo `.apk` se instalará o si necesita un proxy desde un ordenador.

## Comprobar la compatibilidad con Android

Revise Ajustes → Acerca del teléfono (consulte [soporte de Huawei](https://consumer.huawei.com/en/support/) y [Huawei Developers](https://developer.huawei.com/consumer/en/)):

| Versión del sistema | ¿Puede ejecutar Workbench VPN? | Qué hacer |
| --- | --- | --- |
| EMUI 8 a 14 | Si el dispositivo admite Android 8 o posterior | Instale Workbench VPN directamente abajo |
| HarmonyOS 2 a 4 con soporte de aplicaciones Android | Si el dispositivo admite Android 8 o posterior | Instale Workbench VPN directamente abajo |
| EMUI 5 o anterior (Android 7 o anterior) | No | Use un proxy Wi-Fi desde un [ordenador](tv-console-router.es.md#old-phone) u [otro teléfono](share-from-phone.es.md) |
| HarmonyOS NEXT / HarmonyOS 5+ | No | No ejecuta archivos Android `.apk`; use un proxy desde un [ordenador](tv-console-router.es.md), [otro teléfono](share-from-phone.es.md) o un [router](home-router.es.md) |

## Instalar en EMUI 8+ o HarmonyOS 2 a 4 (Android)

1. Abra la [página de descarga](https://proxyworkbench.com/download.es.html#android) y descargue el archivo `.apk` `ARM64`.
2. Abra Ajustes → Seguridad (o Seguridad y privacidad) → Más ajustes → Instalar aplicaciones de fuentes externas y active el permiso para su navegador.
3. Abra el `.apk` descargado. Si HarmonyOS App Guard avisa de que la aplicación no es de AppGallery, continúe solo si la descargó de nuestra página oficial y verificó el SHA-256.
4. Abra Workbench VPN, pulse **Empezar**, luego **Conectar** y acepte la solicitud de VPN.
5. Desactive el permiso de fuentes externas del paso 2. Si quiere, abra Ajustes → Batería → Inicio de aplicaciones, busque Workbench VPN, desactive Gestionar automáticamente y mantenga activo Ejecutar en segundo plano para que el teléfono no cierre la VPN.

Los servidores gratuitos pertenecen a desconocidos que pueden ver qué sitios visita. Evite la banca y las contraseñas en ellos ([¿Es seguro?](is-it-safe.es.md)).

## Si no ha funcionado

- El archivo no se abre o dice que no es compatible. Su dispositivo puede usar HarmonyOS NEXT (5+) o EMUI 5 o anterior. Use un proxy Wi-Fi desde un [ordenador](tv-console-router.es.md) o [teléfono Android](share-from-phone.es.md), o un [router con su propio servidor](home-router.es.md).
- El sistema avisa de malware o virus. Deténgase de inmediato y no se salte el aviso; verifique el SHA-256 del archivo en la página de descarga.
- La VPN se desconecta al apagar la pantalla. Revise el ajuste Inicio de aplicaciones en Batería (paso 5).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
