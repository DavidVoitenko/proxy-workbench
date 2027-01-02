---
layout: guide
lang: en
title: "Check any VPN, see where the app connects and handle antivirus alerts"
description: "Test an active VPN with less than 1 MB, view every permanent address Proxy Workbench can contact, and safely resolve antivirus blocks."
entrance: open
order: 13.5
---

# Check any VPN, see where the app connects and handle antivirus alerts

[Русский](trust-and-checks.ru.md)

These checks work without changing your system network settings and help you check trust and safety, either in the app or from a terminal.

## 1. Check any active VPN

You can check a VPN that is already turned on, including another provider's VPN. The check is read-only and uses less than 1 MB (at most 13 small requests).

In the app, open **All ways and settings → Speed and cleanliness → Check any VPN** (tick **Show observed IP addresses** if you want to see the addresses). From a terminal, run:

```sh
proxy-workbench diagnose vpn-check --yes
```

What it checks:
- **IPv4 and IPv6:** whether your visible address is observed, matches a saved baseline or differs from it.
- **DNS:** whether DNS resolvers are observed, match a saved baseline or differ from it (with `show` or the tick in the app, lists their IP addresses).
- **Certificates:** whether HTTPS certificates are verified, accepted only locally, expired, mismatched or possibly replaced. See [Certificate errors](certificate-errors.md).

Optional flags:
- Add `show` (`diagnose vpn-check show --yes`) to print the observed IP addresses. Without `show`, only summary states are returned.
- Add `--input baseline.json` to compare against a saved JSON file with keys `ipv4`, `ipv6` and `dns` (arrays of public IP strings).
- Add `--json` for machine-readable output.

Nothing runs in the terminal without `--yes`. Both the app button (`check.vpn`) and the terminal command stop and send nothing if **Always hide my address**, **Stay offline if the connection drops** (kill switch), or stronger protection (double, sealed or Tor) is turned on in Proxy Workbench. The terminal command tests only the system route and refuses to run while Proxy Workbench itself is connected: if your other VPN does not cover the system route, the check services will see your usual address.

## 2. See every address the program can contact

To print the complete list of permanent addresses found in the program code and bundled data, run:

```sh
proxy-workbench where
```

The command works completely offline and groups every address by purpose:
- App updates and downloads (automatic daily check on GitHub, which you can turn off).
- On-demand checks, encrypted DNS, public server lists, free proxy lists, Tor, WARP, country and network databases and optional integrations.
- Whether each address is contacted automatically or only when you press a button, run a command or enable an option.

Add `--json` to get the full structured list, including non-contacted links and reference names. For the full policy summary, see [Privacy and responsible use](../privacy.md).

## 3. Antivirus blocks a file

To detect signs of an installed antivirus without administrator rights and get safe steps for it, run:

```sh
proxy-workbench diagnose antivirus
```

The command reads only installation signs (Security Center or Uninstall registry keys on Windows, and known application paths on macOS and Linux). It never changes settings, never disables protection and never recommends turning your antivirus off.

What to do if a file is blocked:
1. Find the exact file path in your antivirus protection history or quarantine.
2. Check that exact file's SHA-256 checksum against the official Proxy Workbench release checksums.
3. If the checksum is missing, differs or the log shows no block, allow nothing.
4. A matching checksum only identifies the file and does not prove it is safe. Check the detection with your antivirus vendor, do not add exclusions, and keep protection on.

The same antivirus guidance also appears when you open **All ways and settings → Fix internet after a VPN** and press **Inspect**, if a recognized antivirus is found on the computer (see [Fix internet after a VPN](../start/fix-internet.md)).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
