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

**El botón que necesita: Buscar**

## Qué hacer

1. Abra Proxy Workbench y elija **Fuentes** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Desactive **Todas las listas públicas**. Así la aplicación no añadirá nada de las listas públicas.
3. Abra **Más ajustes**. En **Añade tu propia lista**, pegue sus proxies, uno por línea. Tienen este aspecto: `203.0.113.5:8080` o `socks5://203.0.113.5:1080`. También puede pulsar **↑ Elegir archivo TXT**.
4. Elija **Prueba** a la izquierda.
5. Escriba la dirección de un sitio que tenga permiso para comprobar.
6. Pulse **Buscar**. La línea de abajo cuenta los proxies que funcionan.
7. Pulse **Copiar** para copiarlos o elija **Proxies** a la izquierda para ver la velocidad de cada uno.

![La página Fuentes: listas públicas agrupadas, cada una con un interruptor](../assets/screenshots/open/sources.webp)

## Proxies que falsifican sitios

Algunos proxies gratuitos muestran una copia falsa del sitio en lugar del sitio real, para leer lo que escribe. La aplicación los busca por sí sola: a cada proxy que abrió su sitio le pide los certificados de dos sitios conocidos. Si muestra certificados falsos, pasa a **Fallida** con el motivo «Falsifica sitios web: muestra un certificado falso». No lo use ni siquiera para sitios sin contraseña.

## Si no ha funcionado

- **Sus proxies tienen un usuario y una contraseña.** Esta lista no los admite. Use [Mi propio proxy](own-proxy.es.md) para conectarse a través de ellos o [Mis proxies](../proxies/personal.md) para comprobar muchos.
- **La aplicación se detuvo en 20.** En la página **Prueba**, abra **Más ajustes** y escriba en **Detener tras encontrar** cuántos proxies tiene su lista.
- **No se encontró ninguno.** Elija **Proxies** a la izquierda, abra **Más ajustes** y elija **Fallida** para ver los motivos. Si las líneas no indican el protocolo, abra **Más ajustes** en **Fuentes** y marque **Probar HTTP, SOCKS4 y SOCKS5 en las direcciones sin protocolo**.
- **Hay direcciones que no son suyas.** La aplicación recuerda lo que recopiló antes.
- **No se comprobaron todos a tiempo.** Esta comprobación rápida se detiene al cabo de tres minutos. Para una lista larga, use el formulario completo en **Más ajustes**, en la página **Prueba**. [El manual](../program/manual.en.md#check) lo explica.
- **Los nombres de la izquierda son distintos.** Está activado **Modo avanzado**. Púlselo arriba para volver a la vista sencilla que se explica en esta página.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
