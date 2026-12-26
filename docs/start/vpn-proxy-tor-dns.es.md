---
layout: guide
lang: es
title: "Qué elegir: proxy, VPN, Tor o DNS"
description: "Qué es una VPN, qué ve su proveedor y qué oculta cada opción frente al proveedor, al sitio y al dueño del servidor."
entrance: open
order: 4.5
---

# Qué elegir: proxy, VPN, Tor o DNS

[English](vpn-proxy-tor-dns.md)

## Qué es una VPN y qué ve el proveedor

Una VPN es un camino cifrado desde su dispositivo hasta otro ordenador, el servidor. Los sitios se abren desde allí. Su proveedor de internet ve que usted se conecta al servidor, cuándo lo hace y cuántos datos pasan, pero no qué sitios abre. Eso lo ve el dueño del servidor. Así que una VPN no le hace invisible: traslada la confianza del proveedor al dueño del servidor.

<!-- who-sees -->

## Qué queda oculto para cada uno

| Opción | Ante el proveedor: qué sitios abre | Ante el sitio: su dirección | Ante el dueño del servidor |
| --- | --- | --- | --- |
| Proxy | Normalmente no queda oculto | Oculta, en el programa que lo usa | Ve su dirección y los sitios |
| VPN | Oculto | Oculta | Ve su dirección y los sitios |
| Tor | Oculto | Oculta | Ningún dueño ve ambas cosas |
| DNS cifrado | Solo las consultas: el proveedor suele poder deducir el sitio | No queda oculta | El servicio DNS ve su dirección y los nombres que consulta |

**Proxy.** Es un intermediario para un solo programa, por ejemplo el navegador. La mayoría de los proxies gratuitos no cifran nada, así que su proveedor también ve los sitios.

**VPN.** Lleva el navegador, o todo el ordenador, a través de un servidor. Las llamadas en el navegador y algunos programas pueden saltársela si no está cubierto [todo el ordenador](whole-computer.es.md).

**Tor.** Pasa la conexión por varios servidores de distintas personas. Es lento. Su proveedor puede ver que usa Tor, y muchos sitios desconfían de sus direcciones. El último servidor ve el sitio, pero no su dirección. [Tor en la aplicación](../vpn/tor-and-warp.md).

**DNS cifrado.** Solo oculta la pregunta «¿cuál es la dirección de este sitio?» y evita que la alteren. Ayuda frente a bloqueos sencillos, pero no es una VPN.

Con cualquiera de estas opciones, el sitio sabe quién es usted en cuanto inicia sesión. Con `https://`, el dueño del servidor ve el nombre del sitio, pero no lo que usted lee ni escribe. Los servidores gratuitos pertenecen a desconocidos: nada de bancos ni contraseñas a través de ellos. Más información: [¿Es seguro?](is-it-safe.es.md)

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
