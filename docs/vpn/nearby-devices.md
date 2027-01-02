---
layout: guide
lang: en
title: "Use home devices with the VPN on"
description: "Check whether Chromecast, AirPlay, printers, cameras and smart home devices are visible in whole-computer VPN mode, fix local routes for one connection, or close local access on public networks."
entrance: open
order: 13.6
---

# Use home devices with the VPN on

[Русский](nearby-devices.ru.md)

When the VPN runs for the whole computer on Windows, macOS or Linux, local discovery traffic can stay inside the tunnel. This panel lets you check whether Chromecast, AirPlay, printers, cameras and smart home devices reply, open local discovery routes for the current connection, or close local access before joining a public network.

## Where to find it

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Open **Can I see my home devices?**.

Opening the panel only reads your saved choice. No discovery requests are sent until you press the check button.

## What works while the VPN is on

Printing, sound over AirPlay, video to Chromecast, a home camera and a smart home work in the usual mode, and their traffic stays at home. This is checked every night on Linux with real programs: CUPS prints to a virtual printer by its address and by its name, sound goes to shairport-sync, a film to a Chromecast receiver, a camera gives video over UDP and TCP, and a HomeKit lamp answers. Nothing leaves past the VPN.

If a program of yours does not see a device all the same, check it below. Some programs look for devices through the VPN and find none.

**Printer.** Is the local access closed while this computer has a printer in the home network? Then the page **Internet** shows a tile **Printer at home**. Press it and choose **Restore previous rules**.

## Check devices at home

1. Make sure the VPN is connected in **Whole computer, every program (VPN)** mode.
2. On a home network you trust, press **I'm home. Check now**.

The check sends a single, link-local burst of mDNS (port `5353`, `224.0.0.251` and `ff02::fb`) and SSDP (port `1900`, `239.255.255.250` and `ff02::c`) queries directly on your local network interface, with hop limit 1. Other devices on that network can see the request and your local address outside the VPN.

The reply shows:
- How many local addresses answered and which service types were seen (Chromecast, AirPlay, printer, camera or video stream, media player, smart home, or other device). It never fetches device pages or stores device names.
- What may be blocking discovery if replies are missing or restricted.

## Fix discovery for this connection

If your router can be identified and the panel offers **Fix discovery outside the VPN for this connection**, press it.

This applies only to the current VPN session and keeps the kill switch active if the VPN drops. It excludes these private and link-local ranges from the VPN tunnel:
- Private IPv4 ranges (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`).
- IPv4 multicast and limited broadcast (`224.0.0.0/4`, `255.255.255.255/32`).
- IPv6 link-local addresses and link-local multicast (`fe80::/10`, `ff02::/16`).

What stays protected:
- DNS traffic on port `53` stays inside the VPN and is blocked outside it, including `.local` queries to the router.
- Carrier-grade NAT (`100.64.0.0/10`), TUN internal addresses (`198.18.0.0/15`), and unique local IPv6 (`fc00::/7`) are not excluded.
- If the network or router changes, the temporary home exception turns off and local access closes automatically.
- Protection settings (**Always hide my address**, double protection, Tor, strict network mode, or a chain of servers) always win over local exceptions.

## Close local access on a public network

Before joining Wi-Fi in a hotel, cafe or airport, press **Close local access**.

The app saves this choice across restarts. In whole-computer VPN mode, private and multicast routes are blocked, no discovery requests are sent, and the kill switch stays active.

To return to the default behavior, press **Restore previous rules** and confirm the prompt. Only do this on a network you trust.

## If devices still do not appear

- **Guest Wi-Fi or client isolation.** Many routers keep Wi-Fi devices from seeing each other, or put phones and computers on different bands or subnets.
- **macOS Local Network permission.** Allow local network access for Proxy Workbench in System Settings if macOS blocked the request.
- **Windows firewall profile.** On a Public network profile, Windows Firewall may block mDNS and SSDP even when VPN routes are open.
- **Protection mode is on.** Turning off **Always hide my address** or double protection is required before opening local access.

This feature currently covers whole-computer VPN mode on desktop computers (Windows, macOS and Linux). It does not change Android app settings.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
