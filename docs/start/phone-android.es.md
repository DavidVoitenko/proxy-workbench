---
layout: guide
lang: es
title: "Abra sitios bloqueados en un teléfono Android"
description: "Instale una aplicación y pulse un botón. Para empezar no necesita ordenador, clave ni cuenta."
entrance: open
order: 5
---

# Abra sitios bloqueados en un teléfono Android

[English](phone-android.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Necesita una versión de Workbench VPN posterior a la 3.3.3.** La versión 3.3.3 solo funciona con su propio servidor Trojan/TLS y no tiene este botón. Si en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases) no hay ninguna más nueva, espere a la siguiente.
<!-- {% endcomment %} -->

El teléfono tiene su propia aplicación, Workbench VPN. Para empezar no necesita ordenador, clave ni cuenta. Está hecha para teléfonos con Android 10 o posterior.

> **La aplicación es nueva.** Todavía no la ha probado nadie en teléfonos reales, así que puede que en el suyo no funcione. Puede borrarla cuando quiera.

**El botón que necesita: Activar (Turn on)**

## Qué hacer

1. En el teléfono, abra la [página de descarga](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y toque el archivo para Android. Su nombre termina en `.apk`. Descárguelo solo de ahí, nunca de un chat.
2. Abra el archivo descargado. Android pregunta si su navegador puede instalar aplicaciones. Permítalo y toque **Instalar**.
3. Retire ese permiso: en los ajustes del teléfono, busque «aplicaciones desconocidas», elija su navegador y desactívelo. Así ningún sitio podrá ofrecerle una aplicación de esta manera.
4. Abra **Workbench VPN**, busque el bloque **Internet abierto (Open internet)** y toque **Activar (Turn on)**.
5. Android avisa de que la aplicación podrá vigilar su tráfico. Lo dice de todas las VPN. Acepte. La aplicación muestra **Desbloqueo activado · sin servidor (Bypass is on · no server)**.
6. Abra el sitio que antes no se abría.

<!-- screenshot: ../assets/screenshots/open/android-on.png | alt: Workbench VPN en un teléfono dice: Bypass is on, no server (desbloqueo activado, sin servidor) -->

Esta forma oculta al filtro el nombre del sitio. Su dirección IP, el número de su conexión, sigue siendo la misma. Por eso algunos sitios necesitan además una clave.

## Añada una clave si un sitio sigue sin abrirse

1. Copie [la clave](i-have-a-key.es.md) en el teléfono.
2. Toque **Añadir enlaces o una suscripción (Add links or a subscription)**, después **Pegar del portapapeles (Paste from the clipboard)** y **Siguiente (Next)**. La aplicación muestra lo que ha encontrado. A la clave la llama «nodo» (node).
3. Toque **Añadir los nodos (Add the nodes)** y después **Activar (Turn on)**. La aplicación muestra **Conectado (Connected)**.

## Si no ha funcionado

- **El teléfono muestra una advertencia sobre el archivo.** «Desarrollador desconocido» es lo habitual en una aplicación que no viene de la tienda. Si el teléfono habla de un virus o dice que la aplicación es dañina, no siga y no desactive la protección.
- **El archivo no se instala.** En los ajustes, en **Información del teléfono**, compruebe que tiene Android 10 o posterior. ¿La versión es correcta? Apunte el mensaje y [pregúntenos](it-does-not-work.es.md).
- **Quiere ver qué está bloqueado.** Desactive el desbloqueo y toque **Probar el desbloqueo (Test the bypass)**. Prueba con YouTube, Discord e Instagram.
- **Hay otra VPN activada.** Android solo permite una. Desactive la otra.
- **La aplicación de su banco se niega a funcionar.** Toque **Desactivar (Turn off)** mientras la usa.
- **Solo se abren los bancos y las páginas del Estado.** Lea [Solo se abren algunos sitios permitidos](allowed-sites-only.es.md).
- **Se comporta de forma rara.** Por favor, [cuéntenos qué ha pasado](it-does-not-work.es.md). Así ayuda a arreglar la aplicación para los demás.
