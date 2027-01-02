---
layout: guide
lang: es
title: "Abra sitios bloqueados con un botón"
description: "Pulse Conectar. La aplicación busca una forma de abrirlos, gratis y sin cuenta."
entrance: open
order: 1
---

# Abra sitios bloqueados con un botón

[English](connect.md)

Esta es una VPN gratuita para su ordenador. Pulse un botón y la aplicación buscará una forma de conectarse. No necesita cuenta ni configurar nada.

**El botón que necesita: Conectar**

## Qué hacer

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Conectar**. La primera vez, la aplicación le preguntará si quiere usar servidores gratuitos. Los gestionan desconocidos y ven qué sitios abre: sirven para visitar sitios y ver vídeos, pero no para contraseñas ni para el banco. Pulse **Entendido, conectar** o **Solo sin servidores ajenos** para seguir sin ellos.
3. Espere; normalmente tarda menos de un minuto.
4. Cuando aparezca **Está conectado** o **Activado, sin servidor**, abra el sitio que antes no se abría.
5. Cuando termine, pulse **Desconectar**.

![La aplicación está conectada: botón redondo grande, país y velocidad](../assets/screenshots/open/connected.es.webp)

> **Tenga en cuenta.** Cuando la aplicación se conecta mediante un proxy gratuito o una opción sin servidor, su proveedor de internet sigue viendo qué sitios abre.

## Si no ha funcionado

[Tres preguntas, un paso](it-does-not-work.es.md#tree)

- **«Todavía no».** Hay internet, pero esta red ha bloqueado todas las opciones que encontró la aplicación. Pulse **Volver a intentarlo**.
- **No ha servido.** Deje la aplicación abierta y conéctese a otra red Wi-Fi o al punto de acceso de un teléfono. Durante una hora y media, la aplicación detectará la nueva red y volverá a buscar por sí sola. ¿No pasa nada? Pulse **Volver a intentarlo**.
- **«Esta red primero le pide que inicie sesión o pague».** Abra cualquier sitio en el navegador y hágalo. La búsqueda continuará sola.
- **Nada funciona.** Vuelva a intentarlo más tarde o desde otra red: los servidores gratuitos aparecen y desaparecen. Si ha comprado un proxy, [conéctese a través de él](own-proxy.es.md).
- **Un sitio sigue sin abrirse.** Pulse **Todas las opciones y ajustes** y después **Averiguar por qué no abre un sitio**; [escriba su dirección](site-does-not-open.es.md).
- **Un programa no usa la VPN.** Active [**Todo el ordenador**](whole-computer.es.md).
- **El banco no funciona.** Pulse **Desconectar** mientras lo usa o [haga que el banco pase fuera de la VPN](whole-computer.es.md#solo-algunos-sitios).
- **Se ha quedado sin internet tras un fallo.** Vuelva a iniciar la aplicación. [Más información](it-does-not-work.es.md#se-ha-quedado-sin-internet-del-todo).

## Qué más puede hacer

- **Elegir un país.** Pulse **País**. Al principio está seleccionado **El más rápido**. Mientras está conectado, pulse la tarjeta con el nombre del país.
- **Vista simple y siguientes pasos.** La primera pantalla recuerda que ambas partes siguen en el menú y que puede cambiar la página de inicio en la parte inferior de la ventana. **Vista simple** deja un solo botón grande de conexión y los avisos de seguridad. Cuando una pantalla está vacía o aparece un error, se muestra un único botón claro con el siguiente paso.
- **No hacer nada si un servidor deja de responder.** La aplicación pasa al siguiente por sí sola. Si no responde ninguno de sus servidores o proxies, le preguntará antes de usar el servidor de otra persona. Hasta que responda, no se abrirá ningún sitio.
- **Cerrar la página.** La conexión seguirá activa. Para desconectarse, vuelva a abrir Proxy Workbench. En Mac, también puede hacerlo desde el menú junto al reloj.
- **Reiniciar el ordenador.** Marque **Conectar al encender el ordenador** en **Todas las opciones y ajustes → Elegir qué sitios pasan por la conexión**. La aplicación se iniciará y volverá a conectarse. Si está activado **Todo el ordenador**, pulse **Conectar** usted mismo: el sistema le pedirá permiso cada vez.
- **Indicar qué sitios deben abrirse.** Pulse **Todas las opciones y ajustes**, después **Indicar qué sitios deben abrirse** y **¿Qué sitios deben abrirse?**. Escriba hasta ocho y pulse **Guardar**. La aplicación solo se conecta mediante una opción que abra todos esos sitios.
- **Ocultar siempre su dirección.** <a id="always-hide"></a>Algunas opciones abren un sitio sin servidor, y entonces el sitio ve su dirección. Pulse **Todas las opciones y ajustes**, después **Elegir qué sitios pasan por la conexión**, marque **Ocultar siempre mi dirección** y pulse **Guardar**. Así, la aplicación omite esas opciones. Las llamadas del navegador y algunos programas aún pueden pasar fuera de la VPN: active también [**Todo el ordenador**](whole-computer.es.md).

<a id="one-command"></a>

## Instalar con un solo comando

Cierre primero Proxy Workbench. Para leer el script antes de ejecutarlo, ejecute solo la parte anterior a `|`.

**macOS y Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 o posterior**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

El script elige la última versión para su ordenador y comprueba su SHA-256 con GitHub. Esto no verifica al editor. En Mac, busque la aplicación en `~/Applications` y [lea el aviso del primer inicio](../program/download-warnings.md). En Linux se crea una entrada en el menú y `~/.local/bin/proxy-workbench`. En Windows se ejecuta el instalador para su cuenta.

- **Vista previa:** sustituya `| sh` por `| PW_DRY_RUN=1 sh`. En PowerShell, ejecute primero `$env:PW_DRY_RUN='1'`.
- **Elegir una versión:** igual, con `PW_VERSION` en lugar de `PW_DRY_RUN` y un número como `4.2.0` en lugar de `1`.
- **Desinstalar la aplicación conservando sus datos:** sustituya `| sh` por `| sh -s -- --uninstall`. En una nueva ventana de PowerShell, ejecute `$env:PW_UNINSTALL='1'` y luego el comando de Windows de arriba. Cierre esa ventana para borrar la variable. La aplicación devuelve primero los ajustes del sistema. Si eso no funciona, permanece instalada y el script indica [qué hacer](remove-the-app.es.md).

En Linux y macOS el script inicia la nueva aplicación una vez antes de indicar que terminó bien. Si su sistema no puede ejecutarla, el script indica el motivo y cómo solucionarlo. El comando sigue funcionando después de que la aplicación se haya [actualizado sola](../program/auto-update.md). Un archivo que no proceda de este script ni de una de nuestras versiones se mantiene sin tocar.

## Para usuarios con experiencia

- **Tor.** Pulse **Todas las opciones y ajustes**, después **Para usuarios con experiencia** y **Tor**. Pulse **Descargar Tor** si la aplicación se lo ofrece y, después, **Activar**. Vuelva a la primera página y pulse **Conectar**. Tor es lento, y su proveedor puede ver que lo usa, pero no qué sitios abre.
- **Cloudflare WARP.** Es otra opción gratuita, a través de la empresa Cloudflare. Pulse **Todas las opciones y ajustes**, después **Para usuarios con experiencia** y **Cloudflare WARP**. Marque **Acepto las condiciones de Cloudflare** y pulse **Obtener una clave**. Después, pulse **Conectar** otra vez.
- **Más.** [Conecte su propio servidor](i-have-a-key.es.md) o [comparta su conexión a internet](help-relatives.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
