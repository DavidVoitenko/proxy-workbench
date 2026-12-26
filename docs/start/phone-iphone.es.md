---
layout: guide
lang: es
title: "Conecte un iPhone: tres maneras"
description: "Con servidores gratuitos del ordenador, sin aplicación por la misma Wi-Fi o con su propio proxy."
entrance: open
order: 3
---

# Conecte un iPhone: tres maneras

[English](phone-iphone.md)

Así se abren los sitios bloqueados en un iPhone. No tenemos una aplicación propia para iPhone: el ordenador lo prepara todo y el iPhone escanea un código. Ambos deben estar conectados a la misma red Wi-Fi.

¿No tiene ordenador? [Configure una VPN gratis en un iPhone sin ordenador](iphone-without-computer.es.md). ¿No sabe qué opción le sirve? [Responda a tres preguntas breves](iphone.es.md).

**Primero, en el ordenador:** abra Proxy Workbench, elija **Internet**, pulse **Todas las opciones y ajustes** y después **Conectar un teléfono, televisor, consola o router** y **iPhone**. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Qué necesita | Funciona fuera de casa |
| --- | --- | --- |
| [1. Con servidores gratuitos](#1-con-servidores-gratuitos) | Nada propio | Sí, mientras sigan activos los servidores disponibles |
| [2. Sin aplicaciones, con esta red Wi-Fi](#2-sin-aplicaciones-con-esta-red-wi-fi) | Un ordenador que permanezca encendido | No |
| [3. Con mi propio proxy](#3-con-mi-propio-proxy) | Un proxy que haya comprado | Sí |

## 1. Con servidores gratuitos

1. En el ordenador, elija **Con servidores gratuitos** y pulse **Buscar servidores y mostrar el código**. El ordenador busca servidores gratuitos, los comprueba y muestra un código.
2. Apunte la cámara del iPhone al código y abra la página. Safari le avisará de que la conexión no es privada. Es normal, porque la página está en su ordenador: pulse **Mostrar detalles** y después **visitar este sitio web**.
3. La página se rellena sola. Si le pide un código, escriba el que muestra el ordenador y pulse **Recibir**.
4. Pulse **Instalar**, junto al nombre de la aplicación, y descárguela del App Store.
5. Vuelva a la página y pulse **Añadir a**, junto al mismo nombre.
6. En esa aplicación, active la conexión. El iPhone le preguntará si permite configurar una VPN; pulse **Permitir**.
7. Abra el sitio que antes no se abría.

<img src="../assets/screenshots/open/phone-qr.webp" alt="El ordenador muestra un código para el iPhone" width="440">

La lista del teléfono se actualiza mientras el ordenador está encendido y ambos siguen conectados a la misma red Wi-Fi. Fuera de casa, el teléfono conserva la última lista, pero los servidores gratuitos dejan de funcionar pronto.

Los servidores son de desconocidos, que pueden ver qué sitios abre. No escriba contraseñas ni entre en su banco a través de ellos.

## 2. Sin aplicaciones, con esta red Wi-Fi

1. En el ordenador, pulse **Conectar** y espere a que aparezca **Está conectado**.
2. Elija **Sin aplicaciones, por esta Wi-Fi**. Aparecerá un código.
3. Escanéelo con el iPhone y pulse **Copiar la dirección** en la página.
4. En el iPhone, abra **Ajustes → Wi-Fi** y pulse la «i» junto a su red.
5. Abajo del todo, abra **Configurar proxy**, elija **Automático**, pegue la dirección en **URL** y pulse **Guardar**.
6. Vuelva a la página y pulse **Comprobar**.

Funciona con Safari y la mayoría de las aplicaciones. Las llamadas, los juegos, el correo y algunos servicios de mensajería no pasan por el ordenador. Telegram tiene su propio botón en la misma página. Funciona hasta que desactive la conexión compartida en el ordenador, en un máximo de ocho dispositivos a la vez: pulse **Otro teléfono** para añadir el siguiente. Si el ordenador está apagado o lleva sin conexión aproximadamente un minuto y medio, el iPhone no se lo avisa: se conecta directamente a internet y los sitios ven su dirección real. Cuando vuelva la conexión, la misma dirección volverá a funcionar. Solo necesita un código nuevo y una dirección nueva si el router le ha dado otra dirección al ordenador.

**Cuando termine,** elija **Desactivada** en el mismo sitio. De lo contrario, cuando el ordenador esté apagado, los sitios tardarán mucho en abrirse, no se abrirán o se abrirán directamente y verán su dirección real.

## 3. Con mi propio proxy

1. En el ordenador, [añada su proxy](own-proxy.es.md) y conéctese.
2. Pulse **Todas las opciones y ajustes** y después **Conectar un teléfono, televisor, consola o router**, **iPhone** y **Con mi servidor**. Aparecerá un código.
3. En el iPhone, siga los pasos 2 a 7 de la primera opción.

Después, el teléfono funcionará sin el ordenador. El código da acceso a su proxy; no se lo enseñe a desconocidos. También puede pasar al teléfono un enlace de [su propio servidor](i-have-a-key.es.md) de la misma manera.

## Si no ha funcionado

- **La página no se abre en el teléfono.** Compruebe que está conectado a la misma red Wi-Fi. A menudo, una red para invitados separa los dispositivos.
- **El App Store no tiene la aplicación.** La selección depende del país de su cuenta. Pulse **Elegir otra aplicación** en el ordenador.
- **La aplicación le pide dinero enseguida.** Compare el nombre del desarrollador con el de la página: algunas se hacen pasar por otras. Otras aplicaciones legítimas también son de pago; elija otra.
- **El teléfono está conectado, pero los sitios no se abren.** Muestre el código de nuevo y pase una lista actualizada, o use la segunda opción.
- **Su propio proxy no es compatible.** El ordenador se lo indicará y explicará el motivo. Pulse **Elegir otra aplicación**.
- **No tiene ordenador.** Use la [guía para configurar una VPN gratis sin ordenador](iphone-without-computer.es.md). Para la tercera opción con su propio proxy, le basta con usar una vez el ordenador de alguien cercano.

Otras personas crean estas aplicaciones y este proyecto no las controla.

Vea también: [DNS cifrado en un archivo y proxy en Wi-Fi](iphone-dns-proxy.es.md) · [cinco aplicaciones gratuitas sin ordenador](iphone-apps.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
