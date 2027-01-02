---
layout: guide
lang: en
title: "Send all of Linux through one address"
description: "Route the whole Linux system through one proxy or server address with a trial and check."
entrance: expert
order: 36
---

# Send all of Linux through one address

[Русский](linux-whole-system.ru.md)

Browser proxy settings leave terminal tools, background services and many Linux apps going directly. You can route the whole Linux machine through one address with a ready command and a check.

On the desktop, run the app as your regular user, open **Internet**, press **Connect**, then open **All ways and settings** and turn on [Entire computer](whole-computer.md). The system asks for permission through polkit only for the part that configures the network. On a system with systemd you can [allow it once and for all](whole-computer.md#connect-without-a-question-each-time).

The commands below are for a server with a system installation of `proxy-workbench` ([how to install](../vpn/linux-server.md#install)). Do not run the AppImage as root. Full protection (`--device --kill-switch`) needs Linux kernel 5.12 or newer, nftables support (`nf_tables`) and the `ip` command. You do not need to change iptables rules by hand. Automatic startup requires `systemd`. Each user keeps separate keys, so use the same account for all steps.

1. Install the Mihomo component for root: `sudo proxy-workbench unblock install`.
2. Save your address (a proxy like `socks5://user:pass@host:port`, `http://...`, or a server link like `vless://...`, `wireguard://...`): `sudo proxy-workbench unblock add`, paste the line and press Ctrl+D. For a plain `host:port` proxy without a scheme, the app detects its kind automatically; add `--kind socks5`, `--kind http` or `--kind https` to set it directly.
3. Start with a five-minute trial first so everything returns by itself if you lose access:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   Over SSH, the app finds and keeps the SSH port reachable. If it cannot detect the port, add `--open-port 22` (or your SSH port). After checking, remove `--try-minutes 5` (or replace `--own` with `--auto --agree` for public servers).
4. In a second terminal, check the state and visible exit address:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Disconnect with `Ctrl+C` or `sudo proxy-workbench unblock down`. To start with Linux automatically:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

   If you had to add `--open-port` in step 3, add it to `unblock service` as well. Until the service connects at boot and while it restarts after a failure, traffic goes directly. To turn the service off, run `sudo systemctl disable --now proxy-workbench-vpn.service`.

## If it did not work

- **Another VPN (WireGuard, Tailscale) is active.** `--device` refuses so that tunnel stays intact. Turn off the other VPN if it carries the default route; if you logged in over SSH through WireGuard or Tailscale, reconnect over direct SSH.
- **Root says there are no keys.** Running `add` without `sudo` saved keys to your regular user; run `sudo proxy-workbench unblock add`.
- **An incoming service port must stay open.** Add `--open-port PORT` (TCP on the host itself; Docker containers stay blocked by the kill switch).
- **More details.** See [A Linux server without a screen](../vpn/linux-server.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
