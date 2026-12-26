---
layout: guide
lang: es
title: "Apple TV a través de una VPN"
description: "Configure una VPN en Apple TV (tvOS 17 o posterior) con una app gratis del App Store para su servidor, o use la pasarela doméstica en Linux sin instalar apps."
entrance: open
order: 20.8
---

# Apple TV a través de una VPN

[English](apple-tv.md)

Nuestra propia aplicación no funciona en Apple TV. Tiene dos opciones principales: instalar una aplicación VPN gratuita de terceros en Apple TV (tvOS 17 o posterior) donde añada su propio servidor o nuestra lista abierta, o ejecutar nuestra [pasarela doméstica](home-gateway.es.md) en un ordenador Linux conectado por cable sin instalar nada en Apple TV.

## 1. Aplicación gratis del App Store en Apple TV (tvOS 17 o posterior)

Desde [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes), Apple TV HD y Apple TV 4K admiten aplicaciones VPN nativas. Estas aplicaciones cliente son gratis en el App Store y sin compras integradas (comprobado en la tienda de EE. UU.; son ajenas a este proyecto y su disponibilidad depende del país de su cuenta de Apple):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), desarrollador Supernova Nebula LLC, tvOS 17.0 o posterior).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), desarrollador Flyfrog LLC, tvOS 17.6 o posterior).

Pasos:

1. Abra el App Store en Apple TV e instale **Karing** o **Happ - Proxy Utility for TV**. Compruebe el nombre del desarrollador para no instalar una imitación.
2. Prepare un enlace de [su propio servidor](i-have-a-key.es.md) o copie un enlace de lista de un país en la [página de servidores](https://proxyworkbench.com/servers.es.html).
3. Siga la pantalla de importación de la aplicación (desde el teléfono o una dirección web) para añadir su enlace al Apple TV.
4. Inicie la conexión y acepte el aviso de VPN de tvOS.

Los servidores gratuitos de la lista abierta pertenecen a desconocidos que ven qué sitios se abren: no inicie sesión en cuentas delicadas ni en el banco a través de ellos ([¿Es seguro?](is-it-safe.es.md)).

## 2. Pasarela doméstica en Linux (sin app en Apple TV)

Funciona en cualquier modelo de Apple TV, incluidos los antiguos, sin cambiar el router. Necesita un ordenador Linux siempre encendido, conectado al router con cable Ethernet y ejecutando Docker. Compruebe primero [si le servirá](home-gateway.es.md#me-sirve-este-método).

1. Inicie el contenedor y ejecute el comando `steps` de [VPN para toda la casa](home-gateway.es.md#configuración).
2. En Apple TV abra **Ajustes → Red** y elija su conexión **Wi-Fi** o **Ethernet**.
3. Abra **Configurar IP**, elija **Manual** e introduzca la dirección IP del dispositivo, la máscara de subred y el router (dirección del contenedor) que muestra `steps`.
4. Abra **Configurar DNS**, elija **Manual** e introduzca la dirección del contenedor.
5. Desactive IPv6 en los ajustes del router para que el tráfico no se salte la pasarela, que solo usa IPv4 ([compruebe IPv6](home-gateway.es.md#compruebe-ipv6)).

Para devolver Apple TV a internet normal, cambie **Configurar IP** y **Configurar DNS** de nuevo a **Automático**.

## Otras opciones

- **Duplicación de pantalla completa con AirPlay:** active la VPN en un Mac, iPhone o iPad y duplique toda la pantalla en Apple TV ([AirPlay de Apple](https://support.apple.com/en-us/102661)). El botón AirPlay dentro de un reproductor de vídeo se salta la VPN porque Apple TV descarga el vídeo por sí solo.
- **Cable HDMI o router:** conecte un ordenador por HDMI o configure un [router con su propio servidor](tv-console-router.es.md#para-usuarios-con-experiencia-un-router).

Los modelos domésticos de Apple TV no tienen menú de proxy manual en los ajustes de Wi-Fi; los proxies manuales en tvOS requieren perfiles de configuración MDM.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
