---
layout: guide
lang: es
title: "Use su propio servidor o proxy"
description: "Pegue el enlace de su servicio VPN, de un conocido o de su propio servidor y conéctese."
entrance: expert
order: 30
---

# Use su propio servidor o proxy

[English](i-have-a-key.md)

No es obligatorio: la aplicación busca servidores gratuitos sin necesidad de que tenga uno. Un servidor propio suele ser más estable y seguro, porque usted sabe quién lo administra.

Recibirá una línea de texto de un servicio VPN, de un conocido o de [su propio servidor](own-server.es.md). Empieza por `vless://`, `ss://`, `trojan://` o algo parecido. Algunas personas la llaman clave. Un enlace que empieza por `https://` puede incluir varios servidores.

**El botón que necesita: Añadir y conectar**

## Qué hacer

1. Copie la línea entera, desde la primera letra hasta la última.
2. Abra Proxy Workbench y, a la izquierda, elija **Internet abierto**. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download).
3. Pulse **Mi propio servidor o proxy**. Se abrirá un campo grande.
4. Pegue la línea. La aplicación le dirá qué ha reconocido.
5. Pulse **Añadir y conectar**. La primera vez, la aplicación también descargará un componente que falta, de unos 20 MB.
6. Cuando aparezca **Conectado. Ya puedes abrir sitios**, abra el sitio que antes no se abría.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Campo con un enlace pegado y el botón Añadir y conectar" width="440">

**Tenga en cuenta.** El dueño del servidor puede ver qué sitios abre. Use solo enlaces de personas y servicios de confianza. Este proyecto no vende nada. Nadie necesita un código SMS ni la contraseña del banco para darle un enlace: quien se los pida intenta estafarle.

## Varios servidores

- Puede pegar tantos como quiera. La aplicación usa el más rápido y pasa al siguiente si uno falla.
- Sus servidores propios siempre se prueban antes que los gratuitos.
- Si el vendedor lo indica, una VPN de pago muestra cuánto tráfico le queda y cuándo termina.
- ¿Quiere pasarlos a un teléfono? Consulte [Android](phone-android.es.md) y [iPhone](phone-iphone.es.md).

## Si no ha funcionado

- **La aplicación no reconoce la línea.** Falta una parte. Vuelva a copiarla.
- **Es un archivo o una imagen con un código cuadrado.** En un teléfono, use el botón de escanear. En un ordenador, pida el enlace en forma de texto.
- **Ningún servidor responde.** El servidor está apagado o bloqueado en su red. Pida otro enlace al vendedor o a su conocido.
- **El servidor le rechaza.** El enlace ha caducado o no está pagado. Pida uno nuevo.
- **Tiene un proxy con usuario y contraseña.** Consulte [Mi propio proxy](own-proxy.es.md).
