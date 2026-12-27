---
layout: guide
lang: es
title: "Steam Deck: primera actualización y VPN en el modo juego"
description: "Actualice una Steam Deck nueva mediante una red con VPN y mantenga una VPN WireGuard activa en el modo juego sin modificar SteamOS."
entrance: open
order: 19.5
---

# Steam Deck: primera actualización y VPN en el modo juego

[English](steam-deck.md)

Una Steam Deck nueva no puede descargar su primera actualización en una red restringida o su VPN se corta al volver al modo juego.

## Primer inicio y actualización

La pantalla de configuración inicial no tiene campo de proxy y una zona Wi-Fi normal de Android no pasa por la VPN. Conecte la Steam Deck a una red que ya lleve VPN:

- Un [router con su propio servidor](home-router.es.md) o una [pasarela doméstica en Linux](home-gateway.es.md).
- Un ordenador Windows con Proxy Workbench, **Todo el ordenador** y la conexión compartida configurada para el punto de acceso (consulte [Xbox](xbox.es.md)).

Según la [guía de Valve](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28), los modelos LCD llegan en modo de almacenamiento de batería: conecte brevemente el cargador antes de encender la Deck.

## VPN en el modo juego

Si añade un perfil de WireGuard en el modo escritorio, este se guarda dentro de NetworkManager sin modificar los archivos del sistema de solo lectura de SteamOS ([Preguntas frecuentes de escritorio de Steam Deck](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. Pulse STEAM → Apagar → Cambiar al escritorio (el trackpad derecho mueve el ratón; STEAM + X abre el teclado).
2. Guarde un archivo WireGuard `.conf` de [su propio servidor](i-have-a-key.es.md) y cópielo en la Steam Deck.
3. Abra Configuración del sistema → Conexiones (o Red) → + → Importar conexión VPN, seleccione el archivo `.conf` y guarde.
4. Haga clic en Conectar en la nueva conexión VPN y compruebe que un sitio se abra en el navegador.
5. Haga doble clic en Volver al modo juego en el escritorio. Compruebe que la VPN siga activa tras cambiar de modo. No dé por hecho que sobrevivirá al reposo o a un reinicio. Para desactivarla, vuelva al modo escritorio y desconéctese.

Sin su propio servidor, puede configurar un proxy HTTP/HTTPS manual en los ajustes de red del modo escritorio usando la **Dirección** y el **Puerto** de [Compartir la VPN en Android](share-from-phone.es.md) o de un ordenador. Solo las aplicaciones que usan el proxy envían tráfico TCP por él. Los juegos en línea por UDP pueden exponer su dirección.

## Si no ha funcionado

- La VPN desapareció tras el reposo o una actualización. Cambie al modo escritorio y vuelva a conectar el perfil WireGuard guardado. No instale herramientas VPN mediante `pacman`, porque las actualizaciones de SteamOS borran los cambios del sistema.
- No hay internet tras dejar de compartir. Desactive el proxy manual en los ajustes de red del modo escritorio.
- La primera actualización se atasca. Pruebe con un adaptador Ethernet por cable conectado a un router con VPN o con un servidor más cercano.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
