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

En un ordenador, elija **Internet** a la izquierda y mire el mensaje grande: ahí se indica qué está pasando. En un teléfono Android, empiece por [¿Todo está bien?](#todo-está-bien). ¿No ve **Internet** a la izquierda? Descargue la versión 4.0.0 o posterior desde la [página de descarga](https://davidvoitenko.github.io/proxy-workbench/download.es.html).

**El botón que necesita: Volver a intentarlo**

## Qué dice el mensaje

| Lo que ve | Qué hacer |
| --- | --- |
| **Sin conexión** | Pulse el botón redondo grande. |
| **Buscando servidor** durante más de tres minutos | Pulse el botón para detener la búsqueda y vuelva a pulsarlo. |
| **Está conectado** o **Activado, sin servidor**, pero un sitio sigue sin abrirse | Recargue la página. ¿Sigue sin abrirse? Pulse **Todas las opciones y ajustes** y después **Averiguar por qué no abre un sitio**; [escriba su dirección](site-does-not-open.es.md). |
| **Conexión débil** | Espere un minuto. La aplicación está buscando otro servidor. |
| **Aún no ha salido** | Pulse **Volver a intentarlo** y pruebe otra red Wi-Fi o el punto de acceso de un teléfono. |
| **Sin internet** | Compruebe la red Wi-Fi o el cable. La aplicación no puede ayudarle si no tiene conexión a internet. |

## Su propio proxy no responde

1. Pulse **Todas las opciones y ajustes**, después **Para usuarios con experiencia** y **Mis servidores**.
2. Pulse **Comprobar todas**. Junto a un proxy o servidor que funciona aparecerá un número, por ejemplo **84 ms**.
3. ¿En todos aparece **No funciona**? Pida otro proxy al vendedor. O elimínelos, vuelva a **Internet** y pulse **Conectar**: la aplicación buscará servidores gratuitos.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Lista de servidores después de comprobarlos, con los tiempos y la marca No funciona -->

## Se ha quedado sin internet del todo

Haga una foto de esta parte ahora: sin internet no podrá volver a abrirla.

1. Inicie Proxy Workbench y elija **Internet**. ¿Indica que los ajustes de red del ordenador no se han restaurado? Pulse **Detalles** y después **Restaurar los ajustes**. Si el botón grande dice **Desconectar**, púlselo.
2. ¿La aplicación no se inicia? Desactive el proxy manualmente.
   - **Windows:** abra **Configuración → Red e Internet → Proxy** y busque **Configuración manual del proxy**. En Windows 11, pulse el botón junto a **Usar un servidor proxy**, desactive el interruptor y pulse **Guardar**. En Windows 10, desactive **Usar un servidor proxy**.
   - **Mac:** abra **Ajustes del Sistema → Red**, elija su conexión y después **Detalles → Proxies**. Desactive **Proxy web (HTTP)** y **Proxy web seguro (HTTPS)** y pulse **Aceptar**.

## ¿Todo está bien?

En la aplicación Android, abra **Más**, después **Ayuda** y pulse la primera fila, **¿Todo está bien?**. La misma fila también aparece después de un fallo de conexión, en **Otras opciones**.

1. Pulse **Comprobar**.
2. Espere unos segundos. La aplicación comprueba internet, los ajustes del teléfono, las listas de servidores y la VPN, y le indica qué debe reparar primero.
3. Cada fila muestra un estado y, cuando la aplicación puede ayudar, un botón. Abajo aparece una línea breve que indica qué hacer primero.
4. Si quiere escribir al proyecto, pulse **Copiar informe**. El texto no incluye direcciones, nombres de redes, sitios ni aplicaciones.

Si oculta su dirección o usa la protección Doble, la comprobación directa de la red se omite salvo que dé su consentimiento.

## Pida ayuda

1. En un ordenador, active el **Modo avanzado**, abra **Cómo funciona** y pulse **Informar de un problema**. En un teléfono Android, copie el informe como se explica arriba y vaya al paso 3.
2. Explique qué hizo y pulse **Copiar informe**. Todo el mundo puede leer lo que publique, así que no incluya enlaces, contraseñas ni direcciones de servidores.
3. Publíquelo en los [debates del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions). Puede escribir en cualquier idioma. Necesita una cuenta gratuita de GitHub y ese sitio está en inglés.

## Si no ha funcionado

- **El sistema no le deja abrir la aplicación.** Consulte [cómo abrirla de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download) (en inglés).
- **Hay muy pocos proxies.** Consulte [Buscar proxies gratuitos que funcionen](find-free-proxies.es.md).
- **La aplicación del teléfono no funciona.** Consulte [Android](phone-android.es.md#si-no-ha-funcionado) o [iPhone](phone-iphone.es.md#si-no-ha-funcionado).

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
