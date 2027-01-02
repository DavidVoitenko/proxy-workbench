---
layout: guide
lang: es
title: "Un proxy gratis para Telegram que funciona"
description: "Abra en Telegram un proxy SOCKS5 o MTProto comprobado, use un puente local en el ordenador o conéctese a una VPN."
entrance: open
order: 7.5
---

# Un proxy gratis para Telegram que funciona

[English](free-telegram-proxy.md)

## Cómo abrir un proxy en Telegram

1. Vaya a [Proxies gratis para Telegram](https://proxyworkbench.com/telegram-proxy.es.html). Fíjese en la hora de comprobación de la lista.
2. Pulse **Abrir en Telegram** y confirme con **Conectar proxy** en la aplicación. Si la aplicación no se abre, pruebe **Abrir mediante t.me**.
3. Para guardar proxies de reserva, elija **Añadir de uno en uno**. Cada pulsación abre uno de los tres proxies más rápidos disponibles. Confírmelo en Telegram y vuelva a la página para añadir el siguiente. Solo hay un proxy activo a la vez.

El propietario del proxy puede ver su dirección IP y cuándo se conecta. Telegram cifra sus mensajes, por lo que el propietario no puede leerlos. No comparta nunca su código de inicio de sesión.

Si un proxy MTProto promociona un canal, lo verá en su lista de chats. El comprobador no puede detectarlo antes de iniciar sesión. Puede cambiar de proxy o desactivarlo.

## Si dejan de llegar mensajes

Elija una dirección de reserva guardada en los ajustes de proxy de Telegram. También puede volver a la página, pulsar **Siguiente**, abrir la nueva dirección y volver a confirmar. Si ningún proxy responde, actualice la página para ver si hay una lista más reciente o pruebe el puente local que se explica más abajo.

## Cómo desactivar o eliminar un proxy

En el móvil, vaya a **Ajustes → Datos y almacenamiento → Ajustes de proxy**. En Telegram Desktop, vaya a **Ajustes → Avanzados → Tipo de conexión**.

Desactive la opción **Usar proxy** o elija **Desactivar proxy**. Para quitar una dirección guardada, abra su menú y elija **Eliminar**. Los ajustes de las demás aplicaciones no cambian.

## Cómo comprobamos la lista

El programa de comprobación que se ejecuta en GitHub envía dos veces la solicitud inicial de Telegram a través de cada proxy SOCKS5 o MTProto, con un intervalo mínimo de 10 segundos. La página muestra hasta 20 direcciones y el mayor de los dos tiempos de respuesta de cada una. En su red los resultados pueden variar. La prueba termina antes de iniciar sesión y no comprueba las llamadas ni verifica la identidad del servidor.

Las listas públicas proceden de [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) y [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)).

## Puente local en un ordenador (sin servidor de terceros)

Es la mejor opción para enviar mensajes desde el ordenador sin que el tráfico pase por servidores de desconocidos.

1. Abra Proxy Workbench y elija **Internet**.
2. Abra **Todas las opciones y ajustes → Opciones gratis: sin servidor, Telegram → Telegram**.
3. Pulse **Activar para Telegram** y después **Abrir en Telegram**.
4. En Telegram, pulse **Conectar proxy** (`127.0.0.1`). Deje Proxy Workbench abierto mientras chatea.

Consulte todos los pasos y cómo desactivar el puente en [Recupere el acceso a Telegram](telegram.es.md).

## Otras formas de encontrar proxies SOCKS5

Estas listas se basan en pruebas de acceso a páginas web. Aún hay que probar el proxy en Telegram.

- **En la página de servidores:** abra [servers.es.html](https://proxyworkbench.com/servers.es.html#links-proxies) y copie `proxies/socks5.txt`. Las comprobaciones de GitHub actualizan el archivo cada 3 horas. Si GitHub no se abre, use el enlace **espejo**. Pegue una dirección en los ajustes de proxy de Telegram.
- **En la aplicación de ordenador:** elija **Prueba → Más ajustes**, seleccione **Página web de Telegram** en **¿Para qué necesitas el proxy?** y pulse **Buscar**. Pulse **Copiar** para obtener una lista de direcciones que funcionan, o active **Pasarela** (`127.0.0.1:8899`) y pulse **Abrir en Telegram Desktop**. Vea [Encuentre proxies gratis](find-free-proxies.es.md) y [Una sola dirección para mi programa](one-address.es.md).
- **En un teléfono Android:** en **Workbench VPN**, abra **Más → Proxies gratis → Buscar proxies**, filtre por **SOCKS5**, copie una dirección y péguela en los ajustes de proxy de Telegram.

## Qué conviene saber sobre los proxies gratis para Telegram

- **Llamadas de voz y vídeo:** la opción **Página web de Telegram** solo comprueba el acceso a la página pública. No comprueba las llamadas. La mayoría de los proxies SOCKS5 gratis y la pasarela local no admiten tráfico UDP. Para llamadas, conéctese con un botón y active [**Todo el ordenador**](whole-computer.es.md) (o use **Workbench VPN** en Android con un servidor que admita UDP).
- **Vida corta:** los proxies gratis dejan de funcionar rápido. Vuelva a comprobarlos justo antes de usarlos.
- **Seguridad:** los proxies gratis están en manos de desconocidos. Proxy Workbench nunca le pide su código de inicio de sesión ni su contraseña de Telegram ([preguntas frecuentes de Telegram](https://telegram.org/faq)). Telegram cifra sus mensajes por sí mismo, como siempre.
- **Sus propios proxies:** si tiene su propia lista SOCKS5 o MTProto, vea [Transferir ajustes personales de SOCKS5 y MTProto](../gateway/telegram-profile.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
