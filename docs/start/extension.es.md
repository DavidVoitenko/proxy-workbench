---
layout: guide
lang: es
title: "Extensión para el navegador con un botón"
description: "Cargue la extensión en Chrome, Edge, Brave, Opera o Firefox para conectar solo este navegador mediante proxies gratuitos comprobados, su propio proxy o la pasarela local."
entrance: open
order: 3.5
---

# Extensión para el navegador con un botón

[English](extension.md)

La extensión sirve para un ordenador donde no se pueden instalar programas. Cambia la dirección solo para este navegador y no necesita permisos de administrador.

**El botón que necesita: Conectar**

## Descargue el archivo ZIP

- Para Chrome, Edge, Brave y Opera: [proxy-workbench-extension-chrome.zip](https://davidvoitenko.github.io/proxy-workbench/assets/extension/proxy-workbench-extension-chrome.zip)
- Para Firefox 109 o posterior: [proxy-workbench-extension-firefox.zip](https://davidvoitenko.github.io/proxy-workbench/assets/extension/proxy-workbench-extension-firefox.zip)

Las tiendas de los navegadores todavía no tienen la extensión, así que debe cargarla manualmente. No necesita Python ni ningún otro programa. Si la descarga no comienza, consiga los mismos archivos [en GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## Instalar en Chrome, Edge, Brave y Opera

1. Descomprima el archivo ZIP en una carpeta que vaya a permanecer en su sitio, por ejemplo, en sus documentos. El navegador lee la extensión desde allí, así que no borre ni mueva la carpeta.
2. Abra la página de extensiones: `chrome://extensions`, `edge://extensions`, `brave://extensions` u `opera://extensions`.
3. Active **Modo de desarrollador**.
4. Pulse **Cargar extensión sin empaquetar** y elija la carpeta que contiene `manifest.json`.
5. Fije Proxy Workbench en la barra de herramientas.

Una versión nueva no llega sola. Vuelva a descargar el archivo ZIP, sustituya los archivos en la misma carpeta y pulse la flecha circular de la tarjeta de la extensión.

## Instalar en Firefox

1. Descomprima el archivo ZIP en una carpeta.
2. Abra `about:debugging#/runtime/this-firefox`.
3. Pulse **Cargar complemento temporal…** y elija `manifest.json` de esa carpeta.

Firefox conserva un complemento cargado de esta forma solo hasta que cierre el navegador. Después de cada inicio, vuelva a cargar `manifest.json`. Seguirá así hasta que la extensión esté en la tienda.

## Cómo usarla

1. Pulse el icono de la extensión y elija una fuente:
   - **Gratuitos comprobados**: proxies HTTP y SOCKS5 que GitHub Actions comprueba cada tres horas para este proyecto, con espejos alternativos.
   - **Mi proxy**: host, puerto y, si hace falta, usuario y contraseña. Si el proxy requiere un inicio de sesión, pulse **Permitir acceso al proxy**.
   - **Pasarela local**: Proxy Workbench en este ordenador (`127.0.0.1:8899` de forma predeterminada).
2. Para los proxies gratuitos, elija **País** (al principio está seleccionado **El más rápido**) y pulse **Conectar**.
3. Antes de usar el primer proxy gratuito, la extensión mostrará un aviso. Léalo y pulse **Entendido, conectar**.
4. La extensión comprueba los candidatos en orden, hasta 12 direcciones con un límite de 6 s para cada una, y muestra el progreso: **Comprobando proxy 3 de 12**.
5. Cuando el indicador muestre **ON**, abra el sitio. Al terminar, pulse **Desconectar**.

## Qué sitios pasan por el proxy

Abra **Ajustes** en la ventana emergente:

- **Todos los sitios** o **Solo los sitios de la lista** (con botones rápidos para YouTube, Instagram, X, ChatGPT, Discord y Spotify, además de un campo para sus propios dominios).
- **Omitir proxy**: dominios, como los de bancos, que deben conectarse directamente. `localhost` y los rangos de IP privadas siempre se conectan directamente.

## Qué debe saber

- **Solo este navegador.** No cambia la conexión de todo el ordenador ni es una VPN del sistema. Los demás programas se conectan directamente.
- **Servidores de desconocidos.** Los proxies gratuitos pertenecen a otras personas. Su propietario ve qué sitios visita. No introduzca contraseñas ni abra su banco a través de ellos.
- **Solo HTTPS.** Solo `https://` y `wss://` pasan por un proxy gratuito. Las páginas `http://` sin cifrar se bloquean en vez de enviarse sin protección.
- **WebRTC.** Mientras está conectada, la extensión establece `webRTCIPHandlingPolicy` en `disable_non_proxied_udp` si el navegador lo permite. Si una política del navegador bloquea este ajuste, WebRTC aún puede mostrar su dirección real.
- **Etiquetas de país.** El archivo de texto `proxies.txt` no incluye el país en cada línea. Si los metadatos solo indican el número de proxies por país, la extensión lo aclara.
- **Sin recopilación de datos.** No se recopila ni se envía nada a ninguna parte. Los ajustes se guardan en este navegador.

## Si no funciona

- **El modo de desarrollador no puede activarse.** Quien administre este ordenador lo ha prohibido, y la extensión no se puede cargar allí.
- **No se encontró ningún proxy que funcione.** La extensión probó hasta 12 direcciones y desactivó el proxy. Pruebe otro país, pulse **Actualizar lista** o inténtelo más tarde.
- **No se pudo cargar la lista de proxies de GitHub ni de sus fuentes alternativas.** Esta red bloquea GitHub y sus fuentes alternativas. Use **Mi proxy** o **Pasarela local**.
- **El proxy dejó de funcionar mientras se usaba.** Con una fuente gratuita, la extensión prueba el siguiente candidato y actualiza el indicador (`...` mientras busca, `ON` al conectar y `X` si falla). Su propio proxy y la pasarela local nunca recurren a un servidor ajeno.
- **No funciona su banco o un sitio local.** Añada su dominio a **Omitir proxy** y pulse **Guardar**.
- **Falla su propio proxy con contraseña.** Compruebe el usuario y la contraseña y pulse **Permitir acceso al proxy**.
- **Necesita una VPN para todo el ordenador.** Use la aplicación de escritorio Proxy Workbench: [Abrir sitios bloqueados con un botón](connect.es.md).

## Constrúyalo usted mismo

Los archivos ZIP se crean a partir de la carpeta [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser). Si quiere crearlos usted mismo, obtenga el código fuente y ejecute este comando con Python 3.11 o posterior. Así obtendrá los mismos archivos:

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

¿Algo no funciona? Pregunte a una IA o [escriba al proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
