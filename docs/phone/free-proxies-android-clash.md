---
layout: guide
lang: en
title: "How to import a checked proxy list into Clash or Mihomo on Android"
description: "Check the selected proxies and app scope before turning on a client on your phone."
---

# How to import a checked proxy list into Clash or Mihomo on Android

Check the selected proxies and app scope before turning on a client on your phone.

Workbench exports a Clash YAML profile alongside its other client formats. For a live Android test, use only proxy servers you control or have permission to use. Inspect the exported profile before import; do not upload it to a public conversion service.

Import the file locally into a compatible client. If the client supports per-app routing, select only a disposable test app. If you cannot verify which apps will use the profile, leave it disconnected. Open only your own credential-free test endpoint, then disconnect and confirm normal connectivity returns.

A client showing Android's VPN indicator does not turn a public proxy into your own VPN server. [Workbench VPN](personal-vpn-android.md) for Android is a separate app: it finds free servers by itself or takes your own server or proxy, and needs no Clash profile. Do not use an unknown public exit for accounts, messages or payment traffic.

## From checked results to a local profile

1. In Desktop, finish a check against an authorized, credential-free target. Confirm the results you intend to export.
2. Open **Mobile & Clients** and download the **Clash / Mihomo** configuration. A scan's data directory also contains `exports/clash.yaml`.
3. Open the file locally as text. Check that the selected servers belong to your test infrastructure. Treat profiles as potentially sensitive; never paste one into a public issue.
4. Copy it privately to your Android device, use your compatible client's local-file import, and restrict routing to the test app before enabling it.

| Observation | What it establishes |
| --- | --- |
| Client imports the YAML | It recognized the profile format; connectivity is still unproven. |
| Your authorized fixture receives the expected request | The selected route worked for this test. |
| VPN indicator is present | Android has a local VPN interface, not proof of your exit identity or an encrypted end-to-end tunnel. |

## If the imported profile appears empty

Check the date of the export and whether the checked results include HTTP or SOCKS5 entries supported by the Clash export. A list made up only of SOCKS4 entries is not a meaningful Clash test. Re-open the **local** YAML and compare the server names with your approved inventory before importing again. If the client accepts the file but your fixture does not respond, disconnect before troubleshooting; keep other apps off the test route.

## Clash versus sing-box exports

A Clash/Mihomo profile and a sing-box profile are different formats. Choose the export your installed client actually accepts. Importing JSON into a client is not evidence that other apps are using it. Verify routing only from your test app, and disconnect afterward. TCP success does not establish that UDP calls or games will work. An endpoint working yesterday may no longer be reachable today; remeasure against your authorized fixture, and check the new export timestamp before importing.

[All guides](../pages/free-proxy-guides.md) · [Privacy and responsible use](../privacy.md)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
