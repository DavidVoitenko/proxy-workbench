---
layout: guide
lang: es
title: "Signal: mensajes, llamadas y proxy TLS"
description: "Conecte Signal a través de una VPN, abra un enlace de proxy o inicie su propio proxy TLS de Signal en Linux."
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

## Ejecute su propio proxy de Signal

1. Necesita Docker en Linux, un dominio que apunte al servidor y un certificado ya existente para ese nombre en `/etc/letsencrypt/live/`. Use una dirección con el puerto TCP 443 libre. Cualquiera que pueda conectarse a ese puerto podrá usar el proxy para Signal.
2. Sustituya ambos ejemplos por la dirección IPv4 y el dominio de su servidor. Ejecute esto en la terminal del servidor.

   ```sh
   proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --confirm
   ```

3. Revise el plan y escriba `yes` para empezar. Sin `--confirm` solo verá el plan. Escanee el código QR o abra en su teléfono el enlace que aparece en pantalla. Confírmelo en Signal. Comparta el enlace en privado.
4. Para terminar, desactive el proxy en Signal y ejecute el comando mostrado añadiendo `--stop`. Consulte la [guía del servidor](../gateway/whatsapp-proxy.md) para renovar el certificado y el [proyecto oficial de Signal](https://github.com/signalapp/Signal-TLS-Proxy) para ver sus propios pasos de instalación.

## En un teléfono Android

1. Abra [Workbench VPN](phone-android.es.md), pulse **Para qué: todo** y elija **Llamadas**.
2. Pulse **Conectar** y revise **Más** → **Juegos y llamadas** si la calidad de la voz es inestable.

Signal cifra los mensajes y las llamadas de extremo a extremo, por lo que un servidor proxy o VPN no lee el contenido de los mensajes, aunque un proxy sí ve su dirección IP. Las llamadas de Signal necesitan TCP 443 y funcionan mejor cuando se permite UDP (incluidos los puertos 3478 y 10000 para llamadas grupales) ([Soporte de Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Si no ha funcionado

- Los mensajes funcionan, pero las llamadas fallan. Es posible que el servidor bloquee UDP. Pulse **Otro servidor** en un ordenador o use **Juegos y llamadas** en Android.
- Signal Desktop sigue sin conexión. Compruebe que **Todo el ordenador** esté activado.
- Un enlace de proxy TLS no se conecta. Consulte con la persona que lo administra o cambie a la VPN.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
