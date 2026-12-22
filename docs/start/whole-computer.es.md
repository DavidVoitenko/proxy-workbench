---
layout: guide
lang: es
title: "Elija qué pasa por la VPN"
description: "Todo el ordenador o solo el navegador; todos los sitios o solo algunos."
entrance: open
order: 9
---

# Elija qué pasa por la VPN

[English](whole-computer.md)

Al principio, la VPN funciona en el navegador y en la mayoría de los programas. Algunos programas la ignoran y se conectan como siempre. Con un interruptor puede incluirlos todos.

**El interruptor que necesita: Todo el ordenador**

## Todo el ordenador

1. Abra Proxy Workbench y, a la izquierda, elija **Internet abierto**. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Conectar** y espere a que aparezca **Conectado. Ya puedes abrir sitios**.
3. Active **Todo el ordenador**.
4. El sistema le pedirá permiso. Escriba su contraseña en Mac o Linux, o pulse **Sí** en Windows. La ventana es del sistema; la aplicación no ve su contraseña.
5. Espere a que debajo del interruptor aparezca **Todos los navegadores y aplicaciones**.

<!-- screenshot: ../assets/screenshots/open/whole-computer.png | alt: El interruptor Todo el ordenador está activado y debajo aparece Todos los navegadores y aplicaciones -->

Si desactiva el interruptor, la VPN volverá a funcionar solo en el navegador y en la mayoría de los programas. No se instala nada en el sistema, así que tendrá que volver a dar permiso cuando reinicie la aplicación.

## Solo algunos sitios

1. Pulse **Todas las opciones y ajustes** y después **Elegir qué sitios pasan por la conexión**.
2. Elija una de estas tres opciones:
   - **Todos.**
   - **Solo los sitios de mi lista.** Los demás se abrirán directamente, sin VPN.
   - **Todos excepto.** Úsela para el banco y otros sitios que rechazan la VPN.
3. Escriba los sitios, uno por línea.
4. Pulse **Guardar**.

Los sitios que se abren directamente siempre ven su dirección.

## Nada pasa sin la VPN

En el mismo lugar, marque **No salir a internet si se corta la conexión**. Si la VPN falla, los sitios esperarán hasta que vuelva. Para conectarse sin VPN, pulse **Desconectar**.

## Si no ha funcionado

- **Cerró la ventana del sistema.** Vuelva a activar el interruptor y acepte.
- **Usa un ordenador del trabajo o de un centro educativo.** Puede que no tenga permiso. Deje el interruptor desactivado; el navegador funcionará sin él.
- **Hay otra VPN activada.** Desactívela primero.
- **En Linux no aparece la ventana de la contraseña.** El escritorio necesita `pkexec`. Instale el paquete `polkit` y vuelva a intentarlo.
- **Un sitio no se abre.** Añádalo a **Todos excepto**.
