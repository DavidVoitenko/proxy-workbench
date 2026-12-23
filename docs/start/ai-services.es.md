---
layout: guide
lang: es
title: "No se abren ChatGPT ni otros servicios de IA"
description: "Elija los servicios que necesita. La aplicación busca una conexión que los acepte y se conecta."
entrance: open
order: 5
---

# No se abren ChatGPT ni otros servicios de IA

[English](ai-services.md)

Un servicio de IA puede mostrar su página y aun así rechazar su país o su dirección. La aplicación comprueba cada servicio según sus propias reglas. Por eso, una página que dice «no disponible en su país» no cuenta como abierta. Conoce ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney y Mistral.

**El botón que necesita: Buscar una forma y conectar**

## En un ordenador

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las opciones y ajustes** y después **Para servicios de IA: ChatGPT, Claude, Gemini**.
3. Elija los servicios que necesita. ChatGPT, Claude y Gemini ya están seleccionados: pulse uno para quitarlo. Cuantos más elija, más difícil será encontrar una dirección que sirva para todos.
4. Pulse **Comprobar desde aquí**. Si todos indican **funciona**, el problema no es la red y no necesita hacer nada más.
5. Pulse **Buscar una forma y conectar**. La aplicación prueba primero sus propios servidores y le pregunta antes de usar servidores de otras personas.
6. Espere a que aparezca **Estás conectado** o **Activado, sin servidor**. La aplicación solo se conecta cuando todos los servicios elegidos le dan acceso. Después, abra el servicio e inicie sesión como siempre.

<img src="../assets/screenshots/open/ai-services.webp" alt="Lista de servicios de IA con el resultado de la comprobación" width="440">

## En un teléfono Android

1. En [Workbench VPN](phone-android.es.md), pulse **Más** y después **Servicios de IA**.
2. Elija los servicios que necesita. La aplicación busca un servidor que le dé acceso a todos y se conecta.

## Qué significan los resultados

- **Funciona.** El servicio acepta esta dirección. La aplicación no inicia sesión y, por eso, no puede ver los límites de su cuenta.
- **No disponible en el país de esta dirección.** Necesita un servidor en otro país.
- **Rechaza esta dirección.** El país sirve, pero el servicio ha bloqueado esta dirección concreta. Puede que otra funcione.
- **El servicio no funciona.** Espere y vuelva a intentarlo.
- **No está claro.** Abra el servicio en el navegador y compruébelo.

**Tenga en cuenta.** Cambiar de país no modifica las condiciones del servicio, que puede limitar una cuenta. OpenAI y Anthropic publican sus listas de países: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Si no ha funcionado

- **«Estos sitios no se abrieron con ninguna de las opciones de la aplicación».** Elija menos servicios y vuelva a intentarlo. El mensaje indica cuáles lo rechazaron.
- **La aplicación dice «funciona», pero el navegador pregunta si es una persona.** Confírmelo usted en el navegador. La aplicación no lo hace por usted.
- **Funcionaba y ha dejado de funcionar.** El servicio ha bloqueado la dirección. Pulse otra vez **Buscar una forma y conectar**.
- **Ocurre a menudo.** Estos servicios bloquean muchas direcciones gratuitas. [Su propio proxy](own-proxy.es.md) suele ser más estable y mantiene la misma dirección.
- **Prefiere usar un terminal.** Con el paquete de Python, `proxy-workbench unblock check` comprueba la conexión desde aquí, y `proxy-workbench unblock up --auto --for chatgpt --system-proxy` busca una forma de conectarse y conecta el navegador. Para todos los servicios, escriba `ai`. Con el instalador de Windows, el comando es `proxy-workbench-cli`.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
