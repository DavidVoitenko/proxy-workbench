---
layout: guide
lang: es
title: "Abra sitios bloqueados con un botón"
description: "Pulse Conectar. La aplicación encuentra una forma de abrirlos, gratis y sin cuenta."
entrance: open
order: 1
---

# Abra sitios bloqueados con un botón

[English](connect.md)

Esta VPN gratuita es para su ordenador. Pulse un botón y la aplicación buscará una forma de conectarse. No necesita cuenta ni configurar nada.

**El botón que necesita: Conectar**

## Qué hacer

1. Abra Proxy Workbench y, a la izquierda, elija **Internet abierto**. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download). Verá un botón redondo grande.
2. Pulse **Conectar**. La primera vez, la aplicación le preguntará si quiere usar servidores gratuitos.
3. Pulse **Entendido, conectar**. ¿Prefiere no usarlos? Pulse **Solo sin servidores de otras personas**. Así, la aplicación tendrá menos opciones.
4. Espere; normalmente tarda menos de un minuto. Verá **Buscando un servidor** y los pasos de la búsqueda. La primera vez, la aplicación también descargará un componente que falta, de unos 20 MB.
5. Cuando aparezca **Conectado. Ya puedes abrir sitios**, abra el sitio que antes no se abría.
6. Cuando termine, pulse **Desconectar**.

![La aplicación está conectada: botón redondo grande, país y velocidad](../assets/screenshots/open/connected.webp)

**Tenga en cuenta.** Los servidores gratuitos pertenecen a desconocidos, y sus dueños pueden ver qué sitios abre. Puede usarlos para visitar sitios y ver vídeos; es mejor no usarlos para contraseñas ni para el banco.

## Si no ha funcionado

- **«Todavía no».** Hay internet, pero esta red ha bloqueado todas las opciones que encontró la aplicación. Pulse **Volver a intentarlo**.
- **No ha servido.** Conéctese a otra red Wi-Fi o al punto de acceso de un teléfono y vuelva a pulsar **Conectar**.
- **Nada funciona.** Pulse **Pedir a alguien cercano que comparta internet**. Alguien que viva donde se abren los sitios puede [compartir su conexión con usted](help-relatives.es.md).
- **No se descarga el componente que falta.** Vuelva a pulsar el botón. La descarga continuará desde donde se quedó.
- **Un sitio sigue sin abrirse.** Pulse **¿No se abre un sitio?** y [escriba su dirección](site-does-not-open.es.md).
- **Un programa no usa la VPN.** Active [**Todo el ordenador**](whole-computer.es.md).
- **El banco no funciona.** Pulse **Desconectar** mientras lo usa o [haga que el banco pase fuera de la VPN](whole-computer.es.md#solo-algunos-sitios).
- **Se ha quedado sin internet tras un fallo.** Vuelva a iniciar la aplicación. [Más información](it-does-not-work.es.md#se-ha-quedado-sin-internet-del-todo).

## Qué más puede hacer

- **Elegir un país.** Pulse **País**. Al principio está seleccionada **La más rápida**.
- **No hacer nada si un servidor deja de responder.** La aplicación pasa al siguiente por sí sola.
- **Cerrar la página.** La conexión seguirá activa. Puede verla y desconectarse desde el menú junto al reloj.
- **Reiniciar el ordenador.** Si estaba conectado, la aplicación volverá a conectarse al iniciarse.
- **Indicar qué sitios deben abrirse.** Pulse **Todas las opciones y ajustes** y después **Elegir qué sitios deben abrirse**. La aplicación se conectará solo a través de un servidor que abra todos esos sitios, hasta ocho.
- **Ocultar siempre su dirección.** Algunas opciones abren sitios sin servidor, que entonces ven su dirección. Marque **Ocultar siempre mi dirección** para que la aplicación no las use.
- **Usar Tor.** Instale Tor Browser desde [torproject.org](https://www.torproject.org/). En **Todas las opciones y ajustes**, abra **Tor** y pulse **Activar**. Después pulse **Conectar**. Tor es lento. Su proveedor puede ver que lo usa, pero no qué sitios abre.
- **Usar Cloudflare WARP.** También está en **Todas las opciones y ajustes**. Es gratis y tendrá que aceptar las condiciones de Cloudflare.
