---
layout: guide
lang: en
title: "Inspect a Clash profile before testing on Android"
description: "Check the selected proxies and app scope before turning on a client on your phone."
---

# Inspect a Clash profile before testing on Android

Check the selected proxies and app scope before turning on a client on your phone.

Workbench exports a Clash YAML profile alongside its other client formats. For a live Android test, use only proxy servers you control or have permission to use. Inspect the exported profile before import; do not upload it to a public conversion service.

Import the file locally into a compatible client. If the client supports per-app routing, select only a disposable test app. If you cannot verify which apps will use the profile, leave it disconnected. Open only your own credential-free test endpoint, then disconnect and confirm normal connectivity returns.

A client showing Android's VPN indicator does not turn a public proxy into your own VPN server. Workbench VPN for Android is a separate workflow for a privately managed server. Do not use an unknown public exit for accounts, messages or payment traffic.

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
