---
layout: guide
lang: es
title: "Un servidor de Minecraft rechaza una VPN o un proxy"
description: "Deje que Minecraft salga directamente mientras otras aplicaciones siguen en la VPN, en ordenador o Android."
entrance: open
order: 23
---

# Un servidor de Minecraft rechaza una VPN o un proxy

[English](minecraft.md)

Un servidor multijugador de Minecraft rechaza su conexión mientras hay una VPN o un proxy activo.

Muchos servidores multijugador bloquean direcciones conocidas de VPN y proxy para evitar bots y evasión de bloqueos. La [ayuda de Minecraft](https://help.minecraft.net/hc/en-us) también recomienda revisar VPN, proxies, cortafuegos, NAT y puertos cuando falla el modo multijugador. Haga una excepción solo si acepta mostrar su dirección IP al servidor del juego. Otros programas que usen el mismo ejecutable de Java también pueden salir fuera de la VPN.

## En un ordenador

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las opciones y ajustes** y luego **Elegir qué sitios pasan por la conexión**.
3. En Windows o Linux, bajo **Programas sin VPN**, pulse **Elegir un programa** y añada tanto el lanzador de Minecraft como el archivo del juego o de Java que inicia (consulte [Un programa a través de la VPN](one-program.es.md)).
4. Si su Mac no tiene selector de programas, elija **Todos excepto** e introduzca el nombre de dominio del servidor. Esto también cubre sus subdominios.
5. Pulse **Guardar**, reinicie Minecraft y vuelva a entrar en el servidor.

## En un teléfono Android

1. Abra [Workbench VPN](phone-android.es.md) y pulse **Más**, luego **Aplicaciones que usan la VPN**.
2. Elija **Todas menos las elegidas** y desactive Minecraft. El servidor del juego verá su dirección. Si Android bloquea las conexiones sin VPN, el juego no tendrá acceso a internet.
3. Vuelva atrás, pulse **Reconectar** si se lo pide y reinicie Minecraft.

En un ordenador, la lista de excepciones se pausa mientras **Ocultar siempre mi dirección** está activado. Siga siempre las normas propias de cada servidor sobre VPN y proxies.

## Si no ha funcionado

- El servidor sigue rechazándolo. Compruebe que añadió el ejecutable de Java que usa el lanzador.
- El propio Minecraft está bloqueado en su red. Mantenga la VPN activada, active **Todo el ordenador** y pruebe **Otro servidor** o [su propio proxy](own-proxy.es.md) en lugar de excluir el juego.
- Otros errores de multijugador. Asegúrese de que la versión del juego coincide con la del servidor y consulte los consejos de cuenta o cortafuegos en la [ayuda de Minecraft](https://help.minecraft.net/hc/en-us).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
