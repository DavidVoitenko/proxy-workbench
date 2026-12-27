---
layout: guide
lang: es
title: "Iniciar la VPN automáticamente en iPhone: Wi-Fi desconocidas y aplicaciones elegidas"
description: "Cómo activar la VPN automáticamente en un iPhone con Atajos, Conectar a petición y qué admite nuestro generador de perfiles de configuración."
entrance: open
order: 14.1
---

# Iniciar la VPN automáticamente en iPhone: Wi-Fi desconocidas y aplicaciones elegidas

[English](iphone-auto-vpn.md)

Sin ordenador, su iPhone puede activar la VPN automáticamente al abrir una aplicación elegida o al salir del Wi-Fi de casa usando la app **Atajos** de Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) y [Karing](https://apps.apple.com/app/id6472431552). Para mantener la VPN siempre activa, use **Conectar a petición** de iOS ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Con una aplicación elegida

Hiddify no tiene acción de Atajos para iniciar su túnel desde fuera, así que use **Karing**. Conéctese manualmente dentro de Karing una vez primero para que iOS guarde la configuración VPN.

1. Abra **Atajos** y vaya a la pestaña **Automatización**.
2. Pulse **+** y elija **App**.
3. Elija la aplicación que quiera, deje **Se abre**, elija **Ejecutar inmediatamente** y pulse **Siguiente**.
4. Pulse **Nueva automatización vacía**, busque **Karing**, añada su acción para activar o desactivar la VPN y ponga **ON** activado.
5. Pulse **Hecho**. Para desactivar la VPN al cerrar la aplicación, cree una segunda automatización con **Se cierra** y el interruptor desactivado.

En algunas versiones de iOS, el interruptor de Karing en Atajos puede no cambiar el estado: si ocurre, pulse el escudo directamente dentro de Karing.

## En una Wi-Fi desconocida

Atajos actúa con redes concretas por su nombre, no con cualquier Wi-Fi desconocida, así que apunte a su red de casa:

1. En **Atajos**, abra **Automatización → + → Wi-Fi** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Elija su red de casa, marque al desconectarse de ella, elija **Ejecutar inmediatamente** y añada la acción de **Karing** para activar la VPN.
3. Cree una segunda automatización que desactive **Karing** al conectarse a su red de casa.

Para mantener la VPN conectada todo el tiempo, abra **Ajustes → VPN**, pulse la «i» junto a **Karing** y active **Conectar a petición** (o **Mantener siempre conectado** dentro de Karing).

Si la VPN se activa sola todo el rato y quiere pararlo, vea [Cómo desactivar o eliminar cualquier VPN](turn-off-vpn.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
