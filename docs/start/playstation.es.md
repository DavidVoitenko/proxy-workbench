---
layout: guide
lang: es
title: "PlayStation: PS5 y PS4 a través de una VPN"
description: "Introduzca la dirección y el puerto de un teléfono Android o un ordenador en los ajustes de red de PlayStation."
entrance: open
order: 17
---

# PlayStation: PS5 y PS4 a través de una VPN

[English](playstation.md)

No puede instalar una aplicación VPN en PlayStation, pero puede configurar un proxy ([guía de Sony](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). PlayStation no admite redes solo IPv6.

**Qué necesita:** una PS5 o una PS4, y un teléfono Android o un ordenador conectados a la misma red Wi-Fi doméstica o al punto de acceso del teléfono, o al mismo router mediante cable. Una red Wi-Fi de invitados separa los dispositivos y no sirve.

**El botón que necesita: Compartir la VPN** (Android)

## Desde un teléfono Android

1. Conecte **Workbench VPN** en el teléfono a través de un servidor. No se puede compartir en el modo directo sin servidor. Cómo instalar la aplicación: [Android](phone-android.es.md).
2. Abra **Más → Compartir la VPN** y pulse **Compartir**. Mantenga esta página abierta: **Dirección** y **Puerto** aparecen justo debajo de los pasos (el puerto suele ser `8899`).
3. Conecte PlayStation a la misma red Wi-Fi, al punto de acceso del teléfono o al mismo router doméstico mediante un cable LAN.
4. Abra los ajustes del proxy en la consola:
   - PS5: Ajustes → Red → Ajustes → Configurar conexión a Internet. Resalte su red, pulse el botón Options del mando, elija Ajustes avanzados y abra Servidor proxy.
   - PS4: Ajustes → Red → Configurar conexión a Internet → Personalizar (deje IP, DHCP, DNS y MTU en Automático hasta que aparezca Servidor proxy).
5. Elija Usar e introduzca la dirección y el puerto que aparecen en el teléfono. PlayStation no tiene campos de usuario ni contraseña para el proxy. Seleccione Listo.
6. Inicie Probar conexión a Internet en la consola. El teléfono le preguntará si el dispositivo es suyo: pulse **Sí, permitir**. Vuelva a iniciar Probar conexión a Internet.

**Cómo comprobar que funciona:** la prueba de conexión de PlayStation se completa, la dirección de la consola aparece en **Dispositivos permitidos** en el teléfono y la tienda o el vídeo se abre en el país de la VPN.

## Desde un ordenador

1. Abra Proxy Workbench en el ordenador y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download). Pulse **Conectar**.
2. Pulse **Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router**, después **Televisor y consola**, **Consola o televisor con ajustes de proxy** y **Mostrar dirección y puerto**. **Dirección** y **Puerto** aparecen en esa página (el puerto suele ser `8888`, `8080` o `3128`). En una red Wi-Fi pública sin contraseña, la aplicación pregunta primero porque otras personas comparten esa red.
3. Introduzca esa dirección y ese puerto en PS5 o PS4, en el mismo menú Servidor proxy, y elija Usar.
4. Inicie Probar conexión a Internet en PlayStation. Pulse **Sí, permitir** en el ordenador y repita Probar conexión a Internet en la consola.

**Cómo comprobar que funciona:** el ordenador muestra **Funciona a través de este ordenador.** junto a la dirección de la consola y la prueba de PlayStation se completa.

En Windows 11 24H2 o posterior, también puede compartir la propia VPN mediante una red Wi-Fi temporal sin configurar un proxy: ejecute Proxy Workbench como administrador, conéctese a través de un servidor con **Todo el ordenador** y **Ocultar siempre mi dirección**, pulse **Compartir la VPN por wifi** en **Televisor y consola**, conéctese a esa red en PlayStation y configure el DNS manual en `1.1.1.1` y `1.0.0.1`. Esto también transporta UDP (juegos en línea y chat de voz) y bloquea el acceso directo a internet si la VPN se corta. Para detenerlo, pulse **Dejar de compartir por wifi y restaurar los ajustes**.

## Qué pasa por la VPN y cómo volver a la conexión habitual

- PlayStation Store, las aplicaciones de vídeo y las descargas de juegos pasan por la VPN (solo TCP).
- Los juegos en línea suelen usar UDP y pasan por fuera del proxy. Para jugar en línea necesita [su propio servidor](i-have-a-key.es.md) en un router, la red Wi-Fi temporal en Windows 11 24H2+ (descrita arriba) o [VPN para toda la casa](home-gateway.es.md) en un ordenador Linux conectado por cable con su propio servidor (los servidores gratuitos sirven para la tienda, los vídeos y las descargas, no para jugar en línea con amigos). Consulte [un televisor, una consola o un router](tv-console-router.es.md).
- En el teléfono Android, el permiso solo dura durante esta sesión. Si se interrumpe la VPN o el Wi-Fi, el uso compartido se detiene automáticamente. Pulse **Desconectar** junto al dispositivo o **Dejar de compartir** para terminarlo.
- En el ordenador, el acceso permanece guardado en la misma red doméstica después de reiniciar (hasta 8 dispositivos a la vez). Pulse **Quitar** junto al dispositivo o **Desactivar para todos** para terminarlo.
- Cuando se detiene el uso compartido o el ordenador está apagado, PlayStation se queda sin internet. Abra el mismo menú Servidor proxy y vuelva a cambiarlo a No usar.

## Si no funciona

- **El teléfono o el ordenador no preguntan nada.** La consola debe estar en la misma red doméstica, no en una red Wi-Fi de invitados. Permita las conexiones entrantes si el cortafuegos del ordenador pregunta por ellas.
- **Funcionaba y dejó de hacerlo.** Es posible que el router haya asignado otra dirección al teléfono o al ordenador, o que se haya detenido el uso compartido del teléfono. Vuelva a comprobar la pantalla e introduzca en la consola la dirección y el puerto actuales.
- **La tienda se abre, pero los juegos en línea no.** El tráfico de los juegos por UDP pasa por fuera del proxy. Para jugar en línea necesita un router con su propio servidor.
- **No hay internet después de desactivar el uso compartido.** Vuelva a cambiar Servidor proxy a No usar en PlayStation.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
