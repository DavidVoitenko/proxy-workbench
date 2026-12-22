---
layout: guide
lang: es
title: "Compruebe su propia lista de proxies"
description: "Pegue su lista y vea qué proxies abren el sitio que necesita."
entrance: proxies
order: 21
---

# Compruebe su propia lista de proxies

[English](check-my-list.md)

Tiene una lista de proxies y quiere saber cuáles abren el sitio que necesita.

**El botón que necesita: Buscar y comprobar**

## Qué hacer

1. Abra Proxy Workbench y elija **Fuentes** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download).
2. Desmarque **Cargar proxys de las fuentes**. Así la aplicación no añadirá nada de las listas públicas.
3. En **Añade tu propia lista**, pegue sus proxies, uno por línea. Tienen este aspecto: `203.0.113.5:8080` o `socks5://203.0.113.5:1080`. También puede pulsar **↑ Elegir archivo TXT**.
4. Elija **Escanear** a la izquierda y pulse **Inicio rápido**, si aún no está abierto.
5. En **¿Qué necesita?**, elija **Mi sitio web** y escriba la dirección de un sitio que tenga permiso para comprobar.
6. Pulse **Buscar y comprobar**. La línea de abajo cuenta los proxies que funcionan.
7. Pulse **Copiar** para copiarlos o abra **Resultados** para ver la velocidad de cada uno.

![Página Fuentes: listas públicas a la izquierda y su propia lista a la derecha](../assets/screenshots/sources-dark.png)

## Si no ha funcionado

- **Sus proxies tienen un usuario y una contraseña.** Esta lista no los admite. Use [Mi propio proxy](own-proxy.es.md) para conectarse a través de ellos o [Mis proxies](../personal.md) para comprobar muchos.
- **La aplicación se detuvo en 20.** En **Detener tras encontrar**, escriba cuántos proxies tiene su lista.
- **No se encontró ninguno.** Abra **Resultados** y elija **Fallida** para ver los motivos. Si las líneas no indican el protocolo, marque **Probar HTTP, SOCKS4 y SOCKS5 para direcciones sin protocolo** en **Fuentes**.
- **Hay direcciones que no son suyas.** La aplicación recuerda lo que recopiló antes.
- **No se comprobaron todos a tiempo.** Esta comprobación rápida se detiene al cabo de tres minutos. Para una lista larga, use el formulario completo de la página **Escanear**. [El manual](../manual.en.md#check) lo explica.
