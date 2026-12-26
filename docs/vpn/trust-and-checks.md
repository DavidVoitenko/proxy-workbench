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

These commands work without changing your system network settings and help you check trust and safety.

## 1. Check any active VPN

You can check a VPN that is already turned on, including another provider's VPN. The check is read-only and uses less than 1 MB (at most 13 small requests).

```sh
proxy-workbench diagnose vpn-check --yes
```

What it checks:
- **IPv4 and IPv6:** whether your visible address is observed, matches a saved baseline or differs from it.
- **DNS:** which resolvers look up test names.
- **Certificates:** whether HTTPS certificates are verified, accepted only locally, expired, mismatched or possibly replaced. See [Certificate errors](certificate-errors.md).

Optional flags:
- Add `show` (`diagnose vpn-check show --yes`) to print the observed IP addresses. Without `show`, only summary states are returned.
- Add `--input baseline.json` to compare against a saved JSON file with keys `ipv4`, `ipv6` and `dns` (arrays of public IP strings).
- Add `--json` for machine-readable output.

Nothing runs without `--yes`. If protection such as **Always hide my address** or a kill switch is active in Proxy Workbench, the `check.vpn` action respects that protection and refuses to send direct requests. When run from the command line, requests follow the system route: if your VPN does not cover it, the check services will see your usual address.

## 2. See every address the program can contact

To print the complete list of permanent addresses found in the program code and bundled data, run:

```sh
proxy-workbench where
```

The command works completely offline and groups every address by purpose:
- App updates and downloads (automatic daily check on GitHub, which you can turn off).
- On-demand checks, encrypted DNS, public server lists, free proxy lists, Tor, WARP, databases and optional integrations.
- Whether each address is contacted automatically or only when you press a button, run a command or enable an option.

Add `--json` to get the full structured list, including non-contacted links and reference names. For the full policy summary, see [Privacy and responsible use](../privacy.md).

## 3. Antivirus blocks a file

To detect signs of an installed antivirus without administrator rights and get safe steps for it, run:

```sh
proxy-workbench diagnose antivirus
```

The command reads only installation signs (Security Center or Uninstall registry keys on Windows, and known application paths on macOS and Linux). It never changes settings, never disables protection and never recommends turning your antivirus off.

Before allowing any file:
1. Find the exact file path in your antivirus protection history or quarantine.
2. Check that file's SHA-256 checksum against the official Proxy Workbench release checksums.
3. If the checksum is missing, differs or the log shows no block, allow nothing.
4. Only if it matches, restore or allow that exact file and keep protection on.

The same antivirus guidance also appears when you press **Inspect** in [Fix internet after a VPN](../start/fix-internet.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
