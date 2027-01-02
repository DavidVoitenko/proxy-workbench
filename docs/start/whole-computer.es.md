---
layout: guide
lang: es
title: "Elija qué pasa por la VPN"
description: "Todo el ordenador o solo el navegador; todos los sitios o solo algunos."
entrance: open
order: 8
---

# Elija qué pasa por la VPN

[English](whole-computer.md)

Al principio, la VPN funciona en el navegador y en la mayoría de los programas. Algunos programas la ignoran y se conectan como siempre. Con un interruptor puede incluirlos todos.

**El interruptor que necesita: Todo el ordenador**

## Todo el ordenador

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Conectar** y espere a que aparezca **Está conectado**.
3. Pulse **Todas las opciones y ajustes** y active **Todo el ordenador**. ¿Ve **Activado, sin servidor** y no aparece el interruptor? La aplicación funciona sin servidor en ese momento. Pulse **Conectar a través de un servidor** y active después **Todo el ordenador**. Para usar un servidor en cada conexión, elija **Todas las opciones y ajustes → Elegir qué sitios pasan por la conexión**, marque **Ocultar siempre mi dirección**, pulse **Guardar** y vuelva a conectarse.
4. El sistema le pedirá permiso. Escriba su contraseña en Mac o Linux, o pulse **Sí** en Windows. Si su cuenta de Windows no tiene permisos de administrador, Windows pedirá la contraseña a un administrador de este ordenador. Sin ella, la VPN seguirá funcionando para el navegador. La ventana es del sistema; la aplicación no ve su contraseña.
5. Espere a que debajo del interruptor aparezca **Todos los navegadores y apps**.

![El interruptor Todo el ordenador está activado y debajo aparece Todos los navegadores y apps](../assets/screenshots/open/whole-computer.es.webp)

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

En **Reglas listas para sitios**, elija los conjuntos, compruebe qué sitios se abren directamente y guarde. Los sitios fuera de la VPN ven su IP. Acepte solo si eso es lo que quiere. Sus propias reglas tienen prioridad. Desmarque los conjuntos y guarde para conservar solo sus reglas.

## Solo algunos programas

En Windows y Linux puede elegir cómo funciona la lista de programas:

1. Pulse **Todas las opciones y ajustes** y después **Elegir qué sitios pasan por la conexión**.
2. En **Programas**, elija una de estas dos opciones:
   - **Estos programas sin VPN.** Salen directamente mientras todo lo demás usa la VPN.
   - **Solo estos programas por la VPN.** Todo lo demás sale directamente, incluido su DNS.
3. Añada los programas con **Elegir un programa**. Si un programa inicia otro, como un lanzador de juegos o un proceso auxiliar, añada también ese archivo.
4. Para **Solo estos programas por la VPN**, active también **Todo el ordenador, todos los programas (VPN)** y pulse **Guardar**. Un proxy del sistema no distingue entre programas.

Cuando **Solo estos programas por la VPN** está activado y no responde ningún servidor, solo pierden conexión los programas de la lista. Deje marcado **No salir a internet si se corta la conexión**: así tampoco saldrán directamente mientras la VPN se reinicia. Un navegador configurado manualmente hacia el puerto local de la aplicación también usa la VPN en este modo. Si la lista está vacía, el botón **Conectar** permanece desactivado hasta que añada un programa.

En macOS, el sistema no indica de forma fiable qué programa abrió cada conexión, así que esta opción está oculta allí. Use en su lugar las listas de sitios anteriores.

En la línea de comandos, pase `--device` y una o varias rutas `--only-app`:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## Si la VPN se interrumpe

Para que los sitios no vean su dirección real cuando la VPN se desconecte, abra **Todas las opciones y ajustes → Elegir qué sitios pasan por la conexión**, marque **No salir a internet si se corta la conexión** y pulse **Guardar**. Los sitios del navegador esperarán a que vuelva la VPN. Los programas que ignoran la VPN seguirán conectándose por su cuenta: active también **Todo el ordenador** para incluirlos. Si cierra la aplicación o pulsa **Desconectar**, esta protección termina.

## Si no ha funcionado

- **Cerró la ventana del sistema.** Vuelva a activar el interruptor y acepte.
- **Usa un ordenador del trabajo o de un centro educativo.** Puede que no tenga permiso. Deje el interruptor desactivado; el navegador funcionará sin él.
- **Hay otra VPN activada.** Desactívela primero.
- **En Linux no aparece el interruptor.** El escritorio necesita `pkexec`. Instale el paquete `polkit` (en algunos sistemas, `pkexec`) y vuelva a abrir la aplicación.
- **Un sitio no se abre.** Añádalo a **Todos excepto**.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
