---
layout: guide
lang: es
title: "Conecte un iPhone: tres maneras"
description: "Con su propio servidor, con servidores gratuitos desde el ordenador o sin aplicación, usando la misma red Wi-Fi."
entrance: open
order: 3
---

# Conecte un iPhone: tres maneras

[English](phone-iphone.md)

No tenemos una aplicación propia para iPhone. El ordenador lo prepara todo y el iPhone escanea un código. El ordenador y el teléfono deben estar conectados a la misma red Wi-Fi.

**Primero, en el ordenador:** abra Proxy Workbench, elija **Internet abierto**, pulse **Conectar un teléfono** y después **iPhone**. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download).

| | Qué necesita | Funciona fuera de casa |
| --- | --- | --- |
| [1. Con mi propio servidor](#1-con-mi-propio-servidor) | Un enlace de un servicio VPN, un conocido o su propio servidor | Sí |
| [2. Sin mi propio servidor](#2-sin-mi-propio-servidor) | Nada | Sí, mientras sigan activos los servidores que encontró |
| [3. Sin aplicaciones, con esta red Wi-Fi](#3-sin-aplicaciones-con-esta-red-wi-fi) | Un ordenador que permanezca encendido | No |

## 1. Con mi propio servidor

1. En el ordenador, [añada el enlace](i-have-a-key.es.md) y elija **Con mi propio servidor**. Aparecerá un código.
2. Apunte la cámara del iPhone al código y abra la página.
3. Escriba el número que muestra el ordenador y pulse **Recibir**.
4. Pulse **Instalar** y descargue la aplicación desde App Store.
5. Vuelva a la página y pulse **Añadir a** junto al nombre de la aplicación.
6. En esa aplicación, active la conexión. El iPhone le preguntará si permite configurar una VPN. Pulse **Permitir**.
7. Abra el sitio que antes no se abría.

<img src="../assets/screenshots/open/phone-qr.webp" alt="El ordenador muestra un código para el iPhone y un número que debe escribir" width="440">

Después, el teléfono funcionará sin el ordenador. El código permite acceder a su servidor; no se lo enseñe a desconocidos.

## 2. Sin mi propio servidor

1. En el ordenador, elija **Sin mi propio servidor**.
2. Pulse **Buscar servidores y mostrar el código**. El ordenador busca servidores gratuitos y los comprueba.
3. En el iPhone, siga los pasos 2 a 7 de arriba.

La lista del teléfono se actualiza mientras el ordenador está encendido y ambos están conectados a la misma red Wi-Fi. Fuera de casa, el teléfono conserva la última lista, pero los servidores gratuitos dejan de funcionar pronto.

Estos servidores los usan desconocidos, que pueden ver qué sitios abre. No escriba contraseñas ni entre en su banco a través de ellos.

## 3. Sin aplicaciones, con esta red Wi-Fi

1. En el ordenador, pulse **Conectar** y espere a que aparezca **Conectado. Ya puedes abrir sitios**.
2. Elija **Sin aplicaciones, con esta red Wi-Fi**. Aparecerá un código.
3. Escanéelo con el iPhone y pulse **Copiar dirección** en la página.
4. En el iPhone, abra **Ajustes → Wi-Fi** y pulse la «i» junto a su red.
5. Abajo del todo, abra **Configurar proxy**, elija **Automático**, pegue la dirección en **URL** y pulse **Guardar**.
6. Vuelva a la página y pulse **Comprobar**.

Funciona con Safari y la mayoría de las aplicaciones. Las llamadas, los juegos, el correo y algunos servicios de mensajería no pasan por el ordenador. Telegram tiene su propio botón en la misma página. El código sirve para un teléfono y deja de funcionar al cabo de dos horas.

**Cuando termine,** elija **Desactivado** en el mismo sitio. Si el ordenador está apagado, los sitios tardarán mucho en abrirse o no se abrirán.

## Si no ha funcionado

- **La página no se abre en el teléfono.** Compruebe que el teléfono está en la misma red Wi-Fi. A menudo, una red para invitados separa los dispositivos.
- **La aplicación no está en la App Store de su país.** Pulse **Elegir otra aplicación** en el ordenador.
- **La aplicación le pide dinero enseguida.** Compare el nombre del desarrollador con el que aparece en la página: hay aplicaciones que se hacen pasar por otras. Algunas aplicaciones legítimas también son de pago; elija otra.
- **El teléfono está conectado, pero los sitios no se abren.** Vuelva a mostrar el código y envíe una lista actualizada, o use la tercera opción.
- **Su propio servidor no es compatible.** El ordenador se lo indicará y explicará el motivo. Elija otra aplicación o servidor.
- **No tiene ordenador.** Instale una de estas aplicaciones y pegue el enlace de su servicio VPN: Happ, Streisand, Karing, Hiddify o Shadowrocket.

Otras personas crean estas aplicaciones y este proyecto no las controla. No hemos podido probar ninguna de las tres opciones en un iPhone real.
