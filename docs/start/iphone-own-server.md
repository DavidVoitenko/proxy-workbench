---
layout: guide
lang: en
title: "Your own IKEv2 server for iPhone, iPad, Mac and Apple TV"
description: "Set up strongSwan IKEv2 on your Linux server and install a ready .mobileconfig VPN profile with no extra apps."
entrance: open
order: 14.95
---

# Your own IKEv2 server for iPhone, iPad, Mac and Apple TV

[Русский](iphone-own-server.ru.md)

You want a VPN on your iPhone, iPad, Mac or Apple TV using only Apple's built-in **Settings → VPN**, without installing any app from the App Store. One command sets up strongSwan IKEv2 from system packages on your own Debian or Ubuntu server and creates a `.mobileconfig` profile.

- **What you need:** a Linux server (Debian or Ubuntu with systemd), SSH key access as `root` (the default `--user root`), and UDP ports 500 and 4500 open in the hosting panel. If you want a Let's Encrypt certificate, also point a domain name to the server and open TCP port 80.
- **Two certificate choices:** `--cert ca` creates your own certificate authority on your computer (its private key never leaves your computer) and works with a plain IP address or domain. `--cert letsencrypt --domain vpn.example.org` obtains a public Let's Encrypt certificate and relies on `certbot` for renewal with a deploy hook.
- **Honest limit:** IKEv2 has no traffic disguise. On networks that block VPN protocols (UDP 500/4500), it may stay on connecting or drop. Then use a disguised server instead: see [Your iPhone: one way that fits](iphone.md) and [Built-in iPhone VPN](iphone-built-in-vpn.md).

## 1. Preview and install the server

First inspect the server host key and compare its fingerprint with your hosting panel:

```sh
proxy-workbench unblock server host-key YOUR_SERVER_IP
```

Preview every change without touching the server:

```sh
proxy-workbench unblock ikev2 preview \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone
```

Install strongSwan and save your first `.mobileconfig` profile (it asks before changing anything):

```sh
proxy-workbench unblock ikev2 install \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone \
  --output iphone.mobileconfig
```

For Let's Encrypt, add `--cert letsencrypt --domain vpn.example.org`.

Every profile sends all traffic through your VPN (`IncludeAllNetworks`, keeping local home devices reachable) and turns on automatically on demand. Add `--except-wifi "Home"` to skip your home Wi-Fi, or `--no-always` to connect only by hand (do not combine the two). These flags apply only to the profile exported by that command (`install --output`, `add --output`, or `profile`) and are not saved as defaults.

## 2. Install the profile on Apple devices

To send the profile over local Wi-Fi as a QR code, run:

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

The local page uses HTTPS with a temporary certificate and stays open for 10 minutes by default (`--minutes`), so Safari warns that the connection is not private before letting you download the profile. Stop it with Ctrl+C. For Mac and Apple TV, pass `--output file.mobileconfig` instead of `--page`.

- **iPhone and iPad:** open the link in **Safari** (other browsers only save the file), tap **Allow**, then within 8 minutes open **Settings → Profile Downloaded → Install**. Turn the VPN on in **Settings → VPN**.
- **Mac:** open the `.mobileconfig` file, then go to **System Settings → General → Device Management** and install it. Turn the VPN on in **System Settings → VPN**.
- **Apple TV:** tvOS has no browser for downloading profiles directly. Install the `.mobileconfig` file with Apple Configurator or via an MDM profile address, then turn the VPN on in **Settings → General → Network → VPN**.

## 3. Add or revoke a device

Each device gets its own login and password, so losing one phone does not affect others:

```sh
proxy-workbench unblock ikev2 add iPad --platform ipad --output ipad.mobileconfig
proxy-workbench unblock ikev2 devices
proxy-workbench unblock ikev2 revoke iPad
```

Revoking updates the server and immediately disconnects only that device's active session.

## 4. Check or completely remove

Check that strongSwan is running and listening on UDP 500 and 4500:

```sh
proxy-workbench unblock ikev2 status
```

The certificate of `--cert ca` lasts 820 days. During its last three months `status` tells you how many days are left. Run the `install` command from step 1 once more, and the server gets a new one. Your devices and profiles stay as they are.

Remove the configuration, firewall and NAT rules, restore forwarding, and uninstall only the packages added by this command (Let's Encrypt certificates in `/etc/letsencrypt` are kept):

```sh
proxy-workbench unblock ikev2 remove
```

Then remove the profile on each Apple device:
- **iPhone and iPad:** **Settings → General → VPN & Device Management** → **Remove Profile**.
- **Mac:** **System Settings → General → Device Management**.
- **Apple TV:** **Settings → General → Privacy & Security → Profiles**.

## If it did not work

- **The VPN stays on connecting.** Check that UDP ports 500 and 4500 are open in your hosting panel. If the network filters IKEv2, switch to a disguised protocol in [Your iPhone: one way that fits](iphone.md).
- **The VPN connects, but no site opens: after a restart of the server, or from the beginning on a server with ufw or Docker.** Versions up to 4.7.0 set the server up without this. Run the `install` command from step 1 once more with the same address. Your devices and their profiles stay as they are.
- **Let's Encrypt fails.** Make sure your domain points to the server IP address and TCP port 80 is free and open. Otherwise use `--cert ca`.
- **The downloaded profile disappeared.** Install it in **Safari** and within 8 minutes open **Settings → Profile Downloaded**.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
