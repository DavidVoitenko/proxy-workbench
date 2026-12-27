---
layout: guide
lang: es
title: "Configure su propio servidor"
description: "Alquile un servidor pequeño y la aplicación lo convertirá en una VPN que nadie más usa."
entrance: expert
order: 31
---

# Configure su propio servidor

[English](own-server.md)

Esta guía es para usuarios con experiencia. Alquile un servidor pequeño en otro país y la aplicación lo configurará. Nadie más lo usa y toda la velocidad será para usted.

> **Esta guía es más difícil que las demás.** Tendrá que escribir dos comandos y pagar a una empresa de alojamiento, es decir, una empresa que alquila servidores. ¿Nunca ha abierto una terminal? Pida a alguien que sepa hacerlo que se siente a su lado.

**El botón que necesita: Configurar el servidor**

## Primero, alquile el servidor

1. Abra Terminal en un Mac o PowerShell en Windows. Escriba `ssh-keygen -t ed25519` y pulse Intro hasta que deje de preguntar. Se creará un archivo que le permitirá abrir el servidor en lugar de usar una contraseña. Si le pregunta si quiere sobrescribirlo, escriba `n`: ya tiene uno.
2. Escriba `cat ~/.ssh/id_ed25519.pub`. Verá una línea que empieza por `ssh-ed25519`. Cópiela.
3. Contrate el servidor más pequeño en el extranjero con **Debian** o **Ubuntu**. Consulte primero el precio mensual y pague por meses, no por años. Pegue la línea cuando el pedido le solicite una clave SSH.

## Después, deje que la aplicación lo configure

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las opciones y ajustes**, después **Para usuarios con experiencia** y **Configure su propio servidor**.
3. Pegue la dirección del servidor nuevo en **Dirección del servidor**. En **Archivo de clave SSH en este ordenador**, escriba `~/.ssh/id_ed25519`.
4. En **Sitio de camuflaje**, escriba la dirección de un sitio extranjero importante que se abra donde usted está. Las personas ajenas verán ese sitio en lugar de su servidor.
5. Pulse **Ver qué va a cambiar**. Compare la huella con la que aparece en la web de alojamiento. ¿Son distintas? Deténgase.
6. Pulse **Configurar el servidor** y espere hasta que aparezca **Hecho**.
7. Pulse **Conectar**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Lista de cambios en el servidor y su huella -->

**Una cosa que debe saber.** La empresa de alojamiento sabe quién paga, y la dirección puede bloquearse más adelante. El archivo `id_ed25519` permite acceder a su servidor: no se lo envíe nunca a nadie.

## Si no ha funcionado

- **«No se pudo trabajar con el servidor».** Compruebe la dirección. Algunas empresas usan otro nombre en lugar de `root`, por ejemplo, `ubuntu`: escríbalo en **Usuario**.
- **Solo le han dado una contraseña.** Abra la consola del servidor en la web de alojamiento e inicie sesión. Ejecute este comando sustituyendo `LINE` por la línea del paso 2: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **La web de alojamiento no muestra ninguna huella.** En la misma consola, ejecute `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **«Este sitio no sirve como camuflaje».** Escriba la dirección de otro sitio importante.
- **Funcionaba y luego dejó de hacerlo.** Pulse **Comprobar el servidor**. Si funciona, puede que hayan bloqueado su dirección: pida otra a la empresa de alojamiento.
- **Ya no lo necesita.** Pulse **Quitar del servidor**. Después elimine el servidor en la web de alojamiento o seguirá pagando.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
