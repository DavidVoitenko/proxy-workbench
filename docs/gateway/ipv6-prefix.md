# Own proxy with many IPv6 addresses

[Русский](ipv6-prefix.ru.md)

If you rent a Linux server that has its own IPv6 prefix, for example a `/64`, it can give every connection a new address. Workbench prepares the installation files. It does not connect to the server or change it.

You need systemd, Python 3.8 or later and root access on the server. The prefix must be yours alone: in a shared network the neighbours would lose their addresses. For a `/64` (or longer) on-link prefix, `install.sh` uses `ndppd` (it installs the package with `apt-get` on Debian/Ubuntu; on other distributions install `ndppd` first).

## In the app

Open Proxy Workbench and choose **Sources** on the left. In the simple view, open **More settings** first. Below **My proxies**, open **Own proxy with many IPv6 addresses**.

1. Enter **IPv6 prefix from the provider** and **Network interface of the server** (pre-filled with `eth0`). `ip -6 address` on the server prints both.
2. For a `/64` (or longer prefix), also enter **Router address: ip -6 route show default (may be empty)** from `ip -6 route show default` if your router address is inside the prefix.
3. Under **How this computer connects to the proxy**, keep **Through an SSH tunnel (safer)** unless you need **Directly over the internet**. Without a tunnel the password crosses the internet unencrypted (TLS encryption is available only from the command line with `--tls`).
4. Press **Show what will change** and read the list.
5. Press **Save install.sh and rollback.sh**. Read both files, then run the shown `ssh` command on your server.
6. If you kept the SSH tunnel option, run the shown `ssh -N -L 1080:127.0.0.1:1080 root@SERVER` command (replacing `SERVER` with your server) and keep it open while using the proxy. If you chose direct access, enter your server’s IP address or host in **Address of the server or of the tunnel** (leaving it empty produces `127.0.0.1`). Optionally enter **Session name: keeps one address (optional)**.
7. Press **Show the line** and add the line in **My proxies**.

`install.sh` holds the proxy password. Changing any form field clears the shown plan, and the app keeps only the last 8 plans in memory until it is closed, so save the line at once. `rollback.sh` removes everything except the `ndppd` package.

## From the command line

```sh
proxy-workbench ipv6-prefix plan --prefix 2001:db8:1:2::5/64 --interface eth0 --gateway fe80::1
proxy-workbench ipv6-prefix files --prefix 2001:db8:1:2::5/64 --interface eth0 --gateway fe80::1 --output ./my-server
proxy-workbench ipv6-prefix entry --folder ./my-server --session shop
```

`2001:db8::/32` is reserved for examples and rejected as non-public (`This is not a public IPv6 prefix.`): enter your own public prefix. `plan` writes nothing. `files` also saves `plan.json`, which `entry` needs later. A session name keeps one address and uses 1 to 64 English letters, digits, `_` and `.`.

In Windows PowerShell `<` does not work. Run the `ssh` command from `cmd`, or copy the file with `scp` first.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
