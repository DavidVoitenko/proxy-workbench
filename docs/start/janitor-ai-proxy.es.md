---
layout: guide
lang: es
title: "Proxy para Janitor AI: una dirección de modelo, no un proxy de red"
description: "Por qué los proxies IP:puerto no sirven en la pestaña Proxy de Janitor AI y qué debe escribir en su lugar."
entrance: open
order: 6.5
---

# Proxy para Janitor AI: una dirección de modelo, no un proxy de red

[English](janitor-ai-proxy.md)

Buscó un «proxy para Janitor AI» y encontró direcciones `IP:puerto`, o pegó la dirección `127.0.0.1` de Proxy Workbench en la pestaña **Proxy** de Janitor AI y le salió un error.

En Janitor AI (**API Settings → Proxy**), la palabra **Proxy** se refiere a una **dirección de API de un modelo de IA compatible con OpenAI** (una URL `https://` de un servicio de modelos como OpenRouter), no a un proxy de red HTTP ni SOCKS5.

1. Separe el acceso de red de la URL del modelo. Si el propio sitio web de Janitor AI no se abre en su red, conecte primero su navegador con [un botón](connect.es.md) en Proxy Workbench. **No** pegue `127.0.0.1` ni un proxy de red en los ajustes de Janitor AI.
2. Elija un proveedor oficial de modelos de IA con una API de chat compatible con OpenAI (por ejemplo, [OpenRouter](https://openrouter.ai/) u otro servicio de su confianza) y cree una clave de API en su cuenta. Mantenga esta clave en privado.
3. Copie el **Model Name** (ID del modelo) exacto de la lista de modelos del proveedor, sin cambiar ni un solo carácter.
4. En un chat de Janitor AI, abra el menú → **API Settings → Proxy**, añada una configuración y rellene:
   - **Model Name**: el ID exacto del modelo del paso 3.
   - **Proxy URL** (API URL): la dirección del servicio de chat del proveedor (para OpenRouter: `https://openrouter.ai/api/v1/chat/completions`, sin nada más detrás).
   - **API Key**: su clave de API del paso 2.
5. Pulse **Save Settings** y **recargue la pestaña del navegador** (`F5`). Sin recargar, Janitor AI puede ignorar los nuevos ajustes.

## Si no ha funcionado

- **Error `401` o `403`.** Vuelva a pegar la clave de API sin espacios extra y confirme que esté activa en la cuenta de su proveedor.
- **Error `404` o modelo no encontrado.** Asegúrese de que la URL termine en `/chat/completions` (para OpenRouter) y de que el ID del modelo coincida exactamente con la página del proveedor.
- **Error `429` (límite de solicitudes).** Los planes gratuitos tienen límites estrictos de solicitudes; espere un poco o elija otro ID de modelo.
- **El propio sitio de Janitor AI no se abre.** Consulte [No se abren ChatGPT ni otros servicios de IA](ai-services.es.md) o [No se abre un sitio o una aplicación de mensajería](site-does-not-open.es.md). No envíe nunca claves de API de pago a través de proxies gratuitos en los que no confíe ([¿Es seguro?](is-it-safe.es.md)).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
