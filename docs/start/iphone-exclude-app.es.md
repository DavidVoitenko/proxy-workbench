---
layout: guide
lang: es
title: "Desactivar la VPN para una aplicación en iPhone"
description: "Por qué iOS no suele dejar excluir una aplicación de la VPN y qué soluciones prácticas existen en un iPhone."
entrance: open
order: 14.4
---

# Desactivar la VPN para una aplicación en iPhone

[English](iphone-exclude-app.md)

iOS no suele dejar que una aplicación de VPN normal excluya otra aplicación por su nombre. Apple limita las reglas de VPN por aplicación a dispositivos gestionados por una organización con MDM ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). Por eso ni [Hiddify](https://apps.apple.com/app/id6596777532) ni [Karing](https://apps.apple.com/app/id6472431552) tienen una lista de exclusiones de aplicaciones como Android.

## Qué usar en su lugar

### 1. Regla por nombre de sitio (dominio)

Si un servicio rechaza la VPN, añada su dominio (por ejemplo, el dominio de su banco) a las reglas directas de [Karing](https://apps.apple.com/app/id6472431552) o [Streisand](https://apps.apple.com/app/id6450534064). Las peticiones a ese dominio irán directamente y el resto del tráfico seguirá por la VPN.

### 2. Desactivar la VPN mientras esa aplicación está abierta

Con la app **Atajos** de Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) y **Karing**, cree dos automatizaciones:

1. **Automatización → + → App**: elija la aplicación, marque **Se abre**, elija **Ejecutar inmediatamente** y añada la acción de **Karing** para desactivar la VPN.
2. Cree una segunda automatización con **Se cierra** que vuelva a activar **Karing**.

Vea los pasos completos en [Iniciar la VPN automáticamente en iPhone](iphone-auto-vpn.es.md). Tenga en cuenta que, mientras esa aplicación esté abierta, todo el tráfico del iPhone va directamente sin VPN.

### 3. Reglas regionales dentro de la aplicación

Elija su país actual al configurar: **Región** (Region) en [Hiddify](https://apps.apple.com/app/id6596777532) o **País o Región** (Country Or Region) en [Karing](https://apps.apple.com/app/id6472431552). Así muchos sitios locales irán directamente sin crear su propia lista.

### 4. A través de un ordenador en casa

Cuando su iPhone se conecta mediante Proxy Workbench con **Sin aplicaciones, por esta Wi-Fi** ([guía](phone-iphone.es.md#2-sin-aplicaciones-con-esta-red-wi-fi)), abra **Todas las opciones y ajustes → Elija qué sitios pasan por la conexión → Todos excepto** en el ordenador, añada los dominios y pulse **Guardar**.

En Android y ordenadores de escritorio, excluir una sola aplicación por su nombre sí funciona directamente ([Una aplicación a través de la VPN](one-program.es.md)).

## Tenga en cuenta

Cualquier sitio o aplicación que vaya directamente ve su dirección IP real, y su proveedor de internet ve que los abre. Para el banco, contraseñas y pagos, ir directamente suele ser más seguro que usar servidores gratuitos de desconocidos.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
