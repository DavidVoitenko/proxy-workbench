# A Linux server without a screen

A VPN for a whole server that you reach over SSH, one address for scripts, and a start together with the system. You
need systemd and a kernel from 5.12 for the full protection. [На русском](linux-server.ru.md).

All commands run as root, so put `sudo` before each of them. Every account keeps keys of its own.

## Connect

```sh
sudo proxy-workbench unblock install
sudo proxy-workbench unblock add
sudo proxy-workbench unblock up --device --kill-switch --try-minutes 5
```

`add` waits for your key, the address of your subscription or the lines of your proxies. Paste them and press Ctrl+D.

`--device` leads the whole server through the VPN. `--kill-switch` keeps it offline while no server of the VPN
answers. `--try-minutes 5` is for the first time: after five minutes everything goes back by itself, whatever happens
to your terminal.

## Your SSH session stays

The kill switch lets nothing past the VPN, and the answers of your SSH session are such traffic. So the app finds the
port of the SSH server and keeps it open. It says so:

```text
The way into this computer stays open: port 22. Its answers go past the VPN.
```

- Only answers from this port pass. A connection that begins on the server does not, also from the same port.
- Your own address does not matter. You can come back from another network.
- If you came in over SSH and the port cannot be found, nothing is turned on. Name the port: `--open-port 22`.
- The server has a site or another service for the internet? Name its port too: `--open-port 443`. Only TCP.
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

The state: `sudo proxy-workbench unblock status`. The reason of a refusal:
`journalctl -u proxy-workbench-vpn.service -e`. Turn it off: `sudo systemctl disable --now proxy-workbench-vpn.service`.

## One address for scripts

Without `--device` nothing changes on the server. `up` gives an address for programs and prints it:

```sh
proxy-workbench unblock up
curl --proxy http://127.0.0.1:PORT https://example.com
```

It is HTTP and SOCKS5 on one port, and the port stays the same between starts. `--change-every 10` takes the next
server every ten minutes. For another address with each connection use the
[rotating gateway](exit-rotation.md).

## Lend the connection to your other devices

```sh
proxy-workbench unblock up --listen 7890 --password-file /root/vpn-password
```

Devices of the same network enter the address of the server, port 7890, the user `workbench` and your password. The
password has 12 characters or more and is never written on the command line. Only private addresses are let in. The
password crosses the network unencrypted, so do not use this over a network of strangers.

The same in a container: [Docker](docker.md#a-vpn-for-your-home).

## A rented server as your own VPN

The app sets up a rented server from your computer: [Your own server](start/own-server.md). It needs an SSH key and never
asks for the password of the server. `proxy-workbench unblock server key` makes the key and prints the line for the
order form and the command for the console of the hosting.

## What was tested

The rules of the kill switch are tested in a model of the Linux routing. The check on a real kernel,
`packaging/native_checks/way_in_linux.py`, runs on GitHub: another computer with a public address keeps its connection
while the VPN is closed, and a connection that begins on the server does not leave.
