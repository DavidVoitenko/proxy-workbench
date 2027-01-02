# Sessions and your own IPv6 network
[Русский](gateway-sessions.ru.md)

Give one program its own rules for choosing a proxy or keep the same proxy for several connections. If you have a server with its own IPv6 range, you can also choose how it changes addresses.

## Choose which proxies one program can use

1. Open Proxy Workbench and choose **Gateway** on the left (in **Advanced mode**, it is called **Rotating Gateway**). Make sure you already have working proxies and the gateway is **On**.
2. [Set up the gateway in your program](../start/one-address.md) using HTTP Basic or SOCKS5 with a username and password.
3. In your program’s proxy settings, replace the **Login** value `workbench` with `country-de_nl-protocol-socks5`. Keep the gateway password.
4. Open a new connection in that program. The gateway looks for a SOCKS5 proxy in either of the two countries, even if your program uses HTTP to reach the gateway.

Join the parts you need with a hyphen. All the conditions must match.

- `country-de_nl` accepts either country. Separate two-letter country codes with `_`.
- `protocol-socks5` selects the proxy beyond the gateway. Other choices are `http`, `https`, `socks4`, `socks4a` and `socks5h`. On the public proxy pool, `socks5h` proxies are stored under `socks5`, so use `protocol-socks5` for them; use `protocol-socks5h` only for own or fixed pools that store `socks5h://` rows.
- `latency-1500` accepts a measured delay of at most 1,500 ms. Proxies with no measurement are left out.
- `anonymity-anonymous` accepts anonymous and elite proxies. Use `anonymity-elite` for elite only.
- `pool-default` selects the port’s default binding. Custom IDs such as `pool-team1` work only when named bindings were attached programmatically when starting the gateway in Python (`bindings=...`); the desktop app and the `gateway` CLI command attach only the default binding, so any other `pool-...` ID returns `400 Bad Request` on HTTP or error code `1` on SOCKS5. A hyphen starts the next part, so custom binding IDs must not contain hyphens. Other conditions narrow the choice within that pool.

Even an elite rating does not make a stranger’s proxy safe. Never enter passwords on sites or use online banking through it.

## Keep the same proxy between connections

The built-in app gateway already keeps a session for 10 minutes by default.

1. In your program’s proxy settings for the app gateway, replace the **Login** value `workbench` with `session-report1` (using HTTP Basic or SOCKS5 with a username and password). To keep the country filter too, use `country-de_nl-session-report1`. Keep the gateway password.
2. Reuse that name for each new connection that should share the proxy.

To use a different lifetime, start a separate gateway from a terminal:

1. Open a terminal where you can run Proxy Workbench with Python.
2. Run `python -m proxy_workbench gateway --port 8898 --session-ttl 20` (replace `20` with the number of minutes you want). Leave the terminal open.
3. Point your program’s HTTP or SOCKS5 proxy to the address printed in the terminal.
4. Send `session-report1` as the proxy username (or `country-de_nl-session-report1` to filter by country). Without `--gateway-token` (or `PROXY_WORKBENCH_GATEWAY_TOKEN`), the loopback CLI gateway requires no password and does not send HTTP `407`, so your program must send the username proactively (for example `http://session-report1:@127.0.0.1:8898` or SOCKS5 with a username). Add `--gateway-token PASSWORD` if you want to require a password.

The gateway counts the session lifetime from the last successful connection. A failed proxy can be replaced sooner. For a separate session, use another name with 1 to 64 English letters, digits or underscores.

## Prepare an encrypted proxy for my IPv6 range

On the Linux server you need `systemd`, Python 3.8 or later, `root` access, and `openssl` (for `--tls`).

1. Open a terminal on your Linux server and run `ip -6 address`.
2. Find the network interface and the public IPv6 address with its prefix length. Use only a range assigned to you alone. On a shared network, the server could take over other people’s addresses. For a `/64` (or longer) on-link prefix, also run `ip -6 route show default`: if the router address is inside your prefix, pass `--gateway ROUTER` below (otherwise `install.sh` stops with exit code 65), and make sure `ndppd` is installed (the installer uses `apt-get` if available).
3. On the computer with Proxy Workbench, open a terminal in a private folder.
4. Replace `PREFIX` with the address including its length and `INTERFACE` with the interface name in the command below.
5. Choose the address and IPv4 options from the list below.
6. Run the command with your chosen options.

```sh
python -m proxy_workbench ipv6-prefix files --prefix PREFIX --interface INTERFACE --mode session --ttl 600 --ipv4 off --tls --output ipv6-files
```

- `--mode session --ttl 600` keeps one address for 600 seconds from the first connection. The plain login shares one session. A named session gets its own address in any mode.
- `--mode random` picks an address at random for each new connection by default.
- `--mode rotate` cycles through 16 addresses. Each is replaced on its next turn after its own `--ttl` expires.
- `--ipv4 off` blocks IPv4-only sites by default. With `--ipv4 direct`, those sites see the server’s usual IPv4 address for every session. A failed IPv6 connection does not trigger a switch to IPv4.
- `--tls` encrypts the connection to the proxy once installed. The proxy listens only on the server itself by default, for use through an SSH tunnel.

## Use a named IPv6 session

1. Open the `ipv6-files` folder on the computer where you ran the command. Keep it private. It contains the proxy password. So far nothing has changed on the server.
2. Review `install.sh` before you run it. It changes network settings and starts a system service. Keep `rollback.sh` to undo the installation.
3. Run the installation command printed by Proxy Workbench from the parent folder, replacing `SERVER` with your server’s name. In Windows PowerShell `<` does not work: run `ssh` from `cmd`, or copy `install.sh` with `scp` first.
4. Open an SSH tunnel with `ssh -N -L 1080:127.0.0.1:1080 USER@SERVER` using your SSH username and server name.
5. In another terminal in the parent folder, run `python -m proxy_workbench ipv6-prefix entry --folder ipv6-files --session report1`. The line contains the password.
6. Use the line in a client that supports HTTPS proxies (the server handles SOCKS5 and HTTP `CONNECT`, not plain HTTP forwarding). Unless `/etc/pwb-ipv6-prefix/tls.crt` and `tls.key` already existed, the installer created a self-signed certificate and printed its SHA-256 fingerprint at the end: verify that fingerprint in a client that supports certificate pinning, and keep certificate checks on.

## If it did not work

- **407 Proxy Authentication Required**. Check that your program sends the gateway password with the new login.
- **400 Bad Request**. Try `session-report1` alone. Check the pool ID (on the app and CLI gateway ports only `pool-default` is available) and the protocol before adding them back.
- **The prefix length must be from /16 to /112.** Check the length after the slash against the range your provider assigned you.
- **plan.json in this folder could not be read.** Point `--folder` to the same folder you used for `--output`.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
