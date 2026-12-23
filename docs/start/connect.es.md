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

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download). Verá un botón redondo grande.
2. Pulse **Conectar**. La primera vez, la aplicación le preguntará si quiere usar servidores gratuitos.
3. Pulse **Entendido, conectar**. ¿Prefiere no usarlos? Pulse **Solo sin servidores ajenos**. Así, la aplicación tendrá menos opciones.
4. Espere; normalmente tarda menos de un minuto. Verá **Buscando servidor** y los pasos de la búsqueda. La primera vez, la aplicación también descargará un componente que falta, de unos 20 MB.
5. Cuando aparezca **Estás conectado** o **Activado, sin servidor**, abra el sitio que antes no se abría.
6. Cuando termine, pulse **Desconectar**.

![La aplicación está conectada: botón redondo grande, país y velocidad](../assets/screenshots/open/connected.webp)

**Tenga en cuenta.** Los servidores gratuitos pertenecen a desconocidos, y sus dueños pueden ver qué sitios abre. Puede usarlos para visitar sitios y ver vídeos; es mejor no usarlos para contraseñas ni para el banco. Cuando la aplicación usa un proxy gratuito o una opción sin servidor, su proveedor de internet también ve qué sitios abre.

## Si no ha funcionado

- **«Todavía no».** Hay internet, pero esta red ha bloqueado todas las opciones que encontró la aplicación. Pulse **Volver a intentarlo**.
- **No ha servido.** Deje la aplicación abierta y conéctese a otra red Wi-Fi o al punto de acceso de un teléfono. Durante media hora, la aplicación volverá a buscar por sí sola. ¿No pasa nada? Pulse **Volver a intentarlo**.
- **«Esta red exige iniciar sesión o pagar antes».** Abra cualquier sitio en el navegador y hágalo. La búsqueda continuará por sí sola.
- **Nada funciona.** Vuelva a intentarlo más tarde o desde otra red: los servidores gratuitos aparecen y desaparecen. Si ha comprado un proxy, [conéctese a través de él](own-proxy.es.md).
- **No se descarga el componente que falta.** Vuelva a pulsar el botón. La descarga continuará desde donde se quedó.
- **Un sitio sigue sin abrirse.** Pulse **¿No se abre un sitio?** y [escriba su dirección](site-does-not-open.es.md).
- **Un programa no usa la VPN.** Active [**Todo el ordenador**](whole-computer.es.md).
- **El banco no funciona.** Pulse **Desconectar** mientras lo usa o [haga que el banco pase fuera de la VPN](whole-computer.es.md#solo-algunos-sitios).
- **Se ha quedado sin internet tras un fallo.** Vuelva a iniciar la aplicación. [Más información](it-does-not-work.es.md#se-ha-quedado-sin-internet-del-todo).

## Qué más puede hacer

- **Elegir un país.** Pulse **País**. Al principio está seleccionado **El más rápido**. Mientras está conectado, pulse la tarjeta con el nombre del país.
- **No hacer nada si un servidor deja de responder.** La aplicación pasa al siguiente por sí sola. Si ha permitido servidores gratuitos, puede usar uno de otra persona aunque empezara con su propio proxy.
- **Cerrar la página.** La conexión seguirá activa. Para desconectarse, vuelva a abrir Proxy Workbench. En Mac, también puede hacerlo desde el menú junto al reloj.
- **Reiniciar el ordenador.** Marque **Conectar al encender el ordenador** en **Todas las opciones y ajustes → Elegir qué sitios pasan por la conexión**. La aplicación se iniciará y volverá a conectarse. Si está activado **Todo el ordenador**, pulse **Conectar** usted mismo: el sistema le pedirá permiso cada vez.
- **Indicar qué sitios deben abrirse.** Pulse **Todas las opciones y ajustes**, después **Indicar qué sitios deben abrirse** y **¿Qué sitios deben abrirse?**. Escriba hasta ocho y pulse **Guardar**. La aplicación solo se conecta mediante una opción que abra todos esos sitios.
- **Ocultar siempre su dirección.** Algunas opciones abren un sitio sin servidor, y entonces el sitio ve su dirección. Pulse **Todas las opciones y ajustes**, después **Elegir qué sitios pasan por la conexión**, marque **Ocultar siempre mi dirección** y pulse **Guardar**. Así, la aplicación omite esas opciones. Las llamadas del navegador y algunos programas aún pueden pasar fuera de la VPN: active también [**Todo el ordenador**](whole-computer.es.md).

## Para usuarios con experiencia

- **Tor.** Instale Tor Browser desde [torproject.org](https://www.torproject.org/). Pulse **Todas las opciones y ajustes**, después **Para usuarios con experiencia** y **Tor**. Pulse **Activar**, vuelva a la primera página y pulse **Conectar**. Tor es lento, y su proveedor puede ver que lo usa, pero no qué sitios abre.
- **Cloudflare WARP.** Pulse **Todas las opciones y ajustes**, después **Para usuarios con experiencia** y **Cloudflare WARP**. Marque **Acepto las condiciones de Cloudflare** y pulse **Obtener una clave**.
- **Más.** [Conecte su propio servidor](i-have-a-key.es.md) o [comparta su conexión a internet](help-relatives.es.md).

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
