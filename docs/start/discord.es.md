---
layout: guide
lang: es
title: "Discord: voz y pantalla compartida"
description: "Solucione los errores de voz de Discord con una VPN que admita UDP y envíe solo Discord por la VPN."
entrance: open
order: 33
---

# Discord: voz y pantalla compartida

[English](discord.md)

El chat de Discord no se abre, la voz se queda en RTC Connecting o No Route, o falla la pantalla compartida.

La guía de [errores de conexión de voz de Discord](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) explica que la voz de Discord necesita UDP y solo funciona en VPN compatibles con UDP. Un proxy solo para el navegador no transporta el tráfico de voz de Discord.

## Solo Discord por la VPN (Windows y Linux)

1. Abra Proxy Workbench y elija **Internet**. Pulse **Todas las opciones y ajustes**, luego **Elegir qué sitios pasan por la conexión**.
2. Continúe solo si otros programas pueden usar su dirección real. En **Programas**, seleccione **Solo estos programas por la VPN**, pulse **Elegir un programa** y elija Discord (si las actualizaciones lo guardan en una carpeta de versión, seleccione el archivo ejecutable de Discord dentro de ella).
3. Active **Todo el ordenador, todos los programas (VPN)** para que la aplicación pueda dirigir el tráfico por programa y transportar UDP.
4. Pulse **Guardar** y luego **Conectar** ([Elegir qué pasa por la VPN](whole-computer.es.md)).

Si su Mac no tiene selector de programas, active **Todo el ordenador** para las llamadas de voz o use **Solo los sitios de mi lista** para el chat web.

## En un teléfono Android

1. Abra [Workbench VPN](phone-android.es.md), pulse **Para qué: todo** y elija **Llamadas** (o abra **Más** → **Juegos y llamadas**).
2. Pulse **Conectar**. Si acepta que las demás aplicaciones se conecten directamente y muestren su dirección a los sitios, abra **Más → Aplicaciones que usan la VPN → Solo las elegidas** y deje marcada solo Discord.
3. Vuelva atrás y pulse **Reconectar** si se lo pide. Si Android bloquea las conexiones sin VPN, las demás aplicaciones se quedarán sin acceso a internet.

Algunos servidores gratuitos bloquean UDP. Para llamadas largas y para compartir pantalla, conviene usar [su propio servidor](own-server.es.md). No introduzca su contraseña de Discord en servidores públicos gratuitos ([¿Es seguro?](is-it-safe.es.md)).

## Si no ha funcionado

- La voz se queda en RTC Connecting o No Route. Asegúrese de que **Todo el ordenador** esté activado y pulse **Otro servidor** para buscar uno que admita UDP.
- Discord dejó de funcionar tras una actualización. Una actualización puede mover el archivo del programa. Quite la fila antigua y vuelva a elegir el nuevo archivo de Discord.
- La voz solo funciona en un navegador. Revise las reglas del cortafuegos o antivirus local para Discord como sugiere el [soporte de Discord](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
