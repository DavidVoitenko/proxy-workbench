---
layout: guide
lang: es
title: "Conéctese a través de su propio proxy"
description: "Pegue lo que le envió el vendedor. La aplicación comprueba el proxy en sus sitios y se conecta."
entrance: open
order: 4
---

# Conéctese a través de su propio proxy

[English](own-proxy.md)

Ha comprado un proxy o se lo han dado en el trabajo. No tiene que cambiar el mensaje del vendedor: la aplicación entiende una línea, una tabla, un correo con «Usuario: … Contraseña: …» o un enlace de Telegram.

**El botón que necesita: Añadir y conectar**

## En un ordenador

1. Copie todo lo que le envió el vendedor.
2. Abra Proxy Workbench y, a la izquierda, elija **Internet abierto**. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download).
3. Pulse **Mi propio servidor o proxy** y pegue el texto.
4. Pulse **Añadir y conectar**. La aplicación identifica el tipo de proxy, comprueba si puede abrir sitios a través de él y se conecta.
5. Cuando aparezca **Conectado. Ya puedes abrir sitios**, mire el país. La aplicación le avisará si no es el que prometió el vendedor.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Proxy pegado después de la comprobación, con el país y el tiempo de respuesta" width="440">

## En un teléfono

- **Android:** en [Workbench VPN](phone-android.es.md), pulse **Más ajustes**, luego **Mi propio servidor** y **¿Tiene un proxy?**.
- **iPhone:** añada el proxy en el ordenador y después [páselo con un código](phone-iphone.es.md#1-con-mi-propio-servidor).

## Una dirección o varias

- **Varios proxies.** Péguelos todos, uno por línea. La aplicación usa el más rápido y pasa al siguiente si uno falla.
- **Siempre la misma dirección.** Elija un proxy en **Todas las opciones y ajustes → Elegir o comprobar mis claves**. La aplicación seguirá usando ese.
- **Una dirección nueva en cada conexión.** Es para programas, no para el navegador: [Una dirección para mi programa](one-address.es.md).
- **Comprobar una lista larga en su sitio.** Consulte [Comprobar mi propia lista](check-my-list.es.md).

**Tenga en cuenta.** El vendedor puede ver qué sitios abre. Un proxy normal tampoco oculta esa información a su red.

## Si no ha funcionado

- **«Usuario o contraseña incorrectos».** Vuelva a copiarlos. Algunos vendedores solo permiten el acceso desde una dirección que usted indique en su cuenta.
- **El proxy no responde.** Compruebe en su cuenta que está pagado y activado.
- **La aplicación pregunta qué tipo de proxy tiene.** Busque HTTP, HTTPS o SOCKS5 en el mensaje del vendedor y elija esa opción.
- **SOCKS4.** La VPN no puede usar este tipo antiguo. Pida al vendedor uno SOCKS5.
- **Un sitio rechaza la dirección.** Muchas personas usan el mismo proxy. Pida otra dirección.
