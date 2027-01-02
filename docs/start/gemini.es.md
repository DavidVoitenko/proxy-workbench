---
layout: guide
lang: es
title: "Gemini no está disponible ni siquiera con una VPN"
description: "Revise paso a paso la dirección del servidor, las cookies del navegador y el país de su cuenta de Google."
entrance: open
order: 28
---

# Gemini no está disponible ni siquiera con una VPN

[English](gemini.md)

Google Gemini dice que no está disponible en su país o no se abre aunque la VPN esté conectada.

## Qué comprobar paso a paso

1. En un ordenador, abra **Todas las opciones y ajustes**, luego **Para servicios de IA: ChatGPT, Claude, Gemini**, marque Gemini y pulse **Buscar una forma y conectar** ([ChatGPT y otros servicios de IA](ai-services.es.md)). En Android, abra **Más** → **Para servicios de IA** y elija Gemini.
2. Compruebe qué país ven los sitios web en la [página de comprobación de conexión](https://proxyworkbench.com/vpn-check.es.html) y compárelo con los [países compatibles con Gemini](https://support.google.com/gemini/answer/13594961) de Google.
3. Abra `gemini.google.com` en una ventana privada nueva para probar sin cookies guardadas.
4. Revise el país de su cuenta de Google, el requisito de edad y el perfil de pagos. Google comprueba el país asociado a su cuenta y las reglas del trabajo, del colegio o de Family Link, no solo su dirección IP. Si se mudó de forma permanente y el país indicado es incorrecto, revise el [formulario de asociación de país de Google](https://policies.google.com/country-association-form).
5. Si usa la aplicación móvil de Gemini, tenga en cuenta que su lista de países compatibles puede ser distinta de la versión web y depende también del país de Google Play.

Google suele bloquear los servidores públicos gratuitos o marcarlos para verificación. No introduzca su contraseña de Google a través de servidores gestionados por desconocidos ([¿Es seguro?](is-it-safe.es.md)); para iniciar sesión con regularidad, use [su propio servidor](own-server.es.md) o [su propio proxy](own-proxy.es.md).

## Si no ha funcionado

- El servidor es rechazado. Pruebe **Otro servidor** o seleccione otro país en **Para servicios de IA**.
- Cuenta de trabajo, colegio o administrada. Un administrador puede desactivar Gemini sin importar su ubicación ni la VPN.
- Google le pide demostrar que es humano. Complete la comprobación usted mismo en el navegador. Proxy Workbench nunca la resuelve por usted.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
