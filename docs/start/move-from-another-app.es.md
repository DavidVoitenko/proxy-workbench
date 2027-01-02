---
layout: guide
lang: es
title: "Cambiarse desde otra aplicación VPN"
description: "Traiga enlaces de servidor compatibles, suscripciones y excepciones de sitios a Proxy Workbench."
entrance: both
order: 4.5
---

# Cambiarse desde otra aplicación VPN

[English](move-from-another-app.md)

Va a pasar a Proxy Workbench desde otra aplicación VPN o de proxy y quiere traer sus servidores y listas de sitios sin cortar su conexión.

**Qué se transfiere:** enlaces (`vless://`, `vmess://`, `ss://` —incluido Outline—, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, `vpn://` de AmneziaVPN), suscripciones `https://`, YAML de Clash/Mihomo, JSON de sing-box, JSON de Xray/V2Ray, JSON SIP008, archivos `.conf` de WireGuard/AmneziaWG, listas Base64 y `.pwopen`.

**Qué no se transfiere:** OpenVPN (`.ovpn`), IKEv2, SoftEther y aplicaciones VPN de pago cerradas que solo inician sesión con correo y contraseña. Si un proveedor ofrece un archivo `.conf` de WireGuard en su panel de cuenta, puede importar ese archivo en su lugar.

1. En su antigua aplicación (como Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard o AmneziaVPN), copie los enlaces de servidor o la URL de suscripción, o exporte el archivo de configuración. Mantenga las claves en privado.
2. Desconecte y cierre la antigua aplicación VPN para que las dos no interfieran ([Cómo desactivar o eliminar cualquier VPN](turn-off-vpn.es.md)).
3. Abra Proxy Workbench, vaya a **Internet** y pulse **Tengo mi propio proxy**.
4. Pegue sus enlaces o la suscripción `https://`, o pulse **Qué más puede usar → Abrir el archivo** para cargar un archivo `.conf`, YAML o JSON. En Android, abra **Más → Mi servidor o proxy**, y luego pegue el texto, o pulse **Escanear un código QR** o **Abrir un archivo**.
5. Pulse **Comprobar y conectar** (en Android, **Compruebe y conecte**). Si tenía excepciones para sitios que deben abrirse directamente (como su banco), añádalas en **Todas las opciones y ajustes → Elegir qué sitios pasan por la conexión → Todos excepto** ([Elija qué pasa por la VPN](whole-computer.es.md)).

## Si no ha funcionado

- **La aplicación no reconoce el archivo.** Nuestro motor no admite configuraciones `.ovpn`, IKEv2 ni SoftEther. Compruebe si su proveedor ofrece exportación VLESS, Shadowsocks o WireGuard.
- **Ningún servidor responde.** Asegúrese de que la VPN anterior esté completamente apagada y de que su clave no haya caducado ([Conecte su propio servidor](i-have-a-key.es.md)).
- **Trasladar Proxy Workbench a otro ordenador.** Use en su lugar [Cambiar de ordenador](new-computer.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
