---
layout: guide
lang: es
title: "Nintendo Switch y Switch 2 a través de una VPN"
description: "Introduzca la dirección y el puerto de un teléfono Android o un ordenador en los ajustes de red de Switch."
entrance: open
order: 18
---

# Nintendo Switch y Switch 2 a través de una VPN

[English](nintendo-switch.md)

No puede instalar una aplicación VPN en Nintendo Switch o Switch 2, pero los ajustes de red incluyen un proxy manual. Un proxy es la dirección de su teléfono o su ordenador, que envía el tráfico web de la consola a través de la VPN.

**Qué necesita:** una Nintendo Switch o Switch 2 y un teléfono Android o un ordenador conectados a la misma red Wi-Fi doméstica o al punto de acceso del teléfono (o conectados por cable al mismo router). Una red Wi-Fi de invitados separa los dispositivos y no funcionará.

**El botón que necesita: Compartir la VPN** (Android)

## Desde un teléfono Android

1. Conecte **Workbench VPN** en el teléfono a través de un servidor. No se puede compartir en el modo directo sin servidor. Cómo instalar la aplicación: [Android](phone-android.es.md).
2. En la pantalla principal pulse **Compartir la VPN con un televisor** (o abra **Más → Compartir la VPN**) y pulse **Compartir**. Mantenga esta página abierta: **Dirección** y **Puerto** aparecen justo debajo de los pasos (el puerto suele ser `8899`).
3. Conecte Switch o Switch 2 a la misma red Wi-Fi, al punto de acceso del teléfono o al mismo router mediante un cable LAN.
4. Abra los ajustes del proxy ([guía de Nintendo](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): Menú HOME → Configuración de la consola → Internet → Configuración de internet. Para Wi-Fi, elija su red en Redes registradas; en Switch 2 con cable LAN a través de la base, elija Conexión por cable en Redes guardadas. Seleccione Cambiar los ajustes → Ajustes del proxy → Activado.
5. Introduzca la dirección del teléfono en Servidor y el puerto en Puerto. Deje Autenticación automática desactivada (deje vacíos el nombre de usuario y la contraseña). Seleccione Guardar y después **Aceptar**.
6. Conéctese a la red o inicie Probar conexión. El teléfono le preguntará si el dispositivo es suyo: pulse **Sí, permitir**. Vuelva a ejecutar Probar conexión en la consola.

**Cómo comprobar que funciona:** Probar conexión se completa correctamente, la dirección de la consola aparece en **Dispositivos permitidos** en el teléfono y Nintendo eShop o un vídeo se abre con el país de la VPN.

## Desde un ordenador

1. Abra Proxy Workbench en el ordenador y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala con seguridad](../program/download-warnings.md#if-your-system-warns-about-a-download). Pulse **Conectar**.
2. Pulse **Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router**, después **Televisor y consola**, **Consola o televisor con ajustes de proxy** y **Mostrar dirección y puerto**. En esa página aparecen **Dirección** y **Puerto** (el puerto suele ser `8888`, `8080` o `3128`). En una red Wi-Fi pública sin contraseña, la aplicación pregunta primero porque otras personas comparten esa red.
3. Introduzca esa dirección y ese puerto en Switch o Switch 2, en Ajustes del proxy, deje Autenticación automática desactivada y seleccione Guardar y después **Aceptar**.
4. Ejecute Probar conexión en la consola. Pulse **Sí, permitir** en el ordenador y repita Probar conexión.

**Cómo comprobar que funciona:** el ordenador muestra **Funciona a través de este ordenador.** junto a la dirección de la consola y Probar conexión se completa correctamente.

En Windows 11 24H2 o posterior, también puede compartir la propia VPN mediante una red Wi-Fi temporal sin configurar un proxy: ejecute Proxy Workbench como administrador, conéctese a través de un servidor con **Todo el ordenador** y **Ocultar siempre mi dirección**, pulse **Compartir la VPN por wifi** en **Televisor y consola**, conéctese a esa red desde Switch o Switch 2 y configure el DNS manual en `1.1.1.1` y `1.0.0.1`. Esto también transporta tráfico UDP (juego en línea y chat de voz) y bloquea el acceso directo a internet si la VPN se cae. Para detenerlo, pulse **Dejar de compartir por wifi y restaurar los ajustes**.

## Qué pasa por la VPN y cómo volver a la conexión habitual

- Nintendo eShop, las actualizaciones, las descargas y los vídeos pasan por la VPN (solo TCP).
- Los juegos en línea suelen usar UDP y pasan al margen del proxy. Para jugar en línea necesita un router con [su propio servidor](i-have-a-key.es.md), o la red Wi-Fi temporal en Windows 11 24H2 o posterior (descrita arriba). Consulte [un televisor, una consola o un router](tv-console-router.es.md).
- En el teléfono Android, el permiso solo dura durante esta sesión. Si se interrumpe la VPN o el Wi-Fi, el uso compartido se detiene automáticamente. Pulse **Desconectar** junto al dispositivo o **Dejar de compartir** para terminarlo.
- En el ordenador, el acceso queda guardado en la misma red doméstica después de reiniciar (hasta 8 dispositivos a la vez). Pulse **Quitar** junto al dispositivo o **Desactivar para todos** para terminarlo.
- Cuando se detiene el uso compartido o el ordenador está apagado, la consola no tiene internet. Vuelva a poner Ajustes del proxy en Desactivado y seleccione Guardar.

## Si no funciona

- **El teléfono o el ordenador no preguntan nada.** La consola debe estar en la misma red doméstica, no en una red Wi-Fi de invitados. Permita las conexiones entrantes si el cortafuegos del ordenador se lo pregunta.
- **Funcionaba y dejó de hacerlo.** Es posible que el router haya asignado otra dirección al teléfono o al ordenador, o que se haya detenido el uso compartido del teléfono. Vuelva a comprobar la pantalla e introduzca la dirección y el puerto actuales.
- **eShop se abre, pero los juegos en línea no.** El tráfico de los juegos por UDP pasa al margen del proxy. Para jugar en línea necesita un router con su propio servidor.
- **No hay internet después de desactivar el uso compartido.** Vuelva a poner Ajustes del proxy en Desactivado en Switch o Switch 2 y guarde los cambios.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
