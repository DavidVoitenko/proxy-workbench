---
layout: guide
lang: en
title: "Export a Clash or Mihomo proxy profile for an Android test app"
description: "Check the selected proxies and app scope before turning on a client on your phone."
---

# Export a Clash or Mihomo proxy profile for an Android test app

Check the selected proxies and app scope before turning on a client on your phone.

Workbench exports a Clash YAML profile alongside its other client formats. For a live Android test, use only proxy servers you control or have permission to use. Inspect the exported profile before import; do not upload it to a public conversion service.

Import the file locally into a compatible client. If the client supports per-app routing, select only a disposable test app. If you cannot verify which apps will use the profile, leave it disconnected. Open only your own credential-free test endpoint, then disconnect and confirm normal connectivity returns.

A client showing Android's VPN indicator does not turn a public proxy into your own VPN server. Workbench VPN for Android is a separate workflow for a privately managed server. Do not use an unknown public exit for accounts, messages or payment traffic.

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

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
