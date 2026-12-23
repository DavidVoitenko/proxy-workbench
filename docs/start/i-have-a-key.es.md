---
layout: guide
lang: es
title: "Para usuarios con experiencia: conecte su propio servidor"
description: "Pegue el enlace de su servidor, VLESS, Shadowsocks, Trojan y otros, y conéctese."
entrance: expert
order: 30
---

# Para usuarios con experiencia: conecte su propio servidor

[English](i-have-a-key.md)

No necesita esto para empezar: [un botón](connect.es.md) busca servidores gratuitos por sí solo. ¿Ha comprado una VPN? Use la aplicación de esa VPN. Esta página es para quienes administran un servidor.

Un servidor le da un enlace que empieza por `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://` o `wireguard://`. Un enlace que empieza por `https://` puede incluir varios servidores. ¿Aún no tiene servidor? [La aplicación configura uno](own-server.es.md).

**El botón que necesita: Comprobar y conectar**

## Qué hacer

1. Copie la línea entera, desde la primera letra hasta la última.
2. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Pulse **Tengo mi propio proxy**. El campo que se abre también admite enlaces de servidores.
4. Pegue la línea. La aplicación le dirá qué ha reconocido.
5. Pulse **Comprobar y conectar**. La primera vez, la aplicación también descargará un componente que falta, de unos 20 MB.
6. Cuando aparezca **Estás conectado**, abra el sitio que antes no se abría.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Campo con un enlace pegado y el botón Comprobar y conectar" width="440">

**Tenga en cuenta.** La empresa de alojamiento de su servidor ve adónde va su tráfico. El enlace abre su servidor: no lo comparta.

## Varios servidores

- Puede pegar tantos como quiera. La aplicación usa el más rápido y pasa al siguiente si uno falla.
- Sus servidores propios siempre se prueban antes que los gratuitos.
- Un enlace `https://` también muestra cuánto tráfico le queda y cuándo termina, si el servidor envía esos datos.
- ¿Quiere pasarlos a un teléfono? Consulte [Android](phone-android.es.md) y [iPhone](phone-iphone.es.md).

## Si no ha funcionado

- **La aplicación no reconoce la línea.** Falta una parte. Vuelva a copiarla.
- **Es un archivo o una imagen con un código cuadrado.** En un teléfono Android, pulse **Más**, después **Mi propio proxy** y **Escanear un código QR**. En un ordenador, pegue el enlace como texto. Un archivo cuyo nombre termina en `.pwopen` se abre en el mismo lugar: pulse **Qué más puede usar** y después **Abrir el archivo**.
- **Ningún servidor responde.** El servidor está apagado o bloqueado en su red. Compruébelo en el panel de la empresa de alojamiento o [vuelva a configurarlo](own-server.es.md).
- **El servidor le rechaza.** El enlace está desactualizado. Obtenga otro desde el servidor.
- **Tiene un proxy con usuario y contraseña.** Consulte [Mi propio proxy](own-proxy.es.md).

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
