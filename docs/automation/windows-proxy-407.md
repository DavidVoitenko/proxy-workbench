---
layout: guide
lang: en
title: "When a work proxy asks for a Windows account (407 NTLM / Negotiate)"
description: "Check whether a proxy demands NTLM or Negotiate without entering or saving any password, and see what to do next."
entrance: proxies
order: 27
---

# When a work proxy asks for a Windows account (407 NTLM / Negotiate)

[По-русски](windows-proxy-407.ru.md)

A company proxy often answers `HTTP 407 Proxy Authentication Required` with `NTLM` or `Negotiate`. Proxy Workbench **never asks for and never stores your Windows password**.

Check what the proxy asks for with one command (`http://HOST:PORT`, no password is sent or prompted):

```sh
proxy-workbench tools check-proxy --proxy http://proxy.company.example:8080
```

Add `--json` for machine-readable output. If you pass `user:password@` in the address, the command refuses immediately without connecting.

## What the answer means

- **Negotiate (Kerberos).** Use the [Kerberos PAC mode (in Russian)](../gateway/corporate-pac.md). It works with an approved HTTPS proxy and listed hosts on port 443, uses the ticket of your signed-in system session without saving a password in any file, and exposes a local port protected by a one-time key (`local_user` and `local_key`).
- **NTLM (or Negotiate offering NTLMSSP).** Most developer tools cannot complete NTLM by themselves. Do not write your Windows password into environment variables or config files. Ask your IT team for Kerberos (Negotiate) or an approved local proxy without NTLM. See also [Use at work](../start/use-at-work.md).
- **Basic.** The proxy wants a regular login and password, not a Windows account. You can add it under **Sources →** [My proxies](../proxies/personal.md) and open a local port without a password for your tools.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
