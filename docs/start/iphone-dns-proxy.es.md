---
layout: guide
lang: es
title: "DNS cifrado en un archivo y proxy Wi-Fi de una línea"
description: "Lo que Proxy Workbench ya ofrece para un iPhone sin aplicación: un perfil de DNS cifrado y un proxy Wi-Fi automático de una línea."
entrance: open
order: 14.6
---

# DNS cifrado en un archivo y proxy Wi-Fi de una línea

[English](iphone-dns-proxy.md)

Ambas opciones ya existen en Proxy Workbench y funcionan con un ordenador en la misma red Wi-Fi: el perfil de DNS cifrado se sirve desde la terminal y el proxy Wi-Fi de una línea está dentro de la aplicación de escritorio. Ninguna sustituye a una VPN completa fuera de su Wi-Fi de casa.

## DNS cifrado en un archivo (iOS 14 o posterior)

Un perfil `.mobileconfig` cifra las consultas DNS mediante Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) o AdGuard (`adguard`). No es una VPN: solo oculta las consultas DNS ante bloqueos simples y no cambia su dirección IP ([Proxy, VPN, Tor o DNS](vpn-proxy-tor-dns.es.md)).

1. En una terminal del ordenador, ejecute:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   Puede cambiar `cloudflare` por `google`, `quad9` o `adguard`.
2. Escanee el código QR con la cámara del iPhone en la misma Wi-Fi y abra la página en **Safari** (otros navegadores no instalan el perfil). El aviso sobre el certificado de su ordenador es normal: continúe solo si la dirección coincide.
3. Pulse **Descargar el ajuste** y **Permitir**.
4. En menos de 8 minutos, abra **Ajustes → Perfil descargado** y pulse **Instalar** ([Apple](https://support.apple.com/102400)).

Para quitar el perfil más tarde, abra **Ajustes → General → VPN y gestión de dispositivos** y pulse **Eliminar perfil** ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). Todavía no hay botón en la aplicación de escritorio ni descarga directa de `.mobileconfig` en la web: por ahora solo funciona desde la terminal. Más detalles: [Conectar teléfonos desde el ordenador](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## Proxy de una línea en Wi-Fi

Esto envía Safari y la mayoría de las aplicaciones del iPhone por la conexión de Proxy Workbench de su ordenador sin instalar ninguna aplicación en el iPhone ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

1. En el ordenador, abra **Internet**, pulse **Conectar** y espere a que aparezca **Está conectado**.
2. Pulse **Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router → iPhone → Sin aplicaciones, por esta Wi-Fi**. (Terminal: `proxy-workbench unblock share --wifi`.)
3. Escanee el código QR en el iPhone y pulse **Copiar la dirección**.
4. Abra **Ajustes → Wi-Fi**, pulse la «i» junto a su red, abra **Configurar proxy** abajo del todo, elija **Automático**, pegue la dirección en **URL** y pulse **Guardar**.
5. Vuelva a la página del teléfono y pulse **Comprobar**.

**Límites:** solo funciona mientras el ordenador esté encendido en la misma Wi-Fi (no hay un proxy remoto de una línea sin ordenador cerca). Las llamadas, los juegos, el correo y algunas aplicaciones de mensajería no pasan por el ordenador. Al terminar, vuelva a poner **Configurar proxy** en **No**, o los sitios tardarán en responder con el ordenador apagado. Más detalles: [Conecte un iPhone: tres maneras](phone-iphone.es.md#2-sin-aplicaciones-con-esta-red-wi-fi).

Si su ordenador usa servidores gratuitos, los mantienen desconocidos que ven qué sitios abre. No escriba contraseñas ni abra su banco a través de ellos.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
