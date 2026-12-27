---
layout: guide
lang: es
title: "Signal: mensajes, llamadas y proxy TLS"
description: "Conecte los mensajes y llamadas de Signal a través de VPN o introduzca un enlace de proxy TLS de Signal."
entrance: open
order: 31
---

# Signal: mensajes, llamadas y proxy TLS

[English](signal.md)

Signal no envía mensajes o no logra conectar las llamadas de voz y vídeo en su red.

## Qué hacer

1. Pruebe primero la función integrada de Signal para eludir la censura (Ajustes de Signal → Privacidad → Avanzado → Eludir la censura / Censorship circumvention), si está disponible en su dispositivo.
2. En un ordenador, abra Proxy Workbench, elija **Internet**, pulse **Conectar** y active **Todo el ordenador** ([Elija qué pasa por la VPN](whole-computer.es.md)) para que Signal Desktop y el tráfico UDP de las llamadas pasen por la VPN.
3. En su teléfono, abra un enlace de proxy de Signal (`https://signal.tube/#...`) de alguien de confianza y confírmelo en Signal ([Soporte de proxy de Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).
4. Para ejecutar su propio proxy TLS en un servidor, siga la guía oficial de [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy). Proxy Workbench no configura un proxy TLS de Signal automáticamente.

## En un teléfono Android

1. Abra [Workbench VPN](phone-android.es.md), toque **Para qué: todo** y elija **Llamadas**.
2. Toque **Conectar** y revise **Más** → **Juegos y llamadas** si la calidad de la voz es inestable.

Signal cifra los mensajes y las llamadas de extremo a extremo, por lo que un servidor proxy o VPN no lee el contenido de los mensajes, aunque un proxy sí ve su dirección IP. Las llamadas de Signal necesitan TCP 443 y funcionan mejor cuando se permite UDP (incluidos los puertos 3478 y 10000 para llamadas grupales) ([Soporte de Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Si no ha funcionado

- Los mensajes funcionan, pero las llamadas fallan. Es posible que el servidor bloquee UDP. Pulse **Otro servidor** en un ordenador o use **Juegos y llamadas** en Android.
- Signal Desktop sigue sin conexión. Compruebe que **Todo el ordenador** esté activado.
- Un enlace de proxy TLS no se conecta. Consulte con la persona que lo administra o cambie a la VPN.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
