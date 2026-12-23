---
layout: guide
lang: es
title: "Configure su propio servidor"
description: "Alquile un servidor pequeño en el extranjero, y la aplicación lo convertirá en su salida privada."
entrance: open
order: 8
---

# Configure su propio servidor

[English](own-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Necesita una versión posterior a la 3.3.3.** El número aparece al final de la página de la aplicación. Si en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases) no hay ninguna más nueva, estos botones todavía no están en la aplicación.
<!-- {% endcomment %} -->

Usted alquila un servidor pequeño en otro país, y la aplicación lo configura. Nadie más lo usa.

> **Esta guía es más difícil que las demás.** Tiene que escribir dos comandos y pagar a una empresa de alojamiento, que es la que alquila servidores. ¿Nunca ha abierto un terminal? Pida a alguien que sí lo haya hecho que se siente a su lado.

**El botón que necesita: Configurar el servidor**

## Qué hacer

1. Abra Terminal en un Mac o PowerShell en Windows. Escriba `ssh-keygen -t ed25519` y pulse Intro hasta que deje de preguntar. Así se crea un archivo de clave que sustituye a la contraseña. Si pregunta si quiere sobrescribir el archivo, escriba `n`: ya tiene uno.
2. Escriba `cat ~/.ssh/id_ed25519.pub`. Verá una línea que empieza por `ssh-ed25519`. Cópiela.
3. Contrate en el extranjero el servidor más pequeño con **Debian** o **Ubuntu**. Mire antes el precio al mes y averigüe si la empresa acepta su tarjeta. Pague por meses, no por años. Al hacer el pedido, pegue la línea donde le pidan una clave SSH.
4. En Proxy Workbench, elija **Internet abierto**, después **Más**, al final, y **Tu propio servidor**.
5. Pegue la dirección del servidor nuevo en **Dirección del servidor**. En **Archivo de clave SSH en este ordenador**, escriba `~/.ssh/id_ed25519`.
6. En **Sitio de camuflaje**, escriba un sitio extranjero grande que se abra donde usted está. Los extraños verán ese sitio en lugar de su servidor.
7. Pulse **Ver qué va a cambiar**. Verá una lista de cambios y la huella del servidor.
8. Compare la huella con la que aparece en la web de la empresa de alojamiento. ¿Es distinta? No siga.
9. Pulse **Configurar el servidor** y espere a que aparezca **Listo**.
10. Pulse **Conectar** arriba.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: La lista de cambios en el servidor y su huella -->

- El archivo `id_ed25519` abre su servidor. No se lo envíe nunca a nadie.
- La empresa de alojamiento sabe quién paga el servidor.
- Una dirección se puede bloquear más adelante, y nadie puede prometer lo contrario.

## Si no ha funcionado

- **«No se pudo trabajar con el servidor».** Revise la dirección. Algunas empresas usan otro nombre en lugar de `root`, por ejemplo `ubuntu`: escríbalo en **Usuario**.
- **Solo le han dado una contraseña.** Abra la consola del servidor en la web de la empresa de alojamiento e inicie sesión. Ejecute este comando con su línea del paso 2 en lugar de `LINE`: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **La web de la empresa no muestra ninguna huella.** En la misma consola, ejecute `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **«Este sitio no sirve como camuflaje».** Escriba otro sitio grande.
- **Funcionaba y ha dejado de funcionar.** Pulse **Comprobar el servidor**. Si el servidor funciona, puede que hayan bloqueado su dirección: pida otra a la empresa de alojamiento.
- **Ya no lo necesita.** Pulse **Quitar del servidor**. Después borre el servidor en la web de la empresa de alojamiento, o seguirá pagando.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
