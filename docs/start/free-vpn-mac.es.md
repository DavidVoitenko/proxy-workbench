---
layout: guide
lang: es
title: "VPN gratis para Mac sin registro"
description: "Use Proxy Workbench en macOS (Apple Silicon e Intel) sin cuenta ni anuncios, incluido Safari y el modo para todo el Mac."
entrance: open
order: 62
---

# VPN gratis para Mac sin registro

[English](free-vpn-mac.md)

Proxy Workbench es una VPN gratuita y de código abierto para macOS (Apple Silicon e Intel) sin cuenta, sin anuncios y sin registro. Por defecto configura el proxy del sistema de macOS para que Safari y otros navegadores funcionen al instante, y restaura sus ajustes al desconectar.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.es.html">Descargar Proxy Workbench</a></p>

## Cómo conectarse en un Mac

1. Descargue el archivo `.dmg` para su Mac desde la [página de descarga](https://proxyworkbench.com/download.es.html) (o instale desde Terminal: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) y compruebe primero su suma de comprobación SHA-256.
2. Abra la imagen de disco y arrastre Proxy Workbench a **Aplicaciones**.
3. Abra la aplicación. Si macOS indica que no pudo verificarla, pulse **OK**, abra **Ajustes del Sistema → Privacidad y seguridad → Seguridad** y pulse **Abrir igualmente** ([detalles](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Elija **Internet** a la izquierda y pulse **Conectar**. Confirme la contraseña de administrador de macOS si el sistema la pide para cambiar los ajustes de proxy.
5. Espere a ver **Está conectado** o **Activado, sin servidor**. Desconéctese desde la aplicación o desde el icono de la barra de menús junto al reloj.

Los servidores gratuitos los gestionan desconocidos: no abra la banca en línea, no introduzca contraseñas ni maneje documentos de trabajo a través de ellos ([¿Es seguro?](is-it-safe.es.md)). Para programas que ignoran el proxy del sistema, active [**Todo el ordenador**](whole-computer.es.md).

## ¿Por qué dice macOS que no pudo verificar la aplicación?

La versión para Mac aún no tiene una firma de pago de Apple Developer, así que Gatekeeper avisa incluso con archivos auténticos. Ese mensaje no significa que se haya encontrado malware. Compruebe la suma SHA-256 en la página de descarga antes de pulsar **Abrir igualmente**.

## ¿Funciona con Safari?

Sí. En el modo predeterminado **Navegador y la mayoría de los programas**, Proxy Workbench actualiza los ajustes de proxy HTTP y HTTPS de macOS, de modo que Safari usa la conexión sin ninguna extensión de navegador ([guía de Safari en Mac](safari-mac.es.md)).

## ¿Puedo elegir aplicaciones individuales para la VPN en un Mac?

No. macOS no indica de forma fiable a la aplicación qué programa abrió una conexión, así que la lista por aplicación está oculta en Mac. Use en su lugar **Todos excepto** o **Solo los sitios de mi lista** en **Elegir qué sitios pasan por la conexión** ([detalles](whole-computer.es.md#solo-algunos-sitios)).

## Si no ha funcionado

- **Safari sigue mostrando su país anterior.** Pause Relay privado de iCloud en los ajustes de macOS o active [**Todo el ordenador**](whole-computer.es.md) ([guía de Safari](safari-mac.es.md)).
- **No aparece el botón Abrir igualmente.** Abra la aplicación una vez primero para que macOS registre el intento; el botón aparece durante aproximadamente una hora.
- **No aparece el botón OK.** Tiene macOS 14 o anterior. Pulse **Cancelar**, haga clic en la aplicación en **Aplicaciones** con la tecla Control pulsada, elija **Abrir** y otra vez **Abrir**.
- **Hay otra VPN activa.** Desconecte primero la otra VPN o consulte [Conectado, pero no se abre nada](connected-but-nothing-opens.es.md).
- **Sin internet tras un fallo.** Vuelva a abrir Proxy Workbench para restaurar los ajustes de proxy o siga [Arreglar internet tras una VPN](fix-internet.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
