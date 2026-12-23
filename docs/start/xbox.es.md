---
layout: guide
lang: es
title: "Xbox a través de una VPN: punto de acceso, cable o router"
description: "Xbox no tiene ajustes de proxy. Puede usar un punto de acceso de Windows, un cable desde el ordenador o un router."
entrance: open
order: 18.3
---

# Xbox a través de una VPN: punto de acceso, cable o router

[English](xbox.md)

Xbox Series X|S y Xbox One no tienen ajustes de proxy en el menú de red. No puede introducir una dirección y un puerto de un teléfono o un ordenador. Use un ordenador Windows con la VPN activada para todo el ordenador, o un router.

**El botón que necesita: Todo el ordenador**

## Punto de acceso móvil en un ordenador Windows

1. Abra Proxy Workbench en Windows y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala con seguridad](../program/download-warnings.md#if-your-system-warns-about-a-download). Pulse **Conectar**.
2. Abra **Todas las opciones y ajustes** y active **Todo el ordenador**. Cuando Windows le pida permiso, pulse **Sí** y espere a que aparezca **Todos los navegadores y aplicaciones**. Consulte [cómo elegir qué pasa por la VPN](whole-computer.es.md).
3. En Windows, abra Configuración → Red e Internet → Zona con cobertura inalámbrica móvil. Elija la conexión a Internet que quiere compartir, seleccione Wi-Fi, apunte el nombre de la red y la contraseña y active la zona con cobertura inalámbrica móvil.
4. En Xbox, pulse el botón Xbox, abra Perfil y sistema → Configuración → General → Configuración de red y conéctese a la red Wi-Fi de Windows.

En algunas versiones de Windows, la zona con cobertura inalámbrica móvil comparte directamente el adaptador Wi-Fi o Ethernet físico y no usa el túnel VPN. Si Xbox sigue mostrando su dirección o región habitual, use el método del cable Ethernet o un router.

## Cable Ethernet desde un ordenador Windows

1. Conecte Xbox al ordenador Windows con un cable Ethernet. Mantenga activado **Todo el ordenador** en Proxy Workbench.
2. En Windows, pulse Win+R, escriba `ncpa.cpl` y pulse Enter. Abra las Propiedades del adaptador de red VPN activo, vaya a la pestaña Uso compartido, permita que otros usuarios de la red se conecten a través de la conexión a Internet de este ordenador y elija el adaptador Ethernet conectado a Xbox.
3. En Xbox, abra Perfil y sistema → Configuración → General → Configuración de red → Configuración avanzada. Deje Configuración de IP y Configuración de DNS en Automático.

## Un router

Es la opción más fiable para Xbox y el ordenador puede estar apagado. Necesita [su propio servidor](i-have-a-key.es.md). En Proxy Workbench, abra **Teléfono y otros dispositivos** → **Router** y guarde un archivo para WireGuard u OpenClash. Consulte [un televisor, una consola o un router](tv-console-router.es.md) y [la configuración del router](../phone/other-devices.md#router).

## Qué pasa por la VPN y cómo volver a la conexión habitual

- Cuando el túnel de Windows o el router lleva el tráfico de Xbox, la tienda, las aplicaciones de vídeo y las descargas pasan por la VPN.
- Los juegos en línea y el chat de grupo usan UDP. En servidores gratuitos, UDP puede ir lento o producir un NAT estricto. Para jugar en línea con UDP, la opción más fiable es un router con su propio servidor.
- Xbox no tiene ajustes de proxy que deba desactivar. Al terminar, desactive la zona con cobertura inalámbrica móvil o el uso compartido de la conexión a Internet en Windows y vuelva a conectar Xbox a la red Wi-Fi doméstica o al router habitual.

## Si no funciona

- **Xbox sigue mostrando su dirección habitual.** Es posible que la zona con cobertura inalámbrica móvil de Windows haya evitado el adaptador VPN. Comparta la conexión por cable Ethernet desde el adaptador VPN o use un router.
- **Los juegos en línea o el chat de voz no funcionan.** El problema puede deberse a UDP o al NAT de un servidor gratuito. Pruebe otro servidor o use su propio servidor en un router.
- **No hay internet después de desconectar el cable.** Vuelva a conectar Xbox a la red Wi-Fi doméstica y compruebe que Configuración de IP y Configuración de DNS estén en Automático.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
