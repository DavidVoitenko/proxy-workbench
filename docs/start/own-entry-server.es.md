---
layout: guide
lang: es
title: "Su propio servidor de entrada para una red con sitios aprobados"
description: "Pruebe una dirección antes de pagar más y conecte dos servidores para tener una sola salida."
entrance: expert
order: 32
---

# Su propio servidor de entrada para una red con sitios aprobados

[English](own-entry-server.md)

Lea primero [Solo se abren los sitios aprobados](allowed-sites-only.es.md): explica cuánto cuesta, quién sabrá quién es usted y por qué nadie puede garantizar el resultado.

Por ahora, la aplicación solo conoce los sitios aprobados de un país, y esta opción los necesita. En otros lugares, la primera comprobación no da una respuesta clara.

Necesita [su propio servidor en el extranjero](own-server.es.md) y dinero para un segundo servidor dentro del país, el servidor de entrada. La aplicación comprueba si la red permite el acceso a su dirección antes de continuar.

**El botón que necesita: Comprobar desde este ordenador**

## Qué hacer

Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download). Pulse **Todas las opciones y ajustes → Averiguar por qué no abre un sitio** y después **Aquí solo se abren algunos sitios**. La aplicación le guiará por siete pasos.

1. **Comprobar la red.** Desactive cualquier VPN y conecte el ordenador al [punto de acceso de su teléfono](allowed-sites-only.es.md#en-un-ordenador). Pulse **Comprobar desde este ordenador**.
2. **Un servidor en el extranjero.** Elija su servidor en el extranjero y pulse **Continuar**.
3. **A nombre de quién está el servidor.** Lea la advertencia. Continúe solo si la acepta: marque **Entiendo que el proveedor sabe quién soy** y pulse **Continuar**.
4. **Alquilar un servidor dentro del país.** Contrate el más barato, por horas. La aplicación muestra una línea que empieza por `ssh-ed25519`: péguela donde el pedido solicite una clave SSH. Escriba la dirección del servidor nuevo y pulse **Continuar**.
5. **Comprobar su dirección.** Vuelva a conectarse al punto de acceso del teléfono y pulse **Comprobar desde este ordenador**. Esta comprobación decide.
   - **Se puede acceder a la dirección.** Vaya al paso 6.
   - **No se puede.** Contrate primero una dirección nueva y luego elimine el servidor antiguo. De lo contrario, podrían asignarle otra vez la misma. Escriba la dirección nueva y pulse **Obtener otra dirección**.
6. **Configurar el servidor.** Conecte el ordenador a su internet habitual y pulse **Empezar a configurar**. Compare la huella con la que aparece en la web de alojamiento. ¿Coinciden? Pulse **Son iguales**, lea la lista de cambios y pulse **Configurar el servidor**.
7. **Comprobar los dos servidores juntos.** Vuelva a conectarse al punto de acceso y pulse **Comprobar desde este ordenador**. Cuando aparezca **Todo funciona**, pulse **Conectar**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: La aplicación indica si la red permite el acceso a la dirección del servidor de entrada -->

**Algo que debe saber.** Decida de antemano cuánto está dispuesto a perder. La aplicación suma lo que ha pagado para que vea cuánto ha gastado.

## Si no ha funcionado

- **Tres direcciones seguidas no pasaron la comprobación.** Pulse **Otro proveedor** o pare aquí. Seguir intentándolo en el mismo sitio rara vez ayuda.
- **No puede comprobar desde este ordenador.** **Pedírselo a alguien que esté allí** crea un enlace. Esa persona lo abre en su copia de la aplicación y le envía la respuesta.
- **Funcionaba y luego dejó de hacerlo.** Abra la misma sección y vuelva a comprobarlo. La aplicación indica cuál de los dos servidores no responde.
- **Si decide dejarlo.** Elimine ambos servidores en las webs de alojamiento o seguirá pagando.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
