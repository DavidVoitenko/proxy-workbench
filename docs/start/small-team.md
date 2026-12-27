---
layout: guide
lang: en
title: "Small office, leaving staff and client profiles"
description: "Share access for up to ten people, revoke it when someone leaves, and keep agency client accounts separate."
entrance: expert
order: 34
---

# Small office, leaving staff and client profiles

[Русский](small-team.ru.md)

You run a small team or agency and need to invite up to ten people, cut off access when someone leaves, and keep client accounts separate.

1. Prepare trusted servers first. Check license and workplace rules ([Can I use Proxy Workbench at work?](use-at-work.md)). Use [your own server](own-server.md) or paid proxies owned by the team, never strangers’ free servers for work data.
2. Invite up to ten people with limits and an expiry. In **Internet → All ways and settings → For experienced people → Share my internet**, set the number of guests (up to 20), daily traffic per person and days (1 to 365), preview open ports and send each person their own invitation ([Give others access](../vpn/access-for-others.md)). The sites guests open will see your IP address. For private subscriptions per device (up to 32 active grants, 60 s to 90 days) use [Device grants](../vpn/vpn-grants.md). For read-only API v1 access to pools or collections use [Team access](../gateway/team-access.md).
3. Revoke access when someone leaves. In **Share my internet**, press **Turn off** on that person’s row so everyone else keeps working (Hysteria 2 guests may need to reconnect). For device subscriptions, open **Sources → Manage device access** and choose **Revoke access** (or run `vpn-grants revoke`). For API keys, run `team-access revoke --key-id <ID>`.
4. Rotate shared static keys. Revoking a subscription stops future downloads, but cannot remove a static server key already saved on an old device. Replace that key on your server.
5. Separate agency client accounts (with client permission). Keep each client’s dedicated proxy in **My proxies**, or create one local TCP port per client in **Rotating Gateway → Group ports** ([Group ports](../gateway/group-ports.md)).
6. Bind each client port to its own browser profile. Export ports for the browser extension ([Browser groups](../gateway/browser-groups.md)) or send them to separate profiles with **To an antidetect browser** ([Antidetect browsers](../gateway/antidetect.md)).

## If it did not work

If your provider blocks incoming sharing, consider [your own server](own-server.md). Group ports start off after an app restart, so start them again when needed. If a former teammate still connects, make sure no separate static key was copied onto their device.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
