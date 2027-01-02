---
layout: guide
lang: es
title: "La VPN dejó de funcionar tras actualizar el iPhone: revise paso a paso"
description: "Seis comprobaciones de lo simple a lo avanzado cuando una VPN deja de conectar o cargar sitios tras actualizar iOS."
entrance: open
order: 14.3
---

# La VPN dejó de funcionar tras actualizar el iPhone: revise paso a paso

[English](iphone-after-update.md)

Tras actualizar iOS, la VPN suele fallar porque la lista de servidores gratuitos caducó, la aplicación necesita actualizarse en el App Store o hay que volver a crear la configuración de VPN. Siga los pasos de abajo de lo simple a lo avanzado y deténgase en cuanto los sitios se abran.

## 1. Pruebe internet normal y reinicie el iPhone

Desactive la VPN en la aplicación y abra cualquier sitio normal. Si no carga nada, revise primero su Wi-Fi o datos móviles y después reinicie el iPhone.

## 2. Actualice la lista de servidores

Los servidores gratuitos duran poco.

- En [Hiddify](https://apps.apple.com/app/id6596777532), pulse el botón con dos flechas en la tarjeta del perfil.
- En [Karing](https://apps.apple.com/app/id6472431552), abra **Mis perfiles** y pulse la nube con una flecha.
- Si no funciona, elija otro país (menos el suyo) en la [página de servidores](https://proxyworkbench.com/servers.es.html).

## 3. Actualice la aplicación en el App Store

Abra el App Store e instale cualquier actualización de [Hiddify](https://apps.apple.com/app/id6596777532), [Karing](https://apps.apple.com/app/id6472431552), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215), [Streisand](https://apps.apple.com/app/id6450534064) o [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690). Tras una actualización importante de iOS, los desarrolladores suelen publicar correcciones para el túnel.

## 4. Revise una segunda VPN, el proxy Wi-Fi, el DNS y la fecha

- Abra **Ajustes → General → VPN y gestión de dispositivos** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)). Desactive cualquier otra VPN y revise **DNS**: un perfil DNS antiguo puede entrar en conflicto.
- Abra **Ajustes → Wi-Fi**, pulse la «i» junto a su red y revise **Configurar proxy**. Salvo que esté compartiendo desde su ordenador, déjelo en **No**.
- Asegúrese de que la fecha y la hora estén en automático: un reloj mal ajustado impide las conexiones cifradas.

## 5. Borre y vuelva a crear la configuración VPN

1. Abra **Ajustes → General → VPN y gestión de dispositivos → VPN** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).
2. Pulse la «i» junto a la aplicación, pulse **Eliminar VPN** y confirme.
3. Abra la aplicación de nuevo, pulse conectar, elija **Permitir** e introduzca el código del iPhone.

Si usa un perfil IKEv2, tenga en cuenta que desde iOS 26 Apple quitó cifrados antiguos (DES, 3DES, SHA-1 y grupos de claves débiles). Necesita un perfil moderno con AES-256-GCM y SHA2-256.

## 6. Pruebe una segunda aplicación o restablezca los ajustes de red

Si una aplicación sigue fallando, añada la misma lista a una segunda aplicación de la [tabla de cinco aplicaciones](iphone-apps.es.md). Como último recurso, abra **Ajustes → General → Transferir o restablecer el iPhone → Restablecer → Restablecer ajustes de red** ([Apple](https://support.apple.com/guide/iphone/iphea1c2fe48/ios)). Esto borra las contraseñas de Wi-Fi guardadas y las VPN manuales, pero conserva sus fotos, aplicaciones y archivos.

Guías relacionadas: [Cómo desactivar o eliminar cualquier VPN](turn-off-vpn.es.md) · [Conectado, pero no se abre nada](connected-but-nothing-opens.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
