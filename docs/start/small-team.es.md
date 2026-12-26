---
layout: guide
lang: es
title: "Oficina pequeña, bajas de personal y perfiles de clientes"
description: "Comparta el acceso hasta para diez personas, revóquelo cuando alguien se vaya y mantenga separadas las cuentas de clientes."
entrance: expert
order: 34
---

# Oficina pequeña, bajas de personal y perfiles de clientes

[English](small-team.md)

Dirige un equipo pequeño o una agencia y necesita invitar hasta a diez personas, cortar el acceso cuando alguien se vaya y mantener separadas las cuentas de los clientes.

1. Prepare primero servidores de confianza. Revise la licencia y las normas del lugar de trabajo ([¿Puedo usar Proxy Workbench en el trabajo?](use-at-work.es.md)). Use [su propio servidor](own-server.es.md) o proxies de pago propiedad del equipo, nunca servidores gratuitos de desconocidos para datos de trabajo.
2. Invite hasta a diez personas con límites y fecha de caducidad. En **Internet → Todas las opciones y ajustes → Para usuarios con experiencia → Comparta su conexión a internet**, defina el número de invitados (hasta 20), el tráfico diario por persona y los días (de 1 a 365), revise los puertos abiertos y envíe a cada persona su propia invitación ([Dar acceso a otros](../vpn/access-for-others.md)). Los sitios que abran los invitados verán su dirección IP. Para suscripciones privadas por dispositivo (hasta 32 concesiones activas, de 60 s a 90 días), use [Concesiones de dispositivo](../vpn/vpn-grants.md). Para acceso de solo lectura por API v1 a grupos o colecciones, use [Acceso de equipo](../gateway/team-access.md).
3. Revoque el acceso cuando alguien se vaya. En **Comparta su conexión a internet**, pulse **Desactivar** en la fila de esa persona para que el resto siga trabajando (los invitados con Hysteria 2 pueden tener que volver a conectarse). Para suscripciones por dispositivo, abra **Fuentes → Gestionar el acceso a dispositivos** y elija **Revocar el acceso** (o ejecute `vpn-grants revoke`). Para claves de API, ejecute `team-access revoke --key-id <ID>`.
4. Rote las claves estáticas compartidas. Revocar una suscripción detiene futuras descargas, pero no puede eliminar una clave estática de servidor ya guardada en un dispositivo antiguo. Reemplace esa clave en su servidor.
5. Separe las cuentas de los clientes de la agencia (con permiso del cliente). Guarde el proxy dedicado de cada cliente en **Mis proxies**, o cree un puerto TCP local por cliente en **Pasarela rotativa → Puertos de grupo** ([Puertos de grupo](../gateway/group-ports.md)).
6. Vincule cada puerto de cliente a su propio perfil de navegador. Exporte los puertos para la extensión del navegador ([Grupos de navegador](../gateway/browser-groups.md)) o envíelos a perfiles separados con **A un navegador antidetect** ([Navegadores antidetect](../gateway/antidetect.md)).

## Si no ha funcionado

Si su proveedor bloquea las conexiones entrantes para compartir, considere usar [su propio servidor](own-server.es.md). Los puertos de grupo empiezan apagados tras reiniciar la aplicación, así que vuélvalos a iniciar cuando los necesite. Si un antiguo compañero sigue conectándose, asegúrese de que no quedara copiada ninguna clave estática separada en su dispositivo.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
