---
layout: guide
lang: es
title: "No funciona: qué hacer"
description: "Busque el mensaje que le muestra la aplicación y vea qué debe pulsar."
entrance: both
order: 16
---

# No funciona: qué hacer

[English](it-does-not-work.md)

Empiece por la línea grande de arriba, en **Internet abierto**. Dice qué está pasando. ¿No ve **Internet abierto** a la izquierda? Esa sección solo existe en las versiones posteriores a la 3.3.3. El número de la suya está al final de la página de la aplicación.

**El botón que necesita: Comprobar todas**

## Qué dice la línea

| Lo que ve | Qué hacer |
| --- | --- |
| **Sin conexión** | Pulse el botón verde grande. |
| **Conectando…** durante varios minutos | Pulse el botón grande para detenerlo. Después siga los pasos de abajo. |
| **Conectado. Ya puedes abrir sitios** | Recargue la página del sitio. ¿Sigue sin abrirse? Vaya al paso 3. |
| **Se cortó la conexión. Reconectando…** | Espere un minuto. La aplicación está eligiendo otra clave. |
| **Internet en pausa** | Las claves no responden y está marcada la casilla **No salir a internet si se corta la conexión**. Pulse **Desconectar** para recuperar internet. A partir de ahí funciona sin clave: su proveedor vuelve a ver qué sitios abre. |
| **No se pudo consultar el estado** | Reinicie la aplicación: busque su icono junto al reloj (en un Mac, en la parte de arriba de la pantalla), elija **Salir (Quit)** y ábrala de nuevo. |

## Qué hacer

1. Pulse **Claves y ajustes**, después **Mis claves** y **Comprobar todas**. Una clave que funciona muestra un número, por ejemplo **84 ms**.
2. ¿Todas dicen **No funciona**? Pida una clave nueva o elija [una forma sin clave](no-key.es.md).
3. Pulse **¿Por qué no se abre este sitio?**, escriba la dirección y pulse **Averiguar**. Verá el motivo y un botón que puede ayudar.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: La lista de claves después de comprobarlas, con los tiempos y la marca No funciona -->

## Se ha quedado sin internet del todo

Haga ahora una foto de esta parte: sin internet no podrá abrirla.

1. Abra Proxy Workbench. Si ve **Restaurar los ajustes**, púlselo. Si no, pulse **Desconectar**.
2. ¿La aplicación no se abre? Desactive el proxy a mano.
   - **Windows:** abra **Configuración → Red e Internet → Proxy**. En **Configuración manual del proxy**, desactive **Usar un servidor proxy**. En Windows 11, pulse primero el botón que hay al lado y termine con **Guardar**.
   - **Mac:** abra **Ajustes del Sistema → Red**, elija su conexión y después **Detalles → Proxies**. Desactive **Proxy de web (HTTP)** y **Proxy de web seguro (HTTPS)** y pulse **Aceptar**.

## Si no ha funcionado

- **El sistema no le deja abrir la aplicación.** Vea [cómo abrirla de forma segura](../download-warnings.md#if-your-system-warns-about-a-download) (en inglés).
- **Hay muy pocos proxies.** Vea [Encontrar proxies gratis que funcionen](find-free-proxies.es.md).
- **Quiere preguntar a alguien.** Active **Modo avanzado**, abra **Cómo funciona** y pulse **Informar de un problema**. Cuente qué hizo, pulse **Copiar informe** y péguelo en los [debates del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions). Necesita una cuenta gratis de GitHub, y ese sitio está en inglés. Puede escribir en inglés o en ruso. Lo puede leer todo el mundo, así que no publique nunca sus claves, contraseñas ni direcciones de servidores.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
