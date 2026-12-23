---
layout: guide
lang: es
title: "PlayStation: PS5 y PS4 a través de una VPN"
description: "Introduzca la dirección y el puerto de un teléfono Android o un ordenador en los ajustes de red de PlayStation."
entrance: open
order: 18.1
---

# PlayStation: PS5 y PS4 a través de una VPN

[English](playstation.md)

No puede instalar una aplicación VPN en PlayStation, pero los ajustes de red permiten usar un proxy. Use un teléfono Android o un ordenador conectado a la misma red doméstica.

**El botón que necesita: Compartir la VPN con un televisor** (Android)

## Desde un teléfono Android

1. Conecte **Workbench VPN** en el teléfono a través de un servidor. No se puede compartir en el modo directo sin servidor. Cómo instalar la aplicación: [Android](phone-android.es.md).
2. Abra **Más → Compartir la VPN con un televisor** y pulse **Compartir**. La pantalla mostrará una dirección y un puerto. Deje abierta esta página.
3. Conecte PlayStation a la misma red Wi-Fi, al punto de acceso del teléfono o al mismo router doméstico mediante un cable LAN.
4. Abra los ajustes del proxy en la consola:
   - En PS5, vaya a Ajustes → Red → Ajustes → Configurar conexión a Internet, elija su red, pulse el botón Options del mando, abra Ajustes avanzados y busque Servidor proxy.
   - En PS4, vaya a Ajustes → Red → Configurar conexión a Internet, elija Wi-Fi o Usar un cable LAN y después Personalizar. Deje IP, DHCP, DNS y MTU en automático o sin especificar hasta que aparezca Servidor proxy.
   - Si el nombre de una opción cambia tras una actualización del sistema, abra los ajustes de la red guardada y busque Servidor proxy.
5. Elija Usar e introduzca la dirección y el puerto del teléfono. PlayStation no tiene campos de usuario ni contraseña para el proxy.
6. Inicie Probar conexión a Internet. El teléfono le preguntará si el dispositivo es suyo: pulse **Sí, permitir**. Vuelva a probar la conexión a Internet en PlayStation.

## Desde un ordenador

1. Abra Proxy Workbench en el ordenador y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala con seguridad](../program/download-warnings.md#if-your-system-warns-about-a-download). Pulse **Conectar**.
2. Pulse **Teléfono y otros dispositivos**, después **Televisor y consola**, **Consola o televisor con ajustes de proxy** y **Mostrar dirección y puerto**.
3. Introduzca esa dirección y ese puerto en PS5 o PS4, en el mismo menú Servidor proxy.
4. Inicie la prueba de conexión a Internet en PlayStation. Pulse **Sí, permitir** en el ordenador y repita la prueba en la consola.

## Qué pasa por la VPN y cómo volver a la conexión habitual

- PlayStation Store, las aplicaciones de vídeo y las descargas de juegos pasan por la VPN.
- Los juegos en línea suelen usar UDP y evitar el proxy. Para eso necesita un router con [su propio servidor](i-have-a-key.es.md). Consulte [un televisor, una consola o un router](tv-console-router.es.md).
- El permiso en el teléfono solo dura durante la sesión actual. Si se interrumpe la VPN o el Wi-Fi, el uso compartido se detiene automáticamente.
- Cuando se detenga el uso compartido o se apague el ordenador, PlayStation se quedará sin internet. Cambie Servidor proxy a No usar en el mismo menú de red.

## Si no funciona

- **El teléfono o el ordenador no preguntan nada.** La consola debe estar en la misma red doméstica. Una red de invitados mantiene separados los dispositivos. Si el ordenador pregunta por conexiones entrantes, permítalas.
- **Funcionaba y dejó de hacerlo.** El router puede haber asignado otra dirección al teléfono o al ordenador, o puede haberse detenido el uso compartido del teléfono. Compruebe la dirección y vuelva a introducirla.
- **La tienda abre, pero los juegos en línea no.** El tráfico de los juegos por UDP evita el proxy. Para jugar en línea necesita un router.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
