---
layout: guide
lang: es
title: "Preparar un archivo de router para su propio servidor VPN"
description: "Cree un perfil WireGuard para seis familias de routers o un perfil VLESS para OpenClash. Compruebe el archivo sin conexión y guarde una forma de volver atrás."
entrance: open
order: 34.1
---

# Preparar un archivo de router para su propio servidor VPN

[English](home-router.md)

Necesita [su propio servidor](own-server.es.md) y un perfil de cliente aparte para el router. No reutilice el mismo perfil de cliente WireGuard en un teléfono al mismo tiempo. No cargue listas públicas gratuitas en el router. El comando lee un archivo local y no puede verificar quién es el dueño del servidor.

## Preparar el archivo

1. **Guarde primero una copia de seguridad en su ordenador.** Anote el DNS actual, las rutas, las reglas de dispositivos y los ajustes VPN. Mantenga una conexión por cable al router durante la prueba. Use un nombre de perfil nuevo.
2. En Linux o macOS con Proxy Workbench instalado, guarde su perfil personal como `input.conf` en una carpeta local privada. El límite es de 16 KiB. Use un archivo normal y no ponga la clave en la línea de comandos.
3. Elija un nombre de la primera columna de abajo. Por ejemplo, para Keenetic ejecute

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. Abra `router-kit/steps.txt` antes de importar. El programa revisa el perfil sin conexión, crea el archivo de importación con permisos `0600` y deja el router intacto. Use una carpeta nueva cada vez. Mantenga privadas la carpeta y la copia de seguridad.

WireGuard requiere un archivo de cliente estándar con una interfaz, un peer, una dirección IPv4 y `AllowedIPs = 0.0.0.0/0`. Si incluye una dirección IPv6, añada también `::/0`. Un perfil solo IPv4 también puede incluir `::/0` para evitar que el tráfico IPv6 salga del túnel. Se rechazan scripts, dominios de búsqueda, AmneziaWG y rutas solapadas. El programa genera un `home.conf` limpio y lo vuelve a analizar. Compruebe si su modelo admite IPv6, DNS y campos adicionales antes de importar.

VLESS es para `openwrt` con [OpenClash](https://github.com/vernesong/OpenClash) y un núcleo Mihomo compatible. Guarde un único enlace VLESS con verificación de certificado TLS o Reality en el archivo de entrada. El comando genera `home.yaml`. En OpenClash use **Config Manage → Upload**. Revise sus ajustes de enrutamiento y DNS antes de activarlo. Es un paquete aparte para OpenWrt. Ninguna otra opción de la tabla acepta VLESS en este comando.

## Dónde importar WireGuard

Use la guía del fabricante para su modelo. Si falta el cliente indicado o la opción de importar, deténgase aquí.

| Nombre | Importación y enrutamiento |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) con [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). En Network → Interfaces añada una interfaz WireGuard VPN llamada `pwhome`. Use Load configuration. Revise la zona del cortafuegos, el reenvío y Route Allowed IPs. Una ruta predeterminada puede afectar a toda la casa. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) con WireGuard. En Other connections → WireGuard seleccione Import from a file. Revise el [acceso a internet por el túnel](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) y las prioridades de conexión. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) con `wg-import config-file`. Suba `home.conf` en Files y ejecute el comando de importación de `steps.txt`. Borre el archivo subido después de importar. Revise la dirección de la interfaz, las rutas, el cortafuegos y el source NAT. Importar por sí solo no enruta el televisor. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) con WireGuard Client. En VPN → VPN Client elija WireGuard, importe el archivo y defina la regla del dispositivo en VPN Director. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). En VPN → WireGuard Client añada un perfil manualmente y suba el archivo. Elija el perfil y los dispositivos en VPN Dashboard. |
| `fritzbox` | [FRITZ!OS con importación WireGuard de proveedor](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). En Internet → Permit Access → VPN (WireGuard) añada una conexión de red. Elija una configuración existente para el lado remoto e importe el archivo. Compruebe qué dispositivos la usarán. |

## Comprobar y deshacer

Antes de activarlo, revise el DNS, IPv6 y la opción para bloquear el tráfico si cae el túnel. De lo contrario, el router podría enviar tráfico directamente. Si es posible, empiece con un solo dispositivo. [Compruebe su dirección](check-connection.es.md) y confirme que una página nueva deja de cargarse al desconectar el servidor VPN.

Para deshacerlo, quite su nueva regla de dispositivo, desactive y elimine el nuevo perfil y restaure las rutas, el cortafuegos y el DNS originales. En OpenWrt, `ifdown pwhome` detiene solo la interfaz creada con ese nombre. En OpenClash, deténgalo y restaure su archivo y modo anteriores. En MikroTik, revise el nombre de la interfaz antes de desactivarla. Restaurar la copia de seguridad completa también revierte cambios posteriores y reinicia el router. Lea primero los pasos separados en `steps.txt`.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
