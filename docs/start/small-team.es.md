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
2. Para hasta diez personas con una dirección IPv4 compartida en un servidor Linux dedicado, ejecute el comando de equipo paso a paso ([Un servidor Linux sin pantalla](../vpn/linux-server.md#team-server-for-up-to-ten-people)). Mantiene el acceso compartido desactivado hasta que indique `--confirm`, admite hasta tres dispositivos por persona, muestra los límites de tráfico diario, la velocidad y la caducidad, y permite actualizar los límites (`limits`) o mostrar una unidad `systemd` (`service`) sin modificar el sistema.
3. Para compartir desde su ordenador en su lugar, abra **Internet → Todas las opciones y ajustes → Para usuarios con experiencia → Comparta su conexión a internet**, defina el número de invitados (hasta 20), el tráfico diario por persona y los días (de 1 a 365), revise antes los puertos abiertos y envíe a cada persona su propia invitación ([Dar acceso a otros](../vpn/access-for-others.md)). Los sitios que abran los invitados verán su dirección IP. Para suscripciones privadas por dispositivo (hasta 32 concesiones activas, de 60 s a 90 días), use [Concesiones de dispositivo](../vpn/vpn-grants.md). Para acceso de solo lectura por API v1 a grupos o colecciones, use [Acceso de equipo](../gateway/team-access.md).
4. Revoque todo de una sola vez cuando alguien se vaya. Vincule una sola vez los ID de concesión y los ID de claves API de invitado de cada persona con `team bind <member> <id>`. Cuando alguien deje el equipo, revise primero lo que se va a cerrar con `team leave <member>` y confirme con `team leave <member> --confirm`: revoca todos sus dispositivos en el servidor, elimina sus antiguos archivos privados de invitación, revoca las concesiones de dispositivo y claves API de invitado vinculadas, y muestra por separado las listas `closed` y `failed`. Si comparte desde el ordenador, pulse **Desactivar** en la fila de esa persona (puede que los invitados con Hysteria 2 tengan que volver a conectarse).
5. Si lo necesita, use el inicio de sesión con cuenta de trabajo (OIDC) para la API HTTP. Copie el ejemplo listo para usar de [examples/team-oidc/](../../examples/team-oidc/compose.oidc.yml) (`oauth2-proxy` + `Caddy`): el contenedor de la API permanece en una red Docker solo interna, sin puertos publicados, y al desactivar una cuenta de trabajo el acceso se cierra en la siguiente comprobación de `OIDC_COOKIE_REFRESH` (15 minutos por defecto). Este ejemplo solo protege el acceso HTTP/API; para los túneles VPN, dé de baja a la persona con `team leave` o gestione los dispositivos mediante su propia red Headscale/Tailscale ([Usar un nodo de salida personal de Tailscale](../gateway/tailnet-exit.md)).
6. Rote las claves estáticas compartidas. Revocar una suscripción detiene futuras descargas, pero no puede eliminar una clave estática de servidor ya guardada en un dispositivo antiguo. Reemplace esa clave en su servidor.
7. Separe las cuentas de los clientes de la agencia (con permiso del cliente). Guarde el proxy dedicado de cada cliente en **Mis proxies**, o cree un puerto TCP local por cliente en **Pasarela rotativa → Puertos de grupo** ([Puertos de grupo](../gateway/group-ports.md)).
8. Vincule cada puerto de cliente a su propio perfil de navegador. Exporte los puertos para la extensión del navegador ([Grupos de navegador](../gateway/browser-groups.md)) o envíelos a perfiles separados con **A un navegador antidetect** ([Navegadores antidetect](../gateway/antidetect.md)).

## Si no ha funcionado

Si su proveedor bloquea las conexiones entrantes para compartir, considere usar [su propio servidor](own-server.es.md). Los puertos de grupo empiezan apagados tras reiniciar la aplicación, así que vuélvalos a iniciar cuando los necesite. Si un antiguo compañero sigue conectándose, asegúrese de que no quedara copiada ninguna clave estática separada en su dispositivo.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
