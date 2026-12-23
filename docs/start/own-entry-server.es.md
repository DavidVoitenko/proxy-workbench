---
layout: guide
lang: es
title: "Su propio servidor de entrada para una red con sitios permitidos"
description: "Compruebe una dirección antes de seguir pagando y después una dos servidores en una sola salida."
entrance: open
order: 10
---

# Su propio servidor de entrada para una red con sitios permitidos

[English](own-entry-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Necesita una versión posterior a la 3.3.3.** El número aparece al final de la página de la aplicación. Si en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases) no hay ninguna más nueva, estos botones todavía no están en la aplicación.
<!-- {% endcomment %} -->

Lea primero [Solo se abren algunos sitios permitidos](allowed-sites-only.es.md): allí se explica cuánto cuesta esto, quién sabrá que es usted y por qué nadie puede garantizar el resultado.

Necesita [la clave de un servidor en el extranjero](own-server.es.md) y dinero para un segundo servidor dentro del país. Antes de que usted siga adelante, la aplicación comprueba si la red deja pasar la dirección de ese segundo servidor.

**El botón que necesita: Comprobar desde este ordenador**

## Qué hacer

Elija **Internet abierto**, después **¿Por qué no se abre este sitio?** y **Aquí solo se abren algunos sitios**. La aplicación le guía en siete pasos.

1. **Comprobar la red.** Apague cualquier VPN y conecte el ordenador al [internet compartido de su teléfono](allowed-sites-only.es.md#compruebe-esto-primero). Pulse **Comprobar desde este ordenador**.
2. **Un servidor en el extranjero.** Elija la clave de su servidor en el extranjero y pulse **Continuar**.
3. **A nombre de quién está el servidor.** Lea la advertencia. Siga solo si lo acepta: marque **Entiendo que el proveedor sabe quién soy** y pulse **Continuar**.
4. **Alquilar un servidor dentro del país.** Contrate el más barato, por horas. La aplicación muestra una línea que empieza por `ssh-ed25519`: al hacer el pedido, péguela donde le pidan una clave SSH. Escriba en la aplicación la dirección del servidor nuevo y cuánto ha pagado, y pulse **Continuar**.
5. **Comprobar su dirección.** Conéctese otra vez al internet del teléfono y pulse **Comprobar desde este ordenador**. Esta comprobación es la que decide.
   - **La dirección se abre.** Vaya al paso 6.
   - **No se abre.** Pida primero una dirección nueva y solo después borre el servidor viejo. Si no, puede que le den la misma otra vez. Luego escriba la dirección nueva y pulse **Tomar otra dirección**.
6. **Configurar el servidor.** Conecte el ordenador a su internet habitual y pulse **Empezar a configurar**. Compare la huella con la que aparece en la web de la empresa de alojamiento. ¿Es la misma? Pulse **Son iguales**, lea la lista de cambios y pulse **Configurar el servidor**.
7. **Comprobar los dos servidores juntos.** Vuelva al internet del teléfono y pulse **Comprobar desde este ordenador**. Cuando vea **Todo funciona**, pulse **Conectar**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: La aplicación muestra si la red deja pasar la dirección del servidor de entrada -->

La aplicación suma lo que ha pagado, así que siempre ve cuánto lleva gastado.

## Si no ha funcionado

- **Tres direcciones seguidas no han pasado.** Elija **Otro proveedor** o déjelo aquí. Seguir probando con la misma empresa rara vez ayuda.
- **No puede comprobar desde este ordenador.** El botón **Pedírselo a alguien que esté allí** crea un enlace. Esa persona lo abre en su propia aplicación y le envía la respuesta.
- **Funcionaba y ha dejado de funcionar.** Abra la misma sección y compruebe otra vez. La aplicación dice cuál de los dos servidores no responde.
- **Ha decidido dejarlo.** Borre los dos servidores en las webs de las empresas de alojamiento, o seguirá pagando.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
