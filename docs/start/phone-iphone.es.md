---
layout: guide
lang: es
title: "Conecte un iPhone"
description: "Pase una clave del ordenador a un iPhone escaneando un solo código."
entrance: open
order: 6
---

# Conecte un iPhone

[English](phone-iphone.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Necesita una versión posterior a la 3.3.3.** El número aparece al final de la página de la aplicación. Si en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases) no hay ninguna más nueva, estos botones todavía no están en la aplicación.
<!-- {% endcomment %} -->

**Un iPhone no se puede conectar sin [una clave](i-have-a-key.es.md).** Proxy Workbench no tiene una aplicación propia para iPhone. Su ordenador muestra un código, y una aplicación del App Store lo lee. Después el teléfono funciona sin el ordenador.

**El botón que necesita: Mostrar código QR**

## Qué hacer

1. En el iPhone, instale una aplicación de [la lista de abajo](#qué-aplicación-instalar). Compare el nombre del desarrollador: hay imitaciones.
2. En el ordenador, abra Proxy Workbench. Elija **Internet abierto**, después **El teléfono y otras personas** y **Conectar un teléfono**.
3. En **Aplicación del teléfono**, elija la misma aplicación en la lista de iPhone. En **Clave**, elija su clave.
4. Pulse **Mostrar código QR**. Aparece un cuadrado en blanco y negro.
5. Abra la aplicación en el teléfono, toque el signo más y elija escanear un código. Apunte con la cámara al cuadrado.
6. Active la conexión en esa aplicación. El iPhone pregunta si puede añadir una configuración de VPN. Permítalo.
7. Abra el sitio que antes no se abría.

<!-- screenshot: ../assets/screenshots/open/phone-qr.png | alt: El ordenador muestra un código QR con una clave para el teléfono -->

## Qué aplicación instalar

- **Hiddify Proxy & VPN**, del desarrollador Holistic Resilience. Gratis, escanea el código.
- **Happ - Proxy Utility**, del desarrollador Flyfrog LLC. Gratis, escanea el código.
- **Streisand**, del desarrollador ARCADIA ODYSSEY INC. Gratis, escanea el código.
- **Shadowrocket**, del desarrollador Shadow Launch Technology Limited. $2.99, escanea el código. También está en el App Store ruso.
- **Karing**, del desarrollador Supernova Nebula LLC. Gratis, la clave se pega a mano. También está en el App Store ruso.

Esto es lo que mostraban el App Store de Estados Unidos y el de Rusia el 22 de diciembre de 2026. El precio es el de Estados Unidos.

> El código es su clave. No se lo enseñe a desconocidos ni publique una foto de él. Estas aplicaciones las hacen otras personas, y este proyecto no las controla.

## Si no ha funcionado

- **No aparece ningún código.** Para Karing, el ordenador no lo muestra. Envíese la clave, por ejemplo por correo electrónico, y cópiela en el iPhone. En Karing, abra los ajustes, añada una configuración, pegue la clave, vuelva atrás y conéctese.
- **No tiene ordenador.** Copie la clave en el iPhone y péguela de la misma manera en una de estas aplicaciones.
- **En su App Store no está esta aplicación.** Elija otra de la lista.
- **Una aplicación gratis le pide dinero nada más abrirla.** Seguramente no es la correcta. Compare el desarrollador.
- **«Claves que esta aplicación no admite».** Elija otra aplicación u otra clave.
- **El teléfono se conecta, pero los sitios no se abren.** Pruebe otra clave. Si solo se abren los bancos y las páginas del Estado, lea [Solo se abren algunos sitios permitidos](allowed-sites-only.es.md).

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
