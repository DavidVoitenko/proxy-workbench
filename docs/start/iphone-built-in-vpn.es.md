---
layout: guide
lang: es
title: "VPN integrada en iPhone: qué puede y qué no puede hacer"
description: "Por qué los Ajustes del iPhone admiten su propio servidor IKEv2, pero no VLESS, WireGuard ni listas abiertas de servidores."
entrance: open
order: 14.8
---

# VPN integrada en iPhone: qué puede y qué no puede hacer

[English](iphone-built-in-vpn.md)

Quiere una VPN en su iPhone usando solo la opción integrada **Ajustes → VPN** de Apple o un perfil `.mobileconfig`, sin instalar ninguna aplicación del App Store.

- **Qué puede hacer:** conectarse a **su propio servidor IKEv2** (por ejemplo, strongSwan) añadido a mano o mediante un perfil `.mobileconfig`, con cifrado moderno (como AES-256-GCM y SHA2-256), usuario y contraseña (EAP), certificado o clave compartida, MOBIKE y reglas bajo demanda. El iPhone también acepta un perfil `.mobileconfig` para DNS cifrado (`proxy-workbench unblock share --dns`), aunque el DNS solo no es una VPN.
- **Qué no puede hacer:** el cliente integrado de Apple no admite `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` ni `WireGuard`. Las listas abiertas de servidores no pueden conectarse mediante los ajustes integrados de VPN. La configuración de servidor propio de Proxy Workbench instala Mihomo en lugar de IKEv2, así que la aplicación no genera un perfil VPN `.mobileconfig` listo para usar. Además, IKEv2 no disfraza el tráfico y se bloquea con facilidad en redes que filtran protocolos VPN.

1. Si ya tiene su propio servidor IKEv2, abra **Ajustes → General → VPN y gestión de dispositivos → VPN → Añadir configuración VPN**, elija **IKEv2**, introduzca el servidor, el ID remoto, el ID local y su usuario o certificado, y actívelo.
2. Si su servidor IKEv2 le da un archivo `.mobileconfig`, ábralo en **Safari** (otros navegadores solo guardan el archivo), pulse **Permitir** y, en menos de 8 minutos, abra **Ajustes → Perfil descargado → Instalar** ([Apple](https://support.apple.com/102400)).
3. Para usar nuestra lista abierta de servidores o una clave VLESS, Trojan, Shadowsocks o WireGuard en iPhone sin ordenador, instale una aplicación gratuita del App Store: consulte [Su iPhone: una opción que le sirve](iphone.es.md) y [Servidores gratuitos en iPhone](iphone-apps.es.md).
4. Si no puede instalar aplicaciones y tiene un ordenador en el mismo Wi-Fi, use el proxy Wi-Fi de una línea o el perfil de DNS cifrado: consulte [DNS cifrado en un archivo y proxy Wi-Fi de una línea](iphone-dns-proxy.es.md).

## Si no ha funcionado

- **IKEv2 integrado se queda en Conectando o se corta.** Puede que la red bloquee IKEv2 (UDP 500/4500), o que el servidor use cifrados antiguos que las versiones recientes de iOS han retirado. Cambie a un protocolo disfrazado en [Hiddify o Karing](iphone.es.md).
- **El archivo `.mobileconfig` descargado ha desaparecido.** Instálelo en menos de 8 minutos en **Ajustes → Perfil descargado**. Elimine los perfiles antiguos en **Ajustes → General → VPN y gestión de dispositivos**.
- **No sabe qué opción le conviene para su iPhone.** Responda a tres preguntas breves en [Su iPhone: una opción que le sirve](iphone.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
