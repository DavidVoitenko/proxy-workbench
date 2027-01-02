---
layout: guide
lang: es
title: "Ayude a otros a llegar a internet"
description: "Ejecute un asistente Snowflake para Tor desde Proxy Workbench con límites diarios y horarios."
entrance: expert
order: 33.5
---

# Ayude a otros a llegar a internet

[English](help-others-connect.md)

Tiene acceso libre a internet y quiere ayudar a personas en redes restringidas a conectarse a Tor sin que los sitios web vean su dirección IP.

1. Instale `snowflake-proxy` del Tor Project. Siga la [guía de instalación independiente de Snowflake](https://community.torproject.org/relay/setup/snowflake/). Si prefiere no instalar un programa aparte, puede usar la extensión de navegador de [Snowflake](https://snowflake.torproject.org/). Los demás pasos son para el programa independiente.
2. Abra la página del asistente en Proxy Workbench. Vaya a **Internet → Todas las opciones y ajustes → Con otras personas → Ayudar a personas que no conoce**.
3. Seleccione el archivo del programa. Si Proxy Workbench no encontró `snowflake-proxy` automáticamente, pulse **Elegir…** y seleccione el archivo. Si aún no lo tiene, la sección muestra **Abrir el sitio de Snowflake**.
4. Elija límites. Escriba **Personas a la vez** (de 1 a 100), un límite opcional de **Tráfico al día, MB** y un horario local opcional (**Desde qué hora** y **Hasta qué hora**). Deje desmarcadas las casillas de batería y red de pago por datos para que se pause automáticamente.
5. Revise los avisos y actívelo. Pulse **Ver qué va a cambiar**, lea los avisos (las personas a las que ayuda y el Tor Project ven su dirección IP; los sitios web ven un servidor de salida de Tor; las subidas pueden ir más lentas), marque **He leído esto y quiero ayudar** y pulse **Empezar a ayudar**.
6. Deténgalo o cambie los límites en cualquier momento. Pulse **Dejar de ayudar** para pausar y editar los ajustes. Para ayudar a un amigo directamente o pasar la aplicación sin internet, vea [Compartir su internet con alguien cercano](help-relatives.es.md) y [Pasar la aplicación sin internet](without-internet.es.md).

## Si no ha funcionado

Asegúrese de haber elegido el archivo ejecutable `snowflake-proxy`. Rellene ambos campos de hora o déjelos vacíos para ayudar las 24 horas. Un NAT estricto o un cortafuegos pueden bloquear estos puentes; vea más opciones en [Dar acceso a otros](../vpn/access-for-others.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
