---
layout: guide
lang: es
title: "Una VPN gratuita con proxies gratuitos"
description: "La aplicación busca proxies gratuitos, los comprueba en sus sitios y se conecta a uno que funciona."
entrance: open
order: 11
---

# Una VPN gratuita con proxies gratuitos

[English](free-proxies-vpn.md)

El botón **Conectar** ya prueba proxies gratuitos si no encuentra una opción mejor. Use esta página si quiere usar precisamente esos, por ejemplo, para abrir un sitio.

**El botón que necesita: Buscar y conectar**

## Qué hacer

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las opciones y ajustes** y después **Opciones gratis: sin servidor, Telegram**.
3. Abra **Proxies gratuitos: buscar, comprobar y conectar**.
4. Escriba el sitio que necesita o deje el campo vacío.
5. Marque **Entiendo el riesgo y no escribiré contraseñas** y pulse **Buscar y conectar**. La aplicación consulta listas públicas y muestra el recuento: **Comprobando cuáles funcionan**.
6. Cuando aparezca **Está conectado**, abra el sitio.

<img src="../assets/screenshots/open/free-proxies.webp" alt="La aplicación cuenta los proxies gratuitos que ha comprobado" width="440">

## Qué comprueba la aplicación

- Que el sitio que indicó se abre de verdad a través del proxy.
- Que nadie cambie el certificado de este sitio en ese momento. Si detecta que un proxy lo hace, la aplicación lo descarta.
- Que el proxy siga funcionando. Si deja de funcionar, la aplicación prueba el siguiente y le avisa cuando quedan pocos.

## Qué puede ver el dueño del proxy

Personas desconocidas administran estos proxies. Sus dueños pueden ver su dirección y qué sitios abre. No pueden leer lo que usted lee o escribe en un sitio con `https://`. Su proveedor de internet sigue viendo qué sitios abre.

**No lo use** para el banco, el correo, el trabajo ni nada que requiera una contraseña. Para eso, use [su propio proxy](own-proxy.es.md).

## Si no ha funcionado

- **No se encontraron proxies.** Deje vacío el campo del sitio y vuelva a pulsar el botón.
- **Va lento.** Es normal en los proxies gratuitos. Pulse **Buscar más proxies gratuitos**.
- **Funcionaba, pero ha dejado de funcionar.** Los proxies gratuitos duran horas, no meses. Vuelva a buscarlos.
- **Necesita las direcciones.** Consulte [Buscar proxies gratuitos que funcionen](find-free-proxies.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
