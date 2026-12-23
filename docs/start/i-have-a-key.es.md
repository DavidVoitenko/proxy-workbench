---
layout: guide
lang: es
title: "Tengo una clave: cómo conectarme"
description: "Pegue la clave que le dieron, pulse un botón y abra los sitios bloqueados."
entrance: open
order: 2
---

# Tengo una clave: cómo conectarme

[English](i-have-a-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Necesita una versión posterior a la 3.3.3.** El número aparece al final de la página de la aplicación. Si en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases) no hay ninguna más nueva, estos botones todavía no están en la aplicación.
<!-- {% endcomment %} -->

Una clave es una línea de texto que permite a su ordenador usar un servidor de otro país. Los sitios bloqueados se abren a través de ese servidor. La clave se la puede dar un servicio de VPN, un amigo o [su propio servidor](own-server.es.md).

**El botón que necesita: Conectar**

## Qué hacer

1. Abra Proxy Workbench y elija **Internet abierto** a la izquierda. La primera vez, pulse **Abrir sitios bloqueados**. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download) (en inglés).
2. Copie la clave entera, de la primera letra a la última. Empieza por `vless://`, `ss://`, `trojan://` o algo parecido.
3. Péguela en el cuadro grande y pulse **Añadir una clave**. Aparece un botón verde grande. También sirve un proxy, tal como lo escribió el vendedor: `dirección:puerto:usuario:contraseña`, una tabla o líneas como «Login: …».
4. Pulse ese botón. Dice **Conectar**. La primera vez dice **Descargar y conectar**: la aplicación descarga una parte que le falta, de unos 20 MB. Es normal.
5. Espere a que aparezca **Conectado. Ya puedes abrir sitios**.
6. Abra el sitio que antes no se abría.

<!-- screenshot: ../assets/screenshots/open/key-connected.png | alt: La aplicación dice: Conectado. Ya puedes abrir sitios -->

**¿Ha terminado? Pulse siempre Desconectar.** Mientras dura la conexión, la aplicación cambia los ajustes de red del ordenador. Si se queda sin internet después de un fallo o un corte de luz, abra la aplicación: volverá a poner los ajustes como estaban. Si ve **Restaurar los ajustes**, púlselo. Haga una foto de este párrafo: sin internet no podrá abrirlo. ¿Cerró la aplicación sin desconectar? Al abrirla de nuevo, se conecta sola.

> El dueño del servidor puede ver qué sitios abre usted. Use solo claves de personas y servicios de confianza.
>
> Este proyecto no vende ni envía claves. Para darle una clave, nadie necesita un código de un SMS ni la contraseña de su banco. Quien se los pida es un estafador.

## Si no ha funcionado

- **Le han dado un enlace que empieza por `https://`.** Si se lo dieron como clave, es una suscripción: péguelo igual y añadirá varias claves a la vez. La dirección de un sitio normal no sirve aquí.
- **«Esto no parece una clave».** Falta una parte de la línea. Cópiela otra vez.
- **«Ninguna clave respondió».** El servidor está apagado o bloqueado. Pida otra clave o [averigüe qué bloquea la red](site-does-not-open.es.md).
- **«El componente para conectarse no se descargó».** Viene de GitHub, y puede que su red lo bloquee. Pruebe otra red, por ejemplo el internet móvil de su teléfono.
- **El Mac le pide la contraseña.** Algunos Mac la piden antes de cambiar los ajustes de red. La ventana es del sistema, y la aplicación no ve la contraseña.
- **Un banco o una página del Estado no se abre.** Pulse **Desconectar** mientras la use. Para no tener que hacerlo la próxima vez, abra **Claves y ajustes** y después **Qué sitios pasan por la conexión**. Elija **Todos excepto**, escriba el sitio y pulse **Guardar**.
- **Un programa sigue sin abrir nada.** La palabra «Conectado» se refiere a los navegadores y a la mayoría de los programas. Algunos no hacen caso de los ajustes del ordenador y salen a internet sin pasar por la clave, como antes. Abra **Detalles**, copie la **Dirección local** y péguela en los ajustes de proxy de ese programa.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
