---
layout: guide
lang: es
title: "VPN Gate y servidores públicos gratuitos"
description: "Proxy Workbench no incluye servidores de VPN Gate, y cómo conectarse en su lugar a nuestra propia lista de servidores gratuitos."
entrance: open
order: 42
---

# VPN Gate y servidores públicos gratuitos

[English](vpn-gate.md)

Está buscando servidores gratuitos mantenidos por voluntarios como [VPN Gate](https://www.vpngate.net/) (el proyecto de la Universidad de Tsukuba) o intenta abrir un archivo `.ovpn` de VPN Gate en Proxy Workbench.

Proxy Workbench **no** incluye servidores de VPN Gate y no puede abrir perfiles `.ovpn`, SoftEther, L2TP/IPsec ni MS-SSTP. En su lugar, utiliza su propio catálogo de servidores públicos gratuitos (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 y otros), actualizado cada 3 horas en la [página de servidores en vivo](https://proxyworkbench.com/servers.es.html).

1. Abra Proxy Workbench, vaya a **Internet** y pulse **Conectar**. Permita los servidores gratuitos una vez con **Entendido, conectar**.
2. ¿Necesita Japón u otro país? Pulse **País** (en Android: **Países**), escriba el nombre del país o `JP` y selecciónelo ([Elija un país](choose-country.es.md)).
3. Para ver qué países responden en este momento, consulte la [página de servidores](https://proxyworkbench.com/servers.es.html).
4. Si necesita específicamente los servidores SoftEther, OpenVPN o L2TP/IPsec de VPN Gate, descárguelos directamente de [vpngate.net](https://www.vpngate.net/) y use un cliente compatible con esos protocolos.

Tanto los servidores voluntarios de VPN Gate como nuestros servidores públicos gratuitos los gestionan desconocidos que pueden ver qué sitios abre. No los use nunca para contraseñas ni banca en línea ([¿Es seguro?](is-it-safe.es.md)).

## Si no ha funcionado

- **Se rechaza un archivo `.ovpn`.** Proxy Workbench no admite OpenVPN ni SoftEther. Use nuestros servidores gratuitos integrados o abra los archivos de configuración de VPN Gate en su cliente recomendado.
- **No hay ningún servidor que funcione en el país que quiere.** Pulse **Buscar más** (en Android: **Seguir buscando**) o elija un país cercano que responda ahora.
- **Necesita un servidor estable todos los días.** Los servidores públicos gratuitos aparecen y desaparecen; valore tener [su propio servidor](own-server.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
