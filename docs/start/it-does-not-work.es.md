---
layout: guide
lang: es
title: "No funciona: qué hacer"
description: "Busque el mensaje que muestra la aplicación y vea qué debe pulsar."
entrance: both
order: 30
---

# No funciona: qué hacer

[English](it-does-not-work.md)

Mire el mensaje grande que aparece arriba, en **Internet abierto**. Ahí se indica qué está pasando. ¿No ve **Internet abierto** a la izquierda? Descargue la versión 4.0.0 o posterior desde la [página de descarga](https://davidvoitenko.github.io/proxy-workbench/download.es.html).

**El botón que necesita: Volver a intentarlo**

## Qué dice el mensaje

| Lo que ve | Qué hacer |
| --- | --- |
| **Sin conexión** | Pulse el botón redondo grande. |
| **Buscando un servidor** durante más de tres minutos | Pulse el botón para detener la búsqueda y vuelva a pulsarlo. |
| **Conectado. Ya puedes abrir sitios**, pero un sitio sigue sin abrirse | Recargue la página. ¿Sigue sin abrirse? Pulse **¿No se abre un sitio?** y [escriba su dirección](site-does-not-open.es.md). |
| **Conexión débil** | Espere un minuto. La aplicación está buscando otro servidor. |
| **Todavía no** | Pulse **Volver a intentarlo** y pruebe otra red Wi-Fi o el punto de acceso de un teléfono. |
| **Sin internet** | Compruebe la red Wi-Fi o el cable. La aplicación no puede ayudarle si no tiene conexión a internet. |

## Su servidor no responde

1. Pulse **Todas las opciones y ajustes** y después **Elegir o comprobar mis claves**.
2. Pulse **Comprobar todas**. Junto a un servidor que funciona aparecerá un número, por ejemplo **84 ms**.
3. ¿En todos aparece **No funciona**? Pida un enlace nuevo o elimine esos servidores y pulse **Conectar**. La aplicación buscará servidores gratuitos.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Lista de servidores después de comprobarlos, con los tiempos y la marca No funciona -->

## Se ha quedado sin internet del todo

Haga una foto de esta parte ahora: sin internet no podrá volver a abrirla.

1. Inicie Proxy Workbench. Si ve **Restaurar los ajustes**, púlselo. Si no, pulse **Desconectar**.
2. ¿La aplicación no se inicia? Desactive el proxy manualmente.
   - **Windows:** abra **Configuración → Red e internet → Proxy**. En **Configuración manual del proxy**, desactive **Usar un servidor proxy**. En Windows 11, pulse primero el botón que hay al lado y, al final, pulse **Guardar**.
   - **Mac:** abra **Ajustes del Sistema → Red**, elija su conexión y después **Detalles → Proxies**. Desactive **Proxy web (HTTP)** y **Proxy web seguro (HTTPS)** y pulse **Aceptar**.

## Pida ayuda

1. Active el **Modo avanzado**, abra **Cómo funciona** y pulse **Informar de un problema**.
2. Explique qué hizo y pulse **Copiar informe**.
3. Publíquelo en los [debates del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions). Puede escribir en cualquier idioma. Necesita una cuenta gratuita de GitHub y ese sitio está en inglés.

Cualquiera puede leerlo. No publique nunca sus enlaces, contraseñas ni direcciones de servidores.

## Si no ha funcionado

- **El sistema no le deja abrir la aplicación.** Consulte [cómo abrirla de forma segura](../download-warnings.md#if-your-system-warns-about-a-download) (en inglés).
- **Hay muy pocos proxies.** Consulte [Buscar proxies gratuitos que funcionen](find-free-proxies.es.md).
- **La aplicación del teléfono no funciona.** Consulte [Android](phone-android.es.md#si-no-ha-funcionado) o [iPhone](phone-iphone.es.md#si-no-ha-funcionado).
