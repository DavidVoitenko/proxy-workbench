---
layout: guide
lang: es
title: "Elija qué pasa por la VPN"
description: "Todo el ordenador o solo el navegador; todos los sitios o solo algunos."
entrance: open
order: 7
---

# Elija qué pasa por la VPN

[English](whole-computer.md)

Al principio, la VPN funciona en el navegador y en la mayoría de los programas. Algunos programas la ignoran y se conectan como siempre. Con un interruptor puede incluirlos todos.

**El interruptor que necesita: Todo el ordenador**

## Todo el ordenador

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Conectar** y espere a que aparezca **Está conectado**.
3. Pulse **Todas las opciones y ajustes** y active **Todo el ordenador**. ¿Ve **Activado, sin servidor** y no aparece el interruptor? La aplicación funciona sin servidor en ese momento. Pulse **Conectar a través de un servidor** y active después **Todo el ordenador**. Para usar un servidor en cada conexión, elija **Todas las opciones y ajustes → Elegir qué sitios pasan por la conexión**, marque **Ocultar siempre mi dirección**, pulse **Guardar** y vuelva a conectarse.
4. El sistema le pedirá permiso. Escriba su contraseña en Mac o Linux, o pulse **Sí** en Windows. La ventana es del sistema; la aplicación no ve su contraseña.
5. Espere a que debajo del interruptor aparezca **Todos los navegadores y apps**.

![El interruptor Todo el ordenador está activado y debajo aparece Todos los navegadores y aplicaciones](../assets/screenshots/open/whole-computer.webp)

Mientras el interruptor esté activado, la aplicación solo usará opciones a través de un servidor. Si lo desactiva, la VPN volverá a funcionar solo en el navegador y en la mayoría de los programas. No se instala nada en el sistema, así que tendrá que volver a dar permiso cuando reinicie la aplicación.

## Solo algunos sitios

1. Pulse **Todas las opciones y ajustes** y después **Elegir qué sitios pasan por la conexión**.
2. Elija una de estas tres opciones:
   - **Todos.**
   - **Solo los sitios de mi lista.** Los demás se abrirán directamente, sin VPN.
   - **Todos excepto.** Úsela para el banco y otros sitios que rechazan la VPN.
3. Escriba los sitios, uno por línea.
4. Pulse **Guardar**.

Los sitios que se abren directamente siempre ven su dirección.

## Si la VPN se interrumpe

Para que los sitios no vean su dirección real cuando la VPN se desconecte, abra **Todas las opciones y ajustes → Elegir qué sitios pasan por la conexión**, marque **No salir a internet si se corta la conexión** y pulse **Guardar**. Los sitios del navegador esperarán a que vuelva la VPN. Los programas que ignoran la VPN seguirán conectándose por su cuenta: active también **Todo el ordenador** para incluirlos. Si cierra la aplicación o pulsa **Desconectar**, esta protección termina.

## Si no ha funcionado

- **Cerró la ventana del sistema.** Vuelva a activar el interruptor y acepte.
- **Usa un ordenador del trabajo o de un centro educativo.** Puede que no tenga permiso. Deje el interruptor desactivado; el navegador funcionará sin él.
- **Hay otra VPN activada.** Desactívela primero.
- **En Linux no aparece el interruptor.** El escritorio necesita `pkexec`. Instale el paquete `polkit` (en algunos sistemas, `pkexec`) y vuelva a abrir la aplicación.
- **Un sitio no se abre.** Añádalo a **Todos excepto**.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
