---
layout: guide
lang: es
title: "Xbox a través de una VPN: punto de acceso, cable o router"
description: "Xbox no tiene ajustes de proxy. Puede usar un punto de acceso de Windows, un cable desde el ordenador o un router."
entrance: open
order: 19
---

# Xbox a través de una VPN: punto de acceso, cable o router

[English](xbox.md)

Xbox Series X|S y Xbox One no tienen ajustes de proxy en el menú de red. En Configuración → General → Configuración de red → Configuración avanzada solo aparecen IP, DNS, dirección MAC alternativa, puerto alternativo y etiquetas QoS. No se puede introducir una dirección y un puerto desde un teléfono o un ordenador. Use un ordenador Windows con la VPN activada para todo el ordenador o un router.

**Qué necesita:** una Xbox Series X|S o Xbox One y una de estas opciones: un ordenador Windows con Proxy Workbench o un router con su propio servidor.

**El botón que necesita: Todo el ordenador**

## Punto de acceso móvil en un ordenador Windows

1. Abra Proxy Workbench en Windows y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala con seguridad](../program/download-warnings.md#if-your-system-warns-about-a-download). Pulse **Conectar**.
2. Abra **Todas las opciones y ajustes** y active **Todo el ordenador**. Pulse **Sí** cuando Windows le pida permiso y espere a que aparezca **Todos los navegadores y apps**. Consulte [cómo elegir qué pasa por la VPN](whole-computer.es.md).
3. En Windows, abra Configuración → Red e Internet → Zona con cobertura inalámbrica móvil. Elija la conexión a Internet que quiere compartir, seleccione Wi-Fi, apunte el nombre de la red y la contraseña y active la zona con cobertura inalámbrica móvil.
4. En Xbox, pulse el botón Xbox, abra Perfil y sistema → Configuración → General → Configuración de red y conéctese a esa red Wi-Fi de Windows.

En algunas versiones de Windows, la zona con cobertura inalámbrica móvil comparte directamente el adaptador Wi-Fi o Ethernet físico en lugar del túnel VPN. Compruebe si la tienda o las aplicaciones de Xbox detectan el país de la VPN. Si Xbox sigue mostrando su dirección o región habitual, use el método del cable Ethernet o un router que se indican más abajo.

## Cable Ethernet desde un ordenador Windows

1. Conecte Xbox al ordenador Windows con un cable Ethernet. Mantenga activado **Todo el ordenador** en Proxy Workbench.
2. En Windows, pulse Win+R, escriba `ncpa.cpl` y pulse Enter. Abra Propiedades del adaptador de red VPN activo, vaya a la pestaña Uso compartido, permita que otros usuarios de la red se conecten a Internet a través de este ordenador y elija el adaptador Ethernet conectado a Xbox.
3. En Xbox, abra Perfil y sistema → Configuración → General → Configuración de red → Configuración avanzada. Deje Configuración de IP y Configuración de DNS en Automático.

## Un router

Es la opción más fiable para Xbox y permite dejar apagado el ordenador. Necesita [su propio servidor](i-have-a-key.es.md). En Proxy Workbench, abra **Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router** → **Router** y guarde un archivo para WireGuard u OpenClash. Consulte [un televisor, una consola o un router](tv-console-router.es.md) y [la configuración del router](../phone/other-devices.md#router).

Si tiene un ordenador Linux siempre encendido conectado al router por cable Ethernet con Docker, también puede usar [VPN para toda la casa](home-gateway.es.md): apunte la IP, la puerta de enlace y el DNS de Xbox a ese contenedor sin cambiar el router. Para juegos en línea y chat de voz por UDP, su propio servidor sigue siendo mejor que uno gratuito.

## Xbox Cloud Gaming

Según los [requisitos de Microsoft](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming), el juego en la nube necesita al menos 20 Mbps de velocidad de descarga (hasta 18 Mbps para 1080p y hasta 30 Mbps para 1440p), baja latencia y poca pérdida de paquetes por Ethernet o Wi-Fi de 5 GHz. En un ordenador compruebe [Velocidad y dirección](check-connection.es.md); en Android abra **Más → Juegos y llamadas** y **Más → Velocidad y dirección** ([Android](phone-android.es.md)). Los servidores gratuitos rara vez mantienen una transmisión estable; use [su propio servidor](i-have-a-key.es.md).

## Cómo comprobar que funciona

Ejecute Probar conexión de red en Configuración de red de Xbox y abra la tienda o una aplicación de vídeo. Si la tienda o el servicio detecta el país de la VPN y no su dirección habitual, el tráfico pasa por la VPN.

## Qué pasa por la VPN y cómo volver a la conexión habitual

- Cuando el túnel de Windows o el router lleva el tráfico de Xbox, la tienda, las aplicaciones de vídeo y las descargas pasan por la VPN.
- Los juegos en línea y el chat de grupo usan UDP. En servidores gratuitos, UDP puede ir lento o dar un NAT estricto. Para jugar en línea con UDP, la opción más fiable es un router con su propio servidor.
- Xbox no tiene ajustes de proxy que deba desactivar. Al terminar, desactive la zona con cobertura inalámbrica móvil o el uso compartido de la conexión a Internet en Windows y vuelva a conectar Xbox a la red Wi-Fi o al router de casa.

## Si no funciona

- **Xbox sigue mostrando su dirección habitual.** Es posible que la zona con cobertura inalámbrica móvil de Windows haya evitado el adaptador VPN. Comparta la conexión por cable Ethernet desde el adaptador VPN o use un router.
- **Los juegos en línea o el chat de voz no funcionan.** A menudo se debe a UDP o al NAT de un servidor gratuito. Pruebe otro servidor o use su propio servidor en un router.
- **No hay internet después de desconectar el cable.** Vuelva a conectar Xbox a la red Wi-Fi de casa y compruebe que Configuración de IP y Configuración de DNS estén en Automático.

¿No funciona algo? Pregunte a una IA o [escriba al proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
