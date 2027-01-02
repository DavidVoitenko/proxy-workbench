---
layout: guide
lang: es
title: "VPN en el iPhone a través de Telegram"
description: "Obtenga un perfil o un código QR desde un bot, abra la página de configuración en Safari o añada un servidor compartido por alguien de confianza."
entrance: open
order: 14.8
---

# VPN en el iPhone a través de Telegram

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

Abra la [Mini App](https://t.me/ProxyWorkbenchBot?startapp) o envíe `/start` y pulse **iPhone**. El comando `/iphone` abre la tarjeta directamente. Si Telegram no está disponible, abra la [página para iPhone](https://proxyworkbench.com/iphone.es.html) en Safari.

## VPN gratis en tres pasos

1. Pulse **1. Instalar la aplicación**. Instale la aplicación gratuita [**sing-box** desde el App Store](https://apps.apple.com/app/id6785326793).
2. Vuelva a Telegram y pulse **2. Añadir nuestra VPN**. Si la página se queda dentro de Telegram, abra el menú del navegador y elija **Abrir en Safari**. Pulse **Añadir a sing-box**, permita que Safari abra la aplicación y confirme la importación. En sing-box, pulse **Import** y luego **Create**.
3. La primera vez, pulse **Install Network Extension** en sing-box, luego **Permitir**, e introduzca el código del iPhone. Seleccione el perfil nuevo y pulse ▶︎. La aplicación cambia de servidor automáticamente. Use el mismo interruptor para desactivar la VPN.

En la Mini App, pulse el número de cada paso para marcarlo como hecho. El botón verde abre el paso siguiente. Active la VPN en sing-box.

**¿Necesita un país concreto?** Antes del paso 2, pulse **Elegir país** o envíe `/country`. Primero aparecen los países que respondieron más rápido en la última comprobación. El número junto a cada país indica cuántos servidores respondieron. Escriba un nombre o código de país. Elija el país y pulse **Añadir nuestra VPN**. Para quitar su elección, seleccione **Todos los países**. En la Mini App, pulse la estrella para guardar un país como favorito en este dispositivo. Púlsela otra vez para quitarlo.

El bot muestra cuántos servidores respondieron y hace cuánto se comprobaron. Usa la hora UTC de la comprobación. El [perfil](iphone-auto-switch.es.md) incluye una selección de servidores. Si la lista tiene más de un día, actualícela. Si un país desaparece, elija otro o inténtelo más tarde.

**¿Configura otro teléfono?** Pulse QR en la tarjeta de iPhone. En el segundo teléfono, escanee el código con la app Cámara o, en sing-box, elija **Nuevo perfil** → **Escanear código QR**. También puede añadir la dirección que aparece en el pie del mensaje como perfil remoto. El archivo es `iphone.json` para todos los países o `servers/CC.json` para un solo país.

**¿No puede conectarse?** Pulse **¿No puede conectarse?** o envíe `/help` y pruebe un paso cada vez. Consulte la [guía](it-does-not-work.es.md) o pruebe [otras aplicaciones para iPhone](iphone-without-computer.es.md).

Use `/check` para comparar direcciones. Pulse la primera fila antes de conectarse, active la VPN en sing-box y compruebe la segunda fila. Un cambio de dirección por sí solo no demuestra que la VPN esté activa. El comando `/proxy` ofrece un [proxy solo para Telegram](free-telegram-proxy.es.md). Confírmelo en Telegram. Para desactivarlo, abra los ajustes de proxy de Telegram.

**Recomendar a un amigo** abre el selector de chats. La tarjeta solo contiene un enlace público al bot. Usted elige el destinatario y confirma antes de enviar. Para otros dispositivos use `/android` y `/desktop`.

**¿Dónde está el canal?** Las noticias y las nuevas versiones se publican en el canal de Telegram [@ProxyWorkbench](https://t.me/ProxyWorkbench). No es el bot: el bot sirve para configurar, el canal solo publica noticias. Pulse **Novedades del canal** en la primera pantalla del bot (junto a **Sitio web**) o al lado de **Recomendar a un amigo** tras pulsar **Funciona**. En la Mini App, abra **Ayuda** y busque **Dónde encontrarnos**. El comando `/links` muestra el canal, el [sitio web](https://proxyworkbench.com/), GitHub, YouTube, TikTok e Instagram. Los enlaces solo se abren cuando usted los pulsa.

## Usar un servidor de alguien de confianza

El propietario de un bot privado le entrega una invitación aparte de un solo uso. En un chat privado, escriba `/start`, un espacio y ese código. Copie el enlace del servidor de la respuesta. En Karing elija **Agregar perfil** y **Importar desde portapapeles**, o escanee el código QR en la aplicación desde otra pantalla. Este enlace ya contiene la clave: no lo comparta ni lo pegue en ningún sitio web.

El bot funciona hasta 8 horas mientras siga encendido el ordenador de su propietario. Envíe `/stop` para dejar de usar el acceso y no recibir más respuestas con servidores. Solo el propietario del servidor puede cancelar una clave que usted ya haya recibido. Para poner en marcha su propio bot, consulte la [guía para el propietario (EN/RU)](../../packaging/community/telegram-bot.md).

## Privacidad y ayuda

- Los servidores gratuitos los gestionan desconocidos que pueden ver qué sitios visita. No introduzca contraseñas ni acceda a su banco a través de ellos.
- Este bot funciona en los servidores de Telegram. Usa su número de chat y su idioma para responder y mantiene un contador de solicitudes durante un minuto. Cuando pulsa **Funciona**, el menú del chat lo recuerda para no volver a pedirle una estrella. El bot no guarda historial del chat.
- La Mini App carga el script de Telegram Web App desde `telegram.org` y lee las listas de servidores desde GitHub, que ve su dirección IP. Cloudflare solo la ve cuando usted pulsa **Comprobar**. Los resultados se quedan únicamente en la memoria de la ventana abierta. El bot nunca le pide su número de teléfono, contraseña ni código de inicio de sesión.
- Si Telegram no se abre, use [Safari](https://proxyworkbench.com/iphone.es.html) o la [guía de proxy gratis para Telegram](free-telegram-proxy.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
