---
layout: guide
lang: es
title: "No se abren ChatGPT ni otros servicios de IA"
description: "Elija los servicios que necesita. La aplicación busca una forma de acceder a ellos y se conecta."
entrance: open
order: 6
---

# No se abren ChatGPT ni otros servicios de IA

[English](ai-services.md)

Un servicio de IA puede mostrar su página y aun así rechazar su país o su dirección. La aplicación comprueba cada servicio según sus propias reglas. Por eso, una página que dice «no disponible en su país» no cuenta como abierta. Sabe comprobar ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney y Mistral.

**El botón que necesita: Buscar una forma y conectar**

## En un ordenador

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las opciones y ajustes** y después **Para servicios de IA: ChatGPT, Claude, Gemini**.
3. Elija solo los servicios que necesita y pulse **Comprobar desde aquí**. Si todos indican **funciona**, el problema no es la red.
4. Pulse **Buscar una forma y conectar**. La aplicación prueba primero sus propios servidores y le pregunta antes de usar servidores de otras personas.
5. Espere a que aparezca **Está conectado** o **Activado, sin servidor**, abra el servicio e inicie sesión como siempre.

Tras aceptar los servidores públicos, la aplicación también lee `opens.json` junto a la lista de servidores (como máximo una vez cada tres horas; se ignora si tiene más de 24 horas). Debajo de ChatGPT, Claude, Gemini y Copilot muestra cuántos países permiten abrirlos, por ejemplo **Se abre en 53 de 55 países**. Cuando un país elegido rechaza uno de sus servicios, sugiere otros países y ofrece un botón para cambiar. Durante una búsqueda, primero se prueban los países donde se abrieron todos los servicios elegidos, después los desconocidos y por último los rechazados. Cada servidor se sigue comprobando antes de usarlo y el país que usted elija siempre tiene prioridad.

<img src="../assets/screenshots/open/ai-services.es.webp" alt="Lista de servicios de IA con el resultado de la comprobación" width="440">

## En un teléfono Android

1. En [Workbench VPN](phone-android.es.md), pulse **Más** y después **Para servicios de IA**.
2. Elija los servicios que necesita. La aplicación busca un servidor que le dé acceso a todos y se conecta.

## Qué significan los resultados

- **Funciona.** El servicio acepta esta dirección. La aplicación no inicia sesión y, por eso, no puede ver los límites de su cuenta.
- **No disponible en el país de esta dirección.** Necesita un servidor en otro país.
- **Rechaza esta dirección.** El país sirve, pero el servicio ha bloqueado esta dirección concreta. Puede que otra funcione.
- **El propio servicio está caído.** Espere y vuelva a intentarlo.
- **No está claro.** Abra el servicio en el navegador y compruébelo.

**Conviene saber.** Cambiar de país no cambia las condiciones del servicio, y este puede limitar una cuenta. OpenAI y Anthropic publican sus listas de países: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Si no ha funcionado

- **«No se pudo acceder a estos sitios con ninguna de las opciones disponibles».** Elija menos servicios y vuelva a intentarlo. El mensaje indica cuáles rechazaron la conexión.
- **La aplicación dice «funciona», pero el navegador pregunta si es una persona.** Confírmelo usted en el navegador. La aplicación no lo hace por usted.
- **Funcionaba y ha dejado de funcionar.** El servicio ha bloqueado la dirección. Pulse otra vez **Buscar una forma y conectar**.
- **Ocurre a menudo.** Estos servicios bloquean muchas direcciones gratuitas. [Su propio proxy](own-proxy.es.md) suele ser más estable y mantiene la misma dirección.
- **Prefiere usar un terminal.** Con el paquete de Python, `proxy-workbench unblock check` comprueba la conexión desde aquí (y muestra los mismos recuentos por país y sugerencias cuando hay un `opens.json` reciente guardado), y `proxy-workbench unblock up --auto --for chatgpt --system-proxy` busca una forma de conectarse y conecta el navegador. Para todos los servicios, escriba `ai`. Con el instalador de Windows, el comando es `proxy-workbench-cli`.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
