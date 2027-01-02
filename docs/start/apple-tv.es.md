---
layout: guide
lang: es
title: "Apple TV a través de una VPN"
description: "Configure una VPN en Apple TV (tvOS 17 o posterior) con una aplicación gratuita del App Store para su servidor, o use la pasarela doméstica en Linux sin instalar aplicaciones."
entrance: open
order: 20.8
---

# Apple TV a través de una VPN

[English](apple-tv.md)

Nuestra propia aplicación no funciona en Apple TV. Tiene dos opciones principales: instalar una aplicación VPN gratuita de terceros en Apple TV (tvOS 17 o posterior) donde añada su propio servidor o nuestra lista abierta, o ejecutar nuestra [pasarela doméstica](home-gateway.es.md) en un ordenador Linux conectado por cable sin instalar nada en Apple TV.

## 1. Aplicación gratuita del App Store en Apple TV (tvOS 17 o posterior)

### El mismo perfil de sing-box que en su iPhone o iPad

1. Instale [sing-box](https://apps.apple.com/app/sing-box-mt/id6785326793) desde el App Store en ambos dispositivos. Use tvOS 17 o posterior, iOS o iPadOS 15 o posterior y la misma versión de la aplicación en ambos dispositivos. Su disponibilidad depende de su App Store.
2. En el teléfono o la tableta, [añada el perfil con cambio automático](iphone-auto-switch.es.md). Puede escanear el código en **Teléfono y otros dispositivos → iPhone y Apple TV** en el ordenador. Guarde el perfil y compruebe que Auto Update esté activado.
3. Conecte ambos dispositivos a la misma red de casa. Para la transferencia, sing-box le pide desactivar la VPN en ambos dispositivos. Durante ese tiempo el tráfico puede ir directamente. Aplace la transferencia si necesita protección continua. Mantenga sing-box abierto en el teléfono o la tableta desbloqueados.
4. En sing-box en el Apple TV, elija New Profile → Import from iPhone or iPad → Select Device. Seleccione su dispositivo, confirme la solicitud en él y elija el perfil en el televisor. Si el dispositivo no aparece, compruebe el permiso de red local para sing-box y asegúrese de no estar en la red de invitados.
5. Seleccione el perfil importado en Apple TV, inicie la VPN, acepte el aviso de tvOS y abra la aplicación que quiera. Si pausó la VPN en el teléfono o la tableta, vuelva a activarla. El televisor ya puede conectarse sin teléfono ni ordenador. Para desconectar, desactive la VPN en sing-box en el televisor.

[Página oficial de sing-box](https://sing-box.sagernet.org/en/docs/clients/apple/) · [Importación en tvOS](https://sing-box.sagernet.org/en/docs/clients/apple/features/) · [Pantalla de selección de dispositivo](https://github.com/SagerNet/sing-box-for-apple/blob/dev/ApplicationLibrary/Views/Profile/ImportProfileView.swift)

### Otras aplicaciones gratuitas

Desde [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes), Apple TV HD y Apple TV 4K admiten aplicaciones VPN nativas. También puede probar estas aplicaciones gratuitas. Su disponibilidad depende de su App Store.

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), desarrollador Supernova Nebula LLC, tvOS 17.0 o posterior).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), desarrollador Flyfrog LLC, tvOS 17.6 o posterior).

Pasos:

1. Abra el App Store en Apple TV e instale **Karing** o **Happ - Proxy Utility for TV**. Compruebe el nombre del desarrollador para no instalar una imitación.
2. Prepare un enlace de [su propio servidor](i-have-a-key.es.md) o copie un enlace de lista de un país en la [página de servidores](https://proxyworkbench.com/servers.es.html).
3. Siga la pantalla de importación de la aplicación (desde el teléfono o una dirección web) para añadir su enlace al Apple TV.
4. Inicie la conexión y acepte el aviso de VPN de tvOS.

Los servidores gratuitos de la lista abierta pertenecen a desconocidos que ven qué sitios se abren: no inicie sesión en cuentas delicadas ni en el banco a través de ellos ([¿Es seguro?](is-it-safe.es.md)).

## 2. Pasarela doméstica en Linux (sin aplicación en Apple TV)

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
