---
layout: guide
lang: es
title: "Comprobar mi propia lista de proxies"
description: "Pegue su lista y vea qué proxies abren el sitio que necesita."
entrance: proxies
order: 13
---

# Comprobar mi propia lista de proxies

[English](check-my-list.md)

Tiene una lista de proxies y quiere saber cuáles abren el sitio que necesita.

**El botón que necesita: Buscar y comprobar**

## Qué hacer

1. Abra Proxy Workbench y elija **Fuentes** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download) (en inglés).
2. Desmarque **Cargar proxys de las fuentes**. Así la aplicación no añade nada de las listas públicas.
3. En **Añade tu propia lista**, pegue sus proxies, uno por línea. Tienen este aspecto: `203.0.113.5:8080` o `socks5://203.0.113.5:1080`. También puede pulsar **↑ Elegir archivo TXT**.
4. Elija **Escanear** a la izquierda y pulse **Inicio rápido**, si no está abierto ya.
5. En **¿Para qué necesitas el proxy?**, elija **Mi sitio web** y escriba la dirección de un sitio que tenga permiso para comprobar.
6. En **Detener tras encontrar**, escriba cuántos proxies tiene su lista. Si no lo hace, la aplicación se detiene al llegar a 20.
7. Pulse **Buscar y comprobar**. La línea de abajo cuenta los proxies que funcionan.
8. Pulse **Copiar** para llevárselos, o **Resultados** para ver la velocidad de cada uno.

![La página Fuentes: las listas públicas a la izquierda y su propia lista a la derecha](../assets/screenshots/sources-dark.png)

## Si no ha funcionado

- **Sus proxies tienen usuario y contraseña.** Esta lista no los acepta. Use [Mis proxies](../personal.md) (en inglés).
- **No se ha encontrado nada.** Abra **Resultados** y elija **Fallida** para ver los motivos. Si las líneas no indican el protocolo, marque **Probar HTTP, SOCKS4 y SOCKS5 en las direcciones sin protocolo** en **Fuentes**.
- **Hay direcciones que no son suyas.** La aplicación recuerda las que reunió antes.
- **No ha dado tiempo a comprobarlo todo.** Esta comprobación rápida se detiene a los tres minutos. Para una lista larga, use el formulario completo de la página **Escanear**. Lo explica [el manual](../manual.en.md#check) (en inglés).

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
