---
layout: guide
lang: es
title: "VPN gratis para Windows sin registro"
description: "Instale Proxy Workbench en Windows 10 u 11 sin cuenta ni anuncios, compruebe el archivo y conéctese con un botón."
entrance: open
order: 61
---

# VPN gratis para Windows sin registro

[English](free-vpn-windows.md)

Proxy Workbench es una VPN gratuita y de código abierto para Windows 10 y 11 (64 bits) sin cuenta, sin anuncios y sin documentos. Pulse **Conectar** y la aplicación busca un servidor o proxy que funcione, manteniendo los ajustes del navegador fáciles de restaurar.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.es.html">Descargar Proxy Workbench</a></p>

## Cómo conectarse en Windows

1. Descargue el instalador para Windows (o el archivo portable) desde la [página de descarga](https://proxyworkbench.com/download.es.html) y compare su suma SHA-256 antes de abrirlo. También puede usar PowerShell: `irm https://proxyworkbench.com/install.ps1 | iex` ([detalles en un comando](connect.es.md#one-command)).
2. Ejecute el archivo. Si Windows muestra «Windows protegió su PC», pulse **Más información** y **Ejecutar de todas formas** ([por qué avisa](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Abra Proxy Workbench, elija **Internet** a la izquierda y pulse **Conectar**.
4. Lea el aviso inicial sobre servidores gratuitos: los gestionan desconocidos y ven qué sitios abre. Pulse **Entendido, conectar**, o **Solo sin servidores ajenos** para omitirlos.
5. Espere a ver **Está conectado** o **Activado, sin servidor**. Para aplicaciones fuera del navegador, active [**Todo el ordenador**](whole-computer.es.md). Pulse **Desconectar** cuando termine.

Los servidores gratuitos pertenecen a desconocidos: sirven para páginas públicas y vídeo, no para contraseñas, banca ni documentos de trabajo ([¿Es seguro?](is-it-safe.es.md)). El código fuente está abierto bajo AGPL-3.0-only.

## ¿Por qué avisa Windows SmartScreen sobre el instalador?

La versión de Windows aún no tiene una firma de editor de pago, así que SmartScreen muestra «Editor desconocido» incluso para el archivo auténtico. Compruebe primero la suma SHA-256 en la página de descarga y nunca desactive Smart App Control ni los avisos del antivirus.

## ¿Funciona en Windows 7 o con Smart App Control?

Proxy Workbench no funciona en Windows 7; un PC antiguo puede usar la conexión compartida de un ordenador más nuevo en la misma red doméstica ([guía de Windows 7](windows-7.es.md)). Smart App Control bloquea las aplicaciones sin firmar, así que manténgalo activado y use otro ordenador o un [teléfono Android](phone-android.es.md).

## ¿Puedo enviar solo un programa de Windows por la VPN?

Sí. En **Todas las opciones y ajustes → Elegir qué sitios pasan por la conexión → Programas**, elija **Solo estos programas por la VPN**, añada el programa y active **Todo el ordenador, todos los programas (VPN)** ([detalles](one-program.es.md)).

## Si no ha funcionado

- **El antivirus elimina `mihomo-`.** Es el componente de red de código abierto incluido en la aplicación. Siga [los pasos exactos](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) en lugar de desactivar el antivirus.
- **Solo el navegador usa la VPN.** Active [**Todo el ordenador**](whole-computer.es.md) y confirme el diálogo de permiso de Windows.
- **Sin internet tras un fallo.** Vuelva a abrir Proxy Workbench para que restaure sus ajustes de proxy o lea [Arreglar internet tras una VPN](fix-internet.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
