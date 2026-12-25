# Own proxy with many IPv6 addresses

[Русский](ipv6-prefix.ru.md)

If you rent a Linux server that has its own IPv6 prefix, for example a `/64`, it can give every connection a new address. Workbench prepares the installation files. It does not connect to the server or change it.

You need systemd, Python 3.8 or later and root access on the server. The prefix must be yours alone: in a shared network the neighbours would lose their addresses.

## In the app

Open **Sources → Own proxy with many IPv6 addresses**, below **My proxies**.

1. Enter the prefix and the interface. `ip -6 address` on the server prints both.
2. For a `/64` also enter the router address from `ip -6 route show default`.
3. Keep **Through an SSH tunnel** unless you need direct access. Without a tunnel the password crosses the internet unencrypted.
4. Press **Show what will change** and read the list.
5. Save `install.sh` and `rollback.sh`. Read them, then run the shown command.
6. Press **Show the line** and add it in **My proxies**.

`install.sh` holds the proxy password. The app keeps the plan only until it is closed, so save the line at once. `rollback.sh` removes everything except the `ndppd` package.

## From the command line

```sh
proxy-workbench ipv6-prefix plan --prefix 2001:db8:1:2::5/64 --interface eth0 --gateway fe80::1
proxy-workbench ipv6-prefix files --prefix 2001:db8:1:2::5/64 --interface eth0 --gateway fe80::1 --output ./my-server
proxy-workbench ipv6-prefix entry --folder ./my-server --session shop
```

`2001:db8::/32` is reserved for examples: enter your own prefix. `plan` writes nothing. `files` also saves `plan.json`, which `entry` needs later. A session name keeps one address and uses letters, digits, `_` and `.`.

In Windows PowerShell `<` does not work. Run the `ssh` command from `cmd`, or copy the file with `scp` first.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
