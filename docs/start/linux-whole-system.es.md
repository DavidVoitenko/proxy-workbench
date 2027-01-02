---
layout: guide
lang: es
title: "Enviar todo Linux por una sola dirección"
description: "Pase todo el sistema Linux por una sola dirección de proxy o servidor con una prueba y comprobación."
entrance: expert
order: 36
---

# Enviar todo Linux por una sola dirección

[English](linux-whole-system.md)

Con los ajustes de proxy del navegador, las herramientas de terminal, los servicios en segundo plano y muchas aplicaciones de Linux siguen conectándose directamente. Puede enviar todo el sistema Linux por una sola dirección con un comando ya preparado y una comprobación.

En el escritorio, abra la aplicación con su usuario habitual. En **Internet → Todas las opciones y ajustes**, elija [Todo el ordenador](whole-computer.es.md). El sistema pedirá permiso mediante polkit solo para la parte que configura la red.

Los comandos de abajo son para un servidor con una instalación del sistema de `proxy-workbench`. No ejecute el AppImage como root. La protección completa (`--device --kill-switch`) necesita el kernel de Linux 5.12 o posterior, compatibilidad con nftables (`nf_tables`) y el comando `ip`. No hace falta cambiar reglas de iptables a mano. El inicio automático requiere `systemd`. Cada usuario guarda sus claves por separado, así que use la misma cuenta en todos los pasos.

1. Instale el componente Mihomo para root: `sudo proxy-workbench unblock install`.
2. Guarde su dirección (un proxy como `socks5://user:pass@host:port`, `http://...`, o un enlace de servidor como `vless://...`, `wireguard://...`): `sudo proxy-workbench unblock add`, pegue la línea y pulse Ctrl+D. Para un proxy simple `host:port` sin esquema, añada `--kind socks5` o `--kind http`.
3. Empiece con una prueba de cinco minutos para que todo vuelva a la normalidad solo si pierde el acceso:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   Por SSH, la aplicación busca y mantiene accesible el puerto SSH. Si no logra detectarlo, añada `--open-port 22`. Después de comprobarlo, quite `--try-minutes 5` (o cambie `--own` por `--auto --agree` para servidores públicos).
4. En un segundo terminal, compruebe el estado y la dirección de salida visible:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Desconéctese con `Ctrl+C` o `sudo proxy-workbench unblock down`. Para iniciarlo automáticamente con Linux:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

## Si no ha funcionado

- **Hay otra VPN activa (WireGuard, Tailscale).** `--device` se niega a arrancar para mantener intacto ese túnel; desactívela primero o conéctese por SSH directo.
- **Root dice que no hay claves.** Ejecutar `add` sin `sudo` guardó las claves en su usuario normal; ejecute `sudo proxy-workbench unblock add`.
- **Un puerto de servicio entrante debe seguir abierto.** Añada `--open-port PORT` (TCP en el propio equipo; los contenedores Docker siguen bloqueados por el kill switch).
- **Más detalles.** Consulte [Un servidor Linux sin pantalla](../vpn/linux-server.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
