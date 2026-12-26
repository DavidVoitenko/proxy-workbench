---
layout: guide
lang: es
title: "VPN gratis en iPhone mediante Telegram Mini App"
description: "Cómo funciona nuestra página de un toque para iPhone en Safari y dentro de Telegram, por qué se abre Safari antes de la app de VPN y qué hacer si Telegram está bloqueado."
entrance: open
order: 14.8
---

# VPN gratis en iPhone mediante Telegram Mini App

[English](iphone-telegram.md)

Telegram no puede activar una VPN en un iPhone por sí solo: Apple solo se lo permite a aplicaciones instaladas. Una Mini App de Telegram ni siquiera puede abrir otra aplicación directamente, porque Telegram solo le deja abrir enlaces normales `http` y `https`.

Nuestra [página de VPN para iPhone](https://proxyworkbench.com/iphone.es.html) funciona tanto directamente en Safari como en forma de Telegram Mini App, sin servidor ni backend de bot.

## Cómo conectarse

1. Abra la [página de VPN para iPhone](https://proxyworkbench.com/iphone.es.html) (o ábrala desde el bot del proyecto en Telegram cuando esté publicado).
2. Elija **Karing**, **Hiddify** o **Happ**, e instálela desde el App Store si todavía no la tiene.
3. Elija un país (evite el suyo) o mantenga **All countries**.
4. Pulse **Add to Karing** (o la aplicación que haya elegido).
   - En **Safari**, el navegador pregunta enseguida si desea abrir la aplicación.
   - En **Telegram**, primero se abre Safari con un botón. Pulse **Open** allí y luego confirme en el aviso.
5. Confirme la adición de la suscripción dentro de la aplicación y pulse conectar. La primera vez, el iPhone pide permitir la configuración VPN: pulse **Permitir** e introduzca su código.

Si busca capturas paso a paso y soluciones para cada aplicación, consulte [Una VPN gratis en un iPhone sin ordenador](iphone-without-computer.es.md), la [tabla de cinco aplicaciones gratuitas](iphone-apps.es.md) y el [selector de opción para iPhone](iphone.es.md).

## Seguridad y privacidad

- Los servidores gratuitos los mantienen personas desconocidas y pueden ver qué sitios abre. No introduzca contraseñas ni abra su banco a través de ellos.
- **Las aplicaciones son de terceros.** Compruebe el nombre del desarrollador en el App Store (Supernova Nebula LLC para Karing, Holistic Resilience para Hiddify, Flyfrog LLC para Happ).
- **No se lee nada de Telegram.** Nuestra página no carga ningún script externo desde `telegram.org`. Al abrirla dentro de Telegram, elimina de inmediato de la dirección los datos de inicio de Telegram (nombre, ID de cuenta e idioma), no los lee nunca y no envía nada al proyecto. GitHub ve su dirección IP al cargar la página y la lista de servidores, como cualquier sitio web.

## ¿No se abre Telegram?

Una Mini App no puede cargarse si el propio Telegram está bloqueado. Abra la [página de VPN para iPhone](https://proxyworkbench.com/iphone.es.html) directamente en Safari, o consulte [Proxy gratis que funciona para Telegram](free-telegram-proxy.es.md) para ver proxies SOCKS5 gratuitos y el puente local de escritorio.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
