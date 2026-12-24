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

Ha comprado un proxy y quiere que el ordenador o el teléfono se conecte a internet a través de él, como con una VPN. No tiene que reescribir nada: la aplicación entiende una línea, una tabla, un correo con «Usuario: … Contraseña: …» y un enlace de Telegram.

**El botón que necesita: Compruebe y conecte**

## En un ordenador

1. Copie todo lo que le envió el vendedor.
2. Abra Proxy Workbench y, a la izquierda, elija **Internet**. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Pulse **Tengo mi propio proxy** y pegue lo que ha copiado en el campo.
4. Pulse **Compruebe y conecte**. La aplicación identifica el tipo de proxy, comprueba si puede abrir sitios a través de él y se conecta.
5. Cuando aparezca **Está conectado**, mire el país. Si el mensaje del vendedor indicaba un país y los sitios ven otro, la aplicación se lo indicará.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="El mensaje del vendedor en el campo y, debajo, el botón Compruebe y conecte" width="440">

## En un teléfono

- **Android:** en [Workbench VPN](phone-android.es.md), pulse **Más**, luego **Mi servidor o proxy**. Pegue la línea y pulse **Compruebe y conecte**.
- **iPhone:** añada el proxy en el ordenador y después [páselo con un código](phone-iphone.es.md#3-con-mi-propio-proxy).

## Una dirección o varias

- **Varios proxies.** Péguelos todos, uno por línea. La aplicación usa el más rápido y pasa al siguiente si uno falla. Si no responde ninguno de sus proxies, le preguntará antes de usar un servidor gratuito. Hasta que responda, no se abrirá ningún sitio.
- **Siempre la misma dirección.** Abra **Todas las opciones y ajustes → Para usuarios con experiencia → Mis servidores** y pulse **Usar** junto a un proxy. La aplicación seguirá usando ese.
- **Una dirección nueva en cada conexión.** Es para programas, no para el navegador: [Una dirección para mi programa](one-address.es.md).
- **Comprobar una lista larga en su sitio.** Consulte [Comprobar mi propia lista](check-my-list.es.md).

**Tenga en cuenta.** El vendedor puede ver qué sitios abre. Un proxy normal no cifra, así que su proveedor de internet y el dueño de la red Wi-Fi también los ven.

## Si no ha funcionado

- **«Usuario o contraseña incorrectos».** Vuelva a copiarlos. Algunos vendedores solo permiten el acceso desde una dirección de internet que haya introducido en la cuenta que tiene en su sitio web.
- **El proxy no responde.** Compruebe en su cuenta que está pagado y activado.
- **La aplicación pregunta qué tipo de proxy tiene.** Busque HTTP, HTTPS o SOCKS5 en el mensaje del vendedor y elija esa opción.
- **SOCKS4.** La VPN no puede usar este tipo antiguo. Pida al vendedor uno SOCKS5.
- **Un sitio rechaza la dirección.** Muchas personas usan el mismo proxy. Pida otra dirección.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
