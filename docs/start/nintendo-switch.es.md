---
layout: guide
lang: es
title: "Nintendo Switch y Switch 2 a través de una VPN"
description: "Introduzca la dirección y el puerto de un teléfono Android o un ordenador en los ajustes de red de Switch."
entrance: open
order: 18.2
---

# Nintendo Switch y Switch 2 a través de una VPN

[English](nintendo-switch.md)

No puede instalar una aplicación VPN en Nintendo Switch o Switch 2, pero los ajustes de red incluyen un proxy manual. Use un teléfono Android o un ordenador conectado a la misma red.

**El botón que necesita: Compartir la VPN con un televisor** (Android)

## Desde un teléfono Android

1. Conecte **Workbench VPN** en el teléfono a través de un servidor. No se puede compartir en el modo directo sin servidor. Cómo instalar la aplicación: [Android](phone-android.es.md).
2. Abra **Más → Compartir la VPN con un televisor** y pulse **Compartir**. La pantalla mostrará una dirección y un puerto.
3. Conecte Switch o Switch 2 a la misma red Wi-Fi, al punto de acceso del teléfono o al mismo router mediante un cable LAN.
4. Abra los ajustes del proxy: Menú HOME → Configuración de la consola → Internet → Configuración de internet. Seleccione su red guardada, elija Cambiar los ajustes y active Ajustes del proxy. Si el nombre de una opción cambia ligeramente tras una actualización de Switch o Switch 2, abra los ajustes de la red guardada y busque Proxy.
5. Introduzca la dirección del teléfono en Servidor y el puerto en Puerto. Deje Autenticación automática desactivada. Seleccione Guardar y después **Aceptar**.
6. Conéctese a la red o inicie la prueba de conexión. El teléfono le preguntará si el dispositivo es suyo: pulse **Sí, permitir**. Vuelva a probar la conexión en la consola.

## Desde un ordenador

1. Abra Proxy Workbench en el ordenador y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala con seguridad](../program/download-warnings.md#if-your-system-warns-about-a-download). Pulse **Conectar**.
2. Pulse **Teléfono y otros dispositivos**, después **Televisor y consola**, **Consola o televisor con ajustes de proxy** y **Mostrar dirección y puerto**.
3. Introduzca esa dirección y ese puerto en Switch o Switch 2, en Ajustes del proxy, y guarde los cambios.
4. Inicie la prueba de conexión en la consola. Pulse **Sí, permitir** en el ordenador y repita la prueba.

## Qué pasa por la VPN y cómo volver a la conexión habitual

- Nintendo eShop, las actualizaciones, las descargas y los vídeos pasan por la VPN.
- Los juegos en línea suelen usar UDP y evitar el proxy. Para eso necesita un router con [su propio servidor](i-have-a-key.es.md). Consulte [un televisor, una consola o un router](tv-console-router.es.md).
- El permiso en el teléfono solo dura durante la sesión actual. Si se interrumpe la VPN o el Wi-Fi, el uso compartido se detiene automáticamente.
- Cuando se detenga el uso compartido o se apague el ordenador, la consola se quedará sin internet. Desactive Ajustes del proxy y guarde los cambios.

## Si no funciona

- **El teléfono o el ordenador no preguntan nada.** La consola debe estar en la misma red doméstica. Una red de invitados mantiene separados los dispositivos. Si el ordenador pregunta por conexiones entrantes, permítalas.
- **Funcionaba y dejó de hacerlo.** El router puede haber asignado otra dirección al teléfono o al ordenador, o puede haberse detenido el uso compartido del teléfono. Compruebe la dirección y vuelva a introducirla.
- **eShop abre, pero los juegos en línea no.** El tráfico de los juegos por UDP evita el proxy. Para jugar en línea necesita un router.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
