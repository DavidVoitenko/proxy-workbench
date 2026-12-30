---
layout: guide
lang: es
title: "No funciona: qué hacer"
description: "Busque el mensaje que muestra la aplicación y vea qué debe pulsar."
entrance: both
order: 1
---

# No funciona: qué hacer

[English](it-does-not-work.md)

**iPhone / iPad**. Compruebe el perfil elegido y el interruptor de la VPN en sing-box. Si falla el atajo, active la VPN desde la app. Actualice la lista de servidores, pruebe otro país y repita la comprobación. [Cómo usar las opciones](iphone-auto-switch.es.md) · [Sin aplicaciones ni App Store](iphone-built-in-vpn.es.md)

En un ordenador, elija **Internet** a la izquierda y mire el mensaje grande: ahí se indica qué está pasando. En un teléfono Android, empiece por [¿Todo está bien?](#todo-está-bien). ¿No ve **Internet** a la izquierda? Descargue la versión 4.0.0 o posterior desde la [página de descarga](https://proxyworkbench.com/download.es.html).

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

1. En un ordenador, pulse **¿No funcionó? Escríbanos** en la tarjeta del error, en la comprobación de la conexión o en **Cómo funciona**. En un teléfono Android, toque **¿No funcionó? Escríbanos** en la tarjeta **Aún sin conexión** o en **Más**.
2. Escriba qué quería abrir y qué ocurrió. No incluya contraseñas, claves ni direcciones privadas. Lea el texto listo debajo de su nota.
3. Elija **Copiar y abrir Telegram** (no necesita cuenta de GitHub) o **Copiar y abrir GitHub**, y pegue el texto en el chat o en un debate nuevo. Si ambos están bloqueados ahora mismo, elija **Solo copiar** y envíelo más tarde. La aplicación no envía nada por sí sola.

## Si no ha funcionado

- **El sistema no le deja abrir la aplicación.** Consulte [cómo abrirla de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download) (en inglés).
- **Conectado, pero no se abre nada.** [Cinco motivos en orden](connected-but-nothing-opens.es.md).
- **Otra VPN molesta.** [Desactívela o elimínela](turn-off-vpn.es.md).
- **¿Le han cobrado por una VPN?** [Cómo cancelar el pago](cancel-vpn-subscription.es.md).
- **Hay muy pocos proxies.** Consulte [Buscar proxies gratuitos que funcionen](find-free-proxies.es.md).
- **La aplicación del teléfono no funciona.** Consulte [Android](phone-android.es.md#si-no-ha-funcionado) o [iPhone](phone-iphone.es.md#si-no-ha-funcionado).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
