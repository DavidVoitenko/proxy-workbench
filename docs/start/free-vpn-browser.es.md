---
layout: guide
lang: es
title: "Extensión VPN gratis para Chrome, Edge y Firefox"
description: "Cargue la extensión de código abierto en Chrome, Edge, Brave, Opera o Firefox sin instalar programas de escritorio ni necesitar permisos de administrador."
entrance: open
order: 66
---

# Extensión VPN gratis para Chrome, Edge y Firefox

[English](free-vpn-browser.md)

La extensión de navegador de Proxy Workbench envía solo el tráfico de este navegador a través de proxies gratuitos comprobados, su propio proxy o la pasarela local. Es gratuita, de código abierto, no requiere cuenta y funciona sin instalar programas de escritorio ni necesitar permisos de administrador.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.es.html">Descargar Proxy Workbench</a></p>

## Cómo cargar la extensión en el navegador

1. Descargue el archivo ZIP para su navegador desde la [guía de la extensión](extension.es.md#descargue-el-archivo-zip) (Chrome/Edge/Brave/Opera/Vivaldi/Yandex, o Firefox 109+) y descomprímalo en una carpeta que vaya a conservar.
2. **Chrome, Edge, Brave, Opera:** abra `chrome://extensions` (o `edge://extensions`, `brave://extensions`, `opera://extensions`), active **Modo de desarrollador**, pulse **Cargar extensión sin empaquetar** y elija la carpeta con `manifest.json`.
3. **Firefox:** abra `about:debugging#/runtime/this-firefox`, pulse **Cargar complemento temporal** y elija `manifest.json` (Firefox elimina los complementos temporales al cerrarse, así que vuelva a cargarlo al reiniciar).
4. Pulse el icono de la extensión, elija **Gratuitos comprobados** (o **Mi proxy** / **Pasarela local**), seleccione **País** y pulse **Conectar**.
5. Lea el aviso sobre proxies gratuitos la primera vez, espere a que el indicador muestre **ON** y pulse **Desconectar** cuando termine.

Los proxies gratuitos pertenecen a desconocidos y solo admiten `https://` y `wss://` (el tráfico `http://` sin cifrar está bloqueado en los sitios seleccionados). Nunca introduzca contraseñas ni abra su banco a través de ellos ([¿Es seguro?](is-it-safe.es.md)). También puede elegir **Solo este sitio**, **Solo esta pestaña** (Firefox), **Solo los sitios de la lista**, **Omitir proxy** y **Limitar WebRTC al conectar** ([guía completa](extension.es.md)).

## ¿La extensión del navegador protege otros programas de mi ordenador?

No. Una extensión de navegador es un proxy solo para ese navegador, no una VPN para todo el dispositivo. Otros navegadores y aplicaciones de escritorio se conectan directamente. Para todo el ordenador, instale la aplicación de escritorio ([guía de conexión](connect.es.md), [Todo el ordenador](whole-computer.es.md)).

## ¿Por qué todavía no está en Chrome Web Store ni en complementos de Firefox?

La extensión aún no está publicada en las tiendas de los navegadores, por lo que debe cargarla manualmente desde el archivo ZIP oficial. Las actualizaciones no llegan automáticamente: descargue el nuevo ZIP, sustituya los archivos en la misma carpeta y recargue la extensión en la página de extensiones.

## ¿Qué pasa con Safari en Mac?

Ninguno de los dos archivos ZIP funciona en Safari porque Safari exige una extensión nativa independiente y una firma de Apple. En su lugar, instale la aplicación de escritorio para Mac; Safari utiliza su proxy del sistema automáticamente ([guía de Safari en Mac](safari-mac.es.md)).

## Si no ha funcionado

- **No se puede activar el Modo de desarrollador.** Una política de empresa o centro educativo bloquea las extensiones manuales en este navegador.
- **No se encontró ningún proxy que funcione tras 12 intentos.** Elija otro país, pulse **Actualizar lista** o inténtelo más tarde.
- **Su banco o un sitio local falla.** Añada su dominio a **Omitir proxy** y pulse **Guardar**.
- **GitHub y los espejos están bloqueados.** Use en su lugar el modo **Mi proxy** o **Pasarela local**.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
