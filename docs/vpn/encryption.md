---
layout: guide
lang: en
title: "VPN encryption and traffic masking"
description: "Read a VPN key, check which settings your app supports and spot a server that sends data without encryption."
entrance: open
order: 13.86
---

# VPN encryption and traffic masking

[Русский](encryption.ru.md)

Encryption protects the data on the way to the VPN server. Masking changes what that connection looks like. Neither hides the server's IP address from your network. Keep using HTTPS on websites, even with a VPN.

## Check a key without connecting

1. Open Proxy Workbench, choose **Internet** on the left, and press **I have my own proxy**. Paste the whole key (for a list, put one key on each line). If you are not connected yet, open **What else fits** and press **Add only**; if you are already connected, press **Add**. See [Keys and subscriptions](keys-and-subscriptions.md) for files and subscription links.
2. Run `proxy-workbench unblock list --json` in a terminal. Find the server by name. The `method` field shows the settings in its key. The `warning` field points out limits. The actual choice of encryption also depends on the server.
3. Open **All ways and settings** → **My servers**. Use **Turn off** to keep a key out of selection, and **Turn on** to put it back. Use a matching key from your provider to change a method. Editing just its name or adding a flag cannot upgrade the server.

## What each method does

The desktop app uses Mihomo 1.19.36 (1.19.35 is kept only for upgrades from older copies). The table also covers sing-box 1.14 profiles. The standard phone export keeps compatibility with sing-box 1.12 and leaves out features that require 1.14.

| Method | What it hides | When it helps | Profile support |
| --- | --- | --- | --- |
| VLESS with ML-KEM-768 + X25519 | The contents of the VLESS stream | Combines two kinds of key exchange when the server supplies `mlkem768x25519plus` | Mihomo 1.19.35 and 1.19.36. No equivalent VLESS encryption option in sing-box |
| REALITY | The VPN handshake resembles a visit to a website | A client with the right key can verify the server | Both. The explicit `support-x25519mlkem768` switch is for Mihomo. Neither core can check an ML-DSA signature for REALITY |
| XHTTP | Packages the stream as HTTP requests. Needs encryption for privacy | Sending and receiving can use different addresses | VLESS on Mihomo. No XHTTP in sing-box |
| Hysteria 2 | Encrypts data over UDP. Salamander or Gecko changes how packets look | Can change ports during a session if the server provides several | Both. Gecko and a range of hop intervals need the 1.14 export for sing-box |
| TUIC v5 | Encrypts traffic over QUIC | Can carry several connections over UDP | Both. A v5 key uses a UUID and a password |
| AnyTLS | TLS protects data and padding changes packet sizes | A choice for networks where UDP fails | Both. Turning off connection reuse requires Mihomo |
| ShadowTLS v3 | Makes the handshake look like ordinary TLS | Can disguise an encrypted connection such as Shadowsocks 2022. It does not encrypt the payload itself | Both with Shadowsocks. Mihomo also accepts the built-in option on VLESS, VMess, Trojan and AnyTLS |
| Shadowsocks 2022 | Protects data and checks for changes | A compact key for a server that supports a `2022-blake3-` cipher | Both for AES-GCM and ChaCha20-Poly1305 |
| AmneziaWG 1.5 and 2.0 | Changes the headers and sizes of encrypted WireGuard packets | Both sides can use matching packet settings | Mihomo. A plain WireGuard profile for sing-box would lose the masking |
| Mieru | Encrypts data and changes traffic patterns | Can use TCP or UDP as specified in the key | Mihomo |
| NaiveProxy | Uses the Chromium network stack for an HTTPS or QUIC tunnel | The initial connection resembles browser traffic | Mihomo 1.19.36 and sing-box 1.14 builds with Naive support. Unavailable in 1.19.35 and in the standard sing-box 1.12 export |
| ECH | Encrypts the inner TLS greeting, including the real server name | Can hide that name when the server supports ECH. DNS queries may still reveal it | Both. A separate name for the ECH lookup needs the 1.14 export for sing-box |
| uTLS | Changes the initial TLS greeting to resemble a browser | Can help when the network recognizes a particular greeting | Both. The browser family in `fp` does not guarantee an identical fingerprint |

## Read the details

- `encryption=none` on VLESS describes its inner stream. TLS or REALITY can still protect it. The optional hybrid exchange in REALITY also needs a compatible browser greeting and server. If a key requires `pqv` or `mldsa65Verify`, the entry is skipped. Ask for a compatible key and keep the original intact.
- XHTTP uses `auto` to choose a mode, `packet-up` for separate uploads and `stream-up` for a continuous upload. Both directions share one request in `stream-one`, so it cannot use a second address. Check the receive side in `downloadSettings` too. A secure upload alone leaves a plain download exposed.
- Hysteria 2 keys can include `obfs`, its password, a list of ports in `mport` and an interval such as `15-30` seconds in `hop-interval`. Use the values provided by the server.
- `rc4` means an old cipher, `legacy_vmess` means VMess with a nonzero `alterId`, and `not_encrypted` means the link lacks encryption in at least one direction. Newly imported VPN keys with these warnings are disabled by default. Existing choices stay in place. A plain HTTP or SOCKS5 proxy you add directly keeps its usual behavior.
- `unsupported_version` is still set on NaiveProxy keys (`naive+https://` and `naive+quic://`), so they are added turned off by default and skipped by the standard phone export. With Mihomo 1.19.36 you can turn them on in **My servers**; if your computer still runs 1.19.35, leave them off.
- Keep exported links and profiles private. If a link cannot carry every required field, use the Mihomo profile with a compatible core. Check [certificate errors](certificate-errors.md) before changing any verification setting.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
