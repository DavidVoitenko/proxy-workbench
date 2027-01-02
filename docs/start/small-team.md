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
2. For up to ten people with one shared IPv4 address on a dedicated Linux server, run the step-by-step team command ([A Linux server without a screen](../vpn/linux-server.md#team-server-for-up-to-ten-people)). It keeps sharing off until you pass `--confirm`, supports up to three devices per person, shows traffic limits per day, speed and expiry, and lets you update limits (`limits`) or print a `systemd` unit (`service`) without touching the system.
3. For sharing from your desktop instead, open **Internet → All ways and settings → With other people → Share internet with someone close**, set the number of guests (1 to 20), daily traffic per person (50 to 1,000,000 MB) and days (1 to 365), preview open ports and send each person their own invitation ([Give others access](../vpn/access-for-others.md)). The sites guests open will see your IP address. For private subscriptions per device (up to 32 active grants, 60 s to 90 days) use [Device grants](../vpn/vpn-grants.md). For read-only API v1 access to pools or collections use [Team access](../gateway/team-access.md).
4. Revoke everything for a leaving teammate in one action. In the team command (`python -m proxy_workbench.unblock.servers.team --data <path>`, shortened below to `team`), once the teammate has at least one device added, link each active device grant ID (`grt_...`) or guest API key ID (16 hex characters) with `team bind <member> <id>`. When someone leaves, preview with `team leave <member>` and confirm with `team leave <member> --confirm`: it revokes all their devices on the server, removes their old private invitation files, revokes linked device grants and guest API keys, and prints JSON with separate `closed` and `failed` lists. On desktop sharing, press **Turn off** on that person's row (other Hysteria 2 guests may need to reconnect).
5. Use work-account sign-in (OIDC) for the HTTP API when needed. Copy the ready-made example in [examples/team-oidc/](../../examples/team-oidc/compose.oidc.yml) (`oauth2-proxy` + `Caddy`): the API container stays on an internal-only Docker network without published ports, and when your OIDC provider allows refresh tokens (`offline_access`), disabling a work account closes access at the next `OIDC_COOKIE_REFRESH` check (15 minutes by default). This example gates HTTP/API access only; for VPN tunnels revoke the person with `team leave` or manage devices through your own Headscale/Tailscale network ([Use a personal Tailscale exit node](../gateway/tailnet-exit.md)).
6. Rotate shared static keys. Revoking a subscription stops future downloads, but cannot remove a static server key already saved on an old device. Replace that key on your server.
7. Separate agency client accounts (with client permission). Keep each client’s dedicated proxy in **Sources → My proxies**, or create one local TCP port per client in **Rotating Gateway → Group ports** ([Group ports](../gateway/group-ports.md)).
8. Bind each client port to its own browser profile. Export ports for the browser extension ([Browser groups](../gateway/browser-groups.md)), or export/send them to an antidetect browser with **To an antidetect browser** ([Antidetect browsers](../gateway/antidetect.md)) and assign them to profiles in that browser (or with `--profile` in the CLI).

## If it did not work

If your provider blocks incoming sharing, consider [your own server](own-server.md). Group ports start off after an app restart, so start them again when needed. If a former teammate still connects, make sure no separate static key was copied onto their device.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
