---
layout: guide
lang: es
title: "Conectar un script, un agente de IA o n8n"
description: "Obtenga un proxy activo desde una dirección local y elija la forma adecuada de conectar más herramientas."
entrance: proxies
order: 23
---

# Conectar un script, un agente de IA o n8n

[English](api-mcp-n8n.md)

Esta página es para quienes escriben scripts o crean automatizaciones. Su script pregunta a la aplicación, que está en su propio ordenador, y recibe un proxy que funciona. Nada queda abierto a la red.

Primero [encuentre proxies gratuitos](find-free-proxies.es.md) o [compruebe su propia lista](check-my-list.es.md). Los proxies gratuitos son de desconocidos, así que no envíe por ellos contraseñas ni datos privados.

**El botón que necesita: Copiar**

## Qué hacer

1. Abra Proxy Workbench y elija **Pasarela** a la izquierda.
2. Abra **Más ajustes**. Al final de la página, busque la línea **API para tus programas:** y pulse **Copiar**.
3. Pegue en el navegador la dirección copiada. Verá un proxy que funciona. Recargue la página para recibir otro.
4. Use la misma dirección en su script:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: La línea API para tus programas con el botón Copiar -->

## Cuando necesite más

- **Iniciar comprobaciones y leer los resultados desde un programa.** Active arriba **Modo avanzado**, abra **Claves** y pulse **Emitir la primera clave**. El secreto se muestra una sola vez. Después siga la [guía de la API](../automation/api.md) (en inglés).
- **Un agente de IA.** Un servidor MCP local le dice cuántos proxies funcionan y cómo va una comprobación. Solo lee hasta que usted le permita hacer más. [Guía de MCP](../automation/mcp-status.md) (en inglés)
- **n8n.** En su propio servidor de n8n, instale el nodo de la comunidad `n8n-nodes-proxy-workbench`. [Guía de n8n](../automation/n8n.md) (en inglés)

## Si no ha funcionado

- **El navegador muestra un error en lugar de un proxy.** Puede que ahora mismo no haya ningún proxy SOCKS5. Cambie `socks5` por `all` en la dirección o repita la búsqueda.
- **El navegador no puede abrir la dirección.** Proxy Workbench tiene que estar abierto en el mismo ordenador. Compare el puerto con el que aparece en la aplicación.
- **La API responde 403.** La clave no tiene el permiso necesario. Emita otra que lo tenga.
- **Usa Docker.** Dentro de un contenedor, `127.0.0.1` es el propio contenedor. Consulte la [guía de Docker](../automation/docker.md) (en inglés).
- **Los nombres de la izquierda son distintos.** Está activado **Modo avanzado**. Púlselo arriba para volver a la vista sencilla que se explica en esta página.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
