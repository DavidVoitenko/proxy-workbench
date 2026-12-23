---
layout: guide
lang: es
title: "No tengo clave ni servidor"
description: "Abra gratis un sitio bloqueado, sin clave, sin servidor y sin cuenta."
entrance: open
order: 3
---

# No tengo clave ni servidor

[English](no-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Necesita una versión posterior a la 3.3.3.** El número aparece al final de la página de la aplicación. Si en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases) no hay ninguna más nueva, estos botones todavía no están en la aplicación.
<!-- {% endcomment %} -->

La aplicación intenta abrir el sitio por sí misma, sin clave y sin el servidor de nadie. Es gratis. Con unos bloqueos funciona y con otros no, así que hay que probar.

**El botón que necesita: Buscar una forma**

## Qué hacer

1. Abra Proxy Workbench y elija **Internet abierto** a la izquierda. La primera vez, pulse **Abrir sitios bloqueados**. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download) (en inglés).
2. Pulse **No tengo clave**. Se abre una lista de opciones.
3. Pulse **Abrir un sitio sin servidor** y escriba la dirección del sitio.
4. Pulse **Buscar una forma**. La aplicación prueba varias, una tras otra. Si alguna funciona, verá un mensaje que empieza por **Activado.** Contiene números: no los necesita.
5. Debajo del mensaje, pulse **Usar para el navegador y la mayoría de los programas**. La primera vez, la aplicación descarga una parte que le falta, de unos 20 MB.
6. Espere a que aparezca **Conectado. Ya puedes abrir sitios** y abra el sitio.

<!-- screenshot: ../assets/screenshots/open/no-key-found.png | alt: Se ha encontrado una forma de abrir el sitio; se ve el botón Usar para el navegador y la mayoría de los programas -->

¿Necesita otro sitio más? Repita con él los pasos 3 a 5. Todos los demás sitios se abren directamente, como antes. Cuando termine, pulse **Desconectar**.

**Qué no oculta.** Los sitios siguen viendo su dirección IP, y su proveedor ve qué sitios visita. Una dirección IP es el número de su conexión. Indica el proveedor y más o menos la ciudad, pero no su calle.

*Para curiosos:* muchos bloqueos reconocen un sitio por su nombre. La aplicación envía ese nombre a trozos, y a algunos filtros se les escapa.

## Si no ha funcionado

**«Ninguna forma funcionó con este sitio»** significa que hace falta un servidor, propio o ajeno. Pruebe estas opciones de una en una.

- **Tor.** Gratis, privado y lento. Necesita Tor Browser, de [torproject.org](https://www.torproject.org/). ¿Ese sitio está bloqueado? Envíe la palabra `windows` u `osx` a gettor@torproject.org, y el robot del propio Tor le responderá con enlaces. Después vuelva, abra **Tor** en la misma lista y pulse **Activar**. Cuando diga que Tor está activo, pulse arriba el botón grande **Conectar**. Su proveedor puede notar que usa Tor, pero no qué sitios abre.
- **Clave gratuita de Cloudflare WARP.** Está en **Más**, al final de la página. Lea las condiciones, marque la casilla, pulse **Obtener una clave** y después **Conectar**. Las redes que bloquean las VPN a menudo también lo bloquean.
- **Un amigo o familiar en el extranjero.** Puede [compartir su internet con usted](help-relatives.es.md).
- **[Su propio servidor](own-server.es.md).** Cuesta dinero, pero nadie más lo usa.
- **Servidores públicos.** La última opción, porque son de desconocidos. El dueño ve qué sitios abre usted. No escriba nunca contraseñas ni abra su banco a través de ellos.

Si solo se abren los bancos y las páginas del Estado, lea [Solo se abren algunos sitios permitidos](allowed-sites-only.es.md).

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
