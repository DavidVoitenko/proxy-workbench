---
layout: guide
lang: es
title: "Proxy gratis que funciona para Telegram"
description: "Haga funcionar Telegram con un puente local sin servidores de terceros, proxies SOCKS5 gratis comprobados cada 3 horas o VPN de un botón."
entrance: open
order: 7.5
---

# Proxy gratis que funciona para Telegram

[English](free-telegram-proxy.md)

Tiene tres opciones en Proxy Workbench: un puente local en un ordenador sin servidores de terceros, proxies SOCKS5 gratis comprobados desde la [página de servidores](https://proxyworkbench.com/servers.es.html#links-proxies) o la aplicación, o la VPN completa con un solo botón.

**El botón que necesita: Activar para Telegram**

## 1. Puente local en un ordenador (sin servidor de terceros)

La mejor opción para mensajes en un ordenador sin pasar el tráfico por desconocidos:

1. Abra Proxy Workbench y elija **Internet**.
2. Abra **Todas las opciones y ajustes → Opciones gratis: sin servidor, Telegram → Telegram**.
3. Pulse **Activar para Telegram** y después **Abrir en Telegram**.
4. En Telegram, pulse **Connect Proxy** (`127.0.0.1`). Deje Proxy Workbench abierto mientras chatea.

Pasos completos y cómo desactivarlo después: [Recupere Telegram](telegram.es.md).

## 2. Proxies SOCKS5 gratis comprobados

- **Desde la página actualizada:** abra [servers.es.html](https://proxyworkbench.com/servers.es.html#links-proxies) y copie `proxies/socks5.txt` (se actualiza cada 3 horas mediante comprobaciones en GitHub; use el enlace **espejo** si GitHub no abre). Pegue una dirección en los ajustes de proxy de Telegram.
- **En la aplicación de ordenador:** elija **Prueba → Más ajustes**, seleccione **Página web de Telegram** en **¿Para qué necesitas el proxy?** y pulse **Buscar**. Pulse **Copiar** para obtener una lista de direcciones que funcionan, o active **Pasarela** (`127.0.0.1:8899`) y pulse **Abrir en Telegram Desktop**. Vea [Encuentre proxies gratis](find-free-proxies.es.md) y [Una sola dirección para mi programa](one-address.es.md).
- **En un teléfono Android:** en **Workbench VPN**, abra **Más → Proxies gratis → Buscar proxies**, filtre por **SOCKS5**, copie una dirección y péguela en los ajustes de proxy de Telegram.

## Con sinceridad sobre los proxies gratis para Telegram

- **Llamadas de voz y vídeo:** comprobar **Página web de Telegram** solo prueba la página web pública, no las llamadas. La mayoría de los proxies SOCKS5 gratis y la pasarela local no transmiten UDP. Para llamadas, conéctese con un botón y active [**Todo el ordenador**](whole-computer.es.md) (o use **Workbench VPN** en Android con un servidor que admita UDP).
- **Vida corta:** los proxies gratis dejan de funcionar enseguida. Vuelva a comprobarlos justo antes de usarlos.
- **Seguridad:** desconocidos gestionan los proxies gratis. Proxy Workbench nunca le pide su código de acceso ni su contraseña de Telegram ([preguntas frecuentes de Telegram](https://telegram.org/faq)). Telegram cifra sus mensajes por sí mismo, como siempre.
- **Sus propios proxies:** si tiene su propia lista SOCKS5 o MTProto, vea [Transferir ajustes personales de SOCKS5 y MTProto](../gateway/telegram-profile.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
