# A Linux server without a screen

A VPN for a whole server that you reach over SSH, one address for scripts, and a start together with the system. You
need systemd and a kernel from 5.12 for the full protection. [На русском](linux-server.ru.md).

All commands run as root, so put `sudo` before each of them. Every account keeps keys of its own.

## Install

You need Python 3.11 or newer; on Debian and Ubuntu also the package `python3-venv`. Download the `.whl` file from the
[newest release](https://github.com/DavidVoitenko/proxy-workbench/releases/latest) onto the server, then run these
commands from the folder that holds the file:

```sh
sudo python3 -m venv /opt/proxy-workbench
sudo /opt/proxy-workbench/bin/pip install ./proxy_workbench-*.whl
sudo ln -s /opt/proxy-workbench/bin/proxy-workbench /usr/local/bin/proxy-workbench
```

## Connect

```sh
sudo proxy-workbench unblock install
sudo proxy-workbench unblock add
sudo proxy-workbench unblock up --device --kill-switch --try-minutes 5
```

`add` waits for your key, the address of your subscription or the lines of your proxies. Paste them and press Ctrl+D.

`--device` leads the whole server through the VPN. `--kill-switch` keeps it offline while no server of the VPN
answers. `--try-minutes 5` is for the first time: after five minutes everything goes back by itself, whatever happens
to your terminal. Without it the connection lasts as long as the terminal does. For always there is the service below.

## Your SSH session stays

The kill switch lets nothing past the VPN, and the answers of your SSH session are such traffic. So the app finds the
port of the SSH server and keeps it open. It says so:

```text
The way into this computer stays open: port 22. Its answers go past the VPN.
```

- Only answers from this port pass. A connection that begins on the server does not, also from the same port.
- Your own address does not matter. You can come back from another network.
- If you came in over SSH and the port cannot be found, nothing is turned on. Name the port: `--open-port 22`.
- The server has a site or another service for the internet? Name its port too: `--open-port 443`. Only TCP, and only
  a program of the server itself: a site in a Docker container is cut off.
- You come in through another VPN, such as WireGuard or Tailscale? Its own packets would not leave, so the app refuses
  `--device`. Come in over SSH directly. The service below cannot see how you will come in later.
- The kill switch of the page keeps the same ports. The page names them under **What happened**.
- On macOS and Windows an open port cannot be kept this way. There the app refuses `--device` for a login from the internet.

## Connect together with the system

`unblock service` prints a systemd unit with the options that you have tried. It changes nothing by itself.

```sh
sudo proxy-workbench unblock service --device --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
sudo systemctl daemon-reload
sudo systemctl enable --now proxy-workbench-vpn.service
```

The SSH port is written into the unit, because the SSH server may start later than the VPN.

> **What this kill switch does not cover.** It lasts as long as the service runs. Between the start of the server and
> the connection, and while the service restarts after a failure, the network works directly.

While the service runs, do not start another `up`: it takes the same connection over, and its end is the end of the
service too. `sudo systemctl restart proxy-workbench-vpn.service` brings it back.

The state: `sudo proxy-workbench unblock status`. The reason of a refusal:
`journalctl -u proxy-workbench-vpn.service -e`. Turn it off: `sudo systemctl disable --now proxy-workbench-vpn.service`.

## One address for scripts

Without `--device` nothing changes on the server. `up` gives an address for programs and prints it (use `sudo` if you
saved keys as root; without `sudo`, install Mihomo and add keys under your regular user):

```sh
sudo proxy-workbench unblock up
curl --proxy http://127.0.0.1:PORT https://example.com
```

It is HTTP and SOCKS5 on one port, and the port stays the same between starts. `--change-every 10` takes the next
server every ten minutes (from `0.05` to `1440` minutes; not with `--node`, `--chain`, or Tor protection). For another
address with each connection use the [rotating gateway](../gateway/exit-rotation.md).

## Lend the connection to your other devices

```sh
sudo proxy-workbench unblock up --listen 7890 --password-file /root/vpn-password
```

Devices of the same network enter the address of the server, port 7890, the user `workbench` and your password. The
password is 12 to 255 Latin letters, digits and signs without spaces, and is never written on the command line. Only
private addresses are let in. The password crosses the network unencrypted, so do not use this over a network of
strangers.

The same in a container: [Docker](../automation/docker.md#a-vpn-for-your-home).

## A rented server as your own VPN

The app sets up a rented server from your computer: [Your own server](../start/own-server.md). It needs an SSH key and never
asks for the password of the server. `proxy-workbench unblock server key` makes the key and prints the line for the
order form and the command for the console of the hosting.

## Team server for up to ten people

Run a dedicated team server with one shared IPv4 exit address, up to ten people and up to three devices per person. Nothing starts listening until you pass `--confirm`. Run the commands as the same account that owns `/srv/pwb-team`, and install Mihomo into that data folder first.

```sh
T="sudo /opt/proxy-workbench/bin/python -m proxy_workbench.unblock.servers.team --data /srv/pwb-team"
sudo install -d -m 700 /srv/pwb-team
sudo proxy-workbench unblock --data /srv/pwb-team install

$T add alice phone --mb 5000 --days 30 --mbit 25
$T add alice laptop --mb 10000 --days 30 --mbit 50
$T limits alice phone --mb 8000 --days 60
$T list

# Preview settings without opening a port, then start when ready.
# --port accepts 1024 to 65535 (default 8443).
$T serve --address 203.0.113.10 --port 8443 --cover www.samsung.com
$T serve --address 203.0.113.10 --port 8443 --cover www.samsung.com --confirm
```

`$T serve ... --confirm` stays open in the terminal while the server runs. From a second terminal (or while the `systemd` service below is running), create private invitations (saved with mode `0600` in `/srv/pwb-team/team/<member>.<device>.txt` without overwriting an existing file), link optional device grants or guest API keys, and revoke everything for a leaving teammate in one step:

```sh
$T invite alice phone
$T bind alice grt_0123456789abcdef01234567
$T leave alice
$T leave alice --confirm
$T stop
```

`leave --confirm` revokes all devices of that person on the server, removes their private invitation files, revokes linked `vpn-grants` and `team-access` keys, and prints `closed` and `failed` lists. `left` names an invitation file that could not be deleted. Its link no longer works, so delete the file by hand. Traffic leaves over IPv4 only so every person shares the same public address.

To run it as a `systemd` service, print the unit and inspect it before saving:

```sh
$T service --address 203.0.113.10 --port 8443 --cover www.samsung.com | sudo tee /etc/systemd/system/proxy-workbench-team.service
sudo systemctl daemon-reload
sudo systemctl enable --now proxy-workbench-team.service
```

## Work-account sign-in (OIDC) for the HTTP API

Ready-made files for putting the HTTP API behind `oauth2-proxy` and `Caddy` live in `examples/team-oidc/`: [compose.oidc.yml](../../examples/team-oidc/compose.oidc.yml), [Caddyfile](../../examples/team-oidc/Caddyfile) and [.env.example](../../examples/team-oidc/.env.example).

Copy `examples/team-oidc/.env.example` to `examples/team-oidc/.env`, set your domain, OIDC provider values and random secrets, then start or stop:

```sh
docker compose -f examples/team-oidc/compose.oidc.yml up -d
docker compose -f examples/team-oidc/compose.oidc.yml down
```

The API container stays on an internal-only Docker network with no published ports. When a work account is disabled in your identity provider, access stops at the next `OIDC_COOKIE_REFRESH` check (15 minutes by default). This example covers HTTP API access only; for VPN tunnels use `leave --confirm` above or your own Headscale/Tailscale network ([Use a personal Tailscale exit node](../gateway/tailnet-exit.md)).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
