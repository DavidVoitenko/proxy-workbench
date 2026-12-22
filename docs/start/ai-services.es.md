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

## Qué hacer

1. Abra Proxy Workbench y elija **Internet abierto** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Abrir servicios de IA**.
3. Marque los servicios que necesita. Elija solo esos: cuantos más marque, más difícil será encontrar una dirección que sirva para todos.
4. Pulse **Comprobar desde aquí**. Si todos indican **Funciona**, el problema no es la red y no necesita hacer nada más.
5. Pulse **Buscar una forma y conectar**. La aplicación prueba primero sus propios servidores y le pregunta antes de usar servidores de otras personas.
6. Espere a que todos los servicios elegidos indiquen **Funciona**. Después, ábralos e inicie sesión como siempre.

<img src="../assets/screenshots/open/ai-services.webp" alt="Lista de servicios de IA con el resultado de la comprobación" width="440">

## Qué significan los resultados

- **Funciona.** El servicio acepta esta dirección. La aplicación no inicia sesión y, por eso, no puede ver los límites de su cuenta.
- **No disponible en el país de esta dirección.** Necesita un servidor en otro país.
- **Rechaza esta dirección.** El país sirve, pero el servicio ha bloqueado esta dirección concreta. Puede que otra funcione.
- **El servicio no funciona.** Espere y vuelva a intentarlo.
- **No está claro.** Abra el servicio en el navegador y compruébelo.

**Tenga en cuenta.** Cambiar de país no modifica las condiciones del servicio, que puede limitar una cuenta. OpenAI y Anthropic publican sus listas de países: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Si no ha funcionado

- **«Ningún servidor ha abierto todos los sitios que necesita».** Marque menos servicios y vuelva a intentarlo. La lista muestra cuál lo ha rechazado.
- **La aplicación dice «Funciona», pero el navegador pregunta si es una persona.** Confírmelo usted en el navegador. La aplicación no lo hace por usted.
- **Funcionaba y ha dejado de funcionar.** El servicio ha bloqueado la dirección. Pulse otra vez **Buscar una forma y conectar**.
- **Ocurre a menudo.** Estos servicios bloquean muchas direcciones gratuitas. [Su propio servidor o proxy](i-have-a-key.es.md) suele ser más estable y mantiene la misma dirección.
- **Prefiere usar un terminal.** `proxy-workbench unblock check` comprueba la conexión desde aquí, y `proxy-workbench unblock up --auto --for chatgpt` busca una forma de conectarse. Para todos los servicios, escriba `ai`.
