---
layout: guide
lang: es
title: "Wi-Fi de hotel, cafetería o aeropuerto"
description: "Complete primero la página de inicio de sesión del Wi-Fi y deje que Proxy Workbench se conecte solo."
entrance: open
order: 36
---

# Wi-Fi de hotel, cafetería o aeropuerto

[English](hotel-wifi.md)

El Wi-Fi de un hotel, cafetería o aeropuerto pide iniciar sesión en su propia página, y una VPN puede bloquear esa página o quedarse parada al conectar.

1. Conéctese al Wi-Fi del hotel o la cafetería y abra Proxy Workbench. En el ordenador, vaya a **Internet → Conectar**; en Android, pulse **Conectar**.
2. Cuando la aplicación avise de que la red pide iniciar sesión primero: en el ordenador, abra cualquier sitio normal en el navegador para que aparezca la página de inicio de sesión del Wi-Fi. En Android, pulse **Abrir página de inicio de sesión** (o **Inicie sesión**): solo esa página pasará fuera de la VPN mientras sus demás aplicaciones siguen protegidas.
3. Complete el inicio de sesión (número de habitación, código de acceso o botón de aceptar) y cierre la página.
4. Espere unos segundos. En el ordenador, la búsqueda se reanuda sola (la aplicación vigila hasta 30 minutos). En Android, la búsqueda empieza sola tras iniciar sesión.
5. Para futuros viajes en un ordenador, abra **Todas las opciones y ajustes → Elija qué sitios pasan por la conexión → Redes desconocidas**, marque su Wi-Fi de casa con **Esta red es mía** y active **Activar la VPN en las redes que no he marcado como mías**. Los primeros segundos en una red nueva siguen saliendo sin la VPN.

Si ha activado **Ocultar siempre mi dirección**, la protección **Doble** o Tor, internet permanece cerrado hasta que se conecte. Pulse primero **Desconectar**, inicie sesión en la página del Wi-Fi y después vuelva a pulsar **Conectar** ([Todo sobre la conexión](../vpn/connection-control.md)).

En redes Wi-Fi públicas, no introduzca nunca contraseñas ni abra su banco a través de servidores gratuitos de desconocidos ([¿Es seguro?](is-it-safe.es.md)).

## Si no ha funcionado

- **La página de inicio de sesión no se abre.** Pulse **Desconectar**, abra un sitio normal en el navegador para que salga la pantalla de acceso, inicie sesión y vuelva a pulsar **Conectar**.
- **Sigue sin haber conexión tras iniciar sesión.** Espere un momento y pulse **Volver a intentarlo**, o compruebe si el Wi-Fi del hotel bloquea los puertos VPN ([Conectado, pero no se abre nada](connected-but-nothing-opens.es.md)).
- **La aplicación no pide reanudar.** Mantenga Proxy Workbench abierto mientras inicia sesión. Si sigue sin reanudarse, pulse **Conectar** manualmente.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
