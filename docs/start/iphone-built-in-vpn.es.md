---
layout: guide
lang: es
title: "VPN integrada en iPhone: qué puede y qué no puede hacer"
description: "Por qué los Ajustes del iPhone admiten su propio servidor IKEv2, pero no VLESS, WireGuard ni listas abiertas de servidores."
entrance: open
order: 14.9
---

# VPN integrada en iPhone: qué puede y qué no puede hacer

[English](iphone-built-in-vpn.md)

Quiere una VPN en su iPhone usando solo la opción integrada **Ajustes → VPN** de Apple o un perfil `.mobileconfig`, sin instalar ninguna aplicación del App Store.

## VPN Gate

Los servidores están en manos de desconocidos. Pueden ver y registrar las direcciones de los sitios. L2TP/IPsec usa un cifrado antiguo y una clave compartida que todos conocen.

[Sin aplicaciones ni App Store](https://proxyworkbench.com/iphone.es.html#builtin) · Ver la última comprobación

Comprueba la fecha. La lista no se actualiza sola. Descarga el perfil en Safari, ábrelo y toca Permitir. En Ajustes, abre Perfil descargado. No está firmado. Antes de instalarlo, comprueba que solo incluya conexiones de VPN Gate, sin certificados ni gestión del dispositivo.

En General → VPN y gestión de dispositivos → VPN, elige un servidor y activa la VPN. Si se corta la conexión, el tráfico puede salir sin VPN. Elige otro servidor a mano. Para quitar todas las conexiones, abre Proxy Workbench · VPN Gate y toca Eliminar perfil.

En [VPN Gate](https://www.vpngate.net/en/), elige un servidor L2TP/IPsec y lee las condiciones del operador. Añade una configuración L2TP en la lista de VPN. Introduce la dirección del servidor y los [datos de acceso](https://www.vpngate.net/en/howto_l2tp.aspx). Decide si quieres enviar todo el tráfico por la VPN y guarda los cambios.

## IKEv2

[Su propio servidor IKEv2 para dispositivos Apple](iphone-own-server.es.md)

**Teléfono y otros dispositivos → iPhone y Apple TV → VPN integrada**

Para su propio servidor, recomendamos la VPN integrada. Tras configurarla, ya no necesitará este ordenador. Use únicamente un perfil de su propio servidor. Compruebe la dirección y los certificados antes de instalarlo. Elija un perfil IKEv2 en formato XML de hasta 256 KB.

**Mostrar código QR** · Una sola descarga en la red de casa en un plazo de 5 minutos. No comparta el código. Abra el enlace del código en Safari desde la misma red. Si aparece un aviso, compare la dirección y la huella digital del certificado. Permita la descarga. Tiene 8 minutos para ir a Ajustes → Perfil descargado → Instalar.

**Cancelar descarga** · [sing-box](iphone-auto-switch.es.md)

- **Qué puede hacer:** conectarse a **su propio servidor IKEv2** (por ejemplo, strongSwan) añadido a mano o mediante un perfil `.mobileconfig`, con cifrado moderno (como AES-256-GCM y SHA2-256), usuario y contraseña (EAP), certificado o clave compartida, MOBIKE y reglas bajo demanda. El iPhone también acepta un perfil `.mobileconfig` para DNS cifrado (`proxy-workbench unblock share --dns`), aunque el DNS solo no es una VPN.
- **Qué no puede hacer:** el cliente integrado de Apple no admite `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` ni `WireGuard`.

1. Si ya tiene su propio servidor IKEv2, abra **Ajustes → General → VPN y gestión de dispositivos → VPN → Añadir configuración VPN**, elija **IKEv2**, introduzca el servidor, el ID remoto, el ID local y su usuario o certificado, y actívelo.
2. Si su servidor IKEv2 le da un archivo `.mobileconfig`, ábralo en **Safari** (otros navegadores solo guardan el archivo), pulse **Permitir** y, en menos de 8 minutos, abra **Ajustes → Perfil descargado → Instalar** ([Apple](https://support.apple.com/102400)).
3. Para usar nuestra lista abierta de servidores o una clave VLESS, Trojan, Shadowsocks o WireGuard en iPhone sin ordenador, instale una aplicación gratuita del App Store: consulte [Su iPhone: una opción que le sirve](iphone.es.md) y [Servidores gratuitos en iPhone](iphone-apps.es.md).
4. Si no puede instalar aplicaciones y tiene un ordenador en el mismo Wi-Fi, use el proxy Wi-Fi de una línea o el perfil de DNS cifrado: consulte [DNS cifrado en un archivo y proxy Wi-Fi de una línea](iphone-dns-proxy.es.md).

## Si no ha funcionado

- **IKEv2 integrado se queda en Conectando o se corta.** Puede que la red bloquee IKEv2 (UDP 500/4500), o que el servidor use cifrados antiguos que las versiones recientes de iOS han retirado. Cambie a un protocolo disfrazado en [Hiddify o Karing](iphone.es.md).
- **El archivo `.mobileconfig` descargado ha desaparecido.** Instálelo en menos de 8 minutos en **Ajustes → Perfil descargado**. Elimine los perfiles antiguos en **Ajustes → General → VPN y gestión de dispositivos**.
- **No sabe qué opción le conviene para su iPhone.** Responda a tres preguntas breves en [Su iPhone: una opción que le sirve](iphone.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
