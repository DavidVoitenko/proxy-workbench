# Keep the site you need open

[Русский](site-fit.ru.md)

These commands help when a site refuses the current server, asks for a robot check, or loads slowly.

## Switch to another server for one site

When you are already connected through a server, run:

```sh
python -m proxy_workbench.unblock.service retry example.org
```

The command checks `example.org` through the current server, remembers a refusal (`403`, `429`, or a robot check) for this pair of server and site for a short time, and tests other allowed servers in the background. It switches only to a server that opens both this site and every other required site, without weakening your address protection or chain rules. Your saved server list does not change.

If no replacement works, the current server stays in place. Nothing is sent directly past the VPN.

Add `--json` for machine-readable output.

## Find out why a site is slow

When you are connected through a server, run:

```sh
python -m proxy_workbench.unblock.service slow example.org
```

The command sends one small request to the site and one small reference request through the same server, keeping total traffic well below 2 MB. It never follows redirects or contacts the site directly.

The answer starts with one code and numbers:

- `site`: the site itself refuses, asks for a robot check, or answers slowly while the reference is fast.
- `server`: the reference is slow or fails through this server, while another recent server check was fast.
- `network`: the reference is slow or fails and at least two other recent servers were slow too.
- `ok`: both the site and the reference answered quickly.
- `unknown`: there is not enough evidence to blame one side.

Add `--json` for machine-readable output.

## Refusals and server order

- A refusal (`403`, `429`, or a Google search check) is different from silence. It does not remove a server from your list and does not penalize its protocol type. For the refused site, that server simply moves lower for a short time.
- When the public openness list (`opens.json`) contains rows for `instagram`, `reddit`, or `google_search`, the search uses them to put better countries first. If they are missing, everything works as before.
- The app keeps a small local memory of how servers answered by hour of day on each network (limited in size, kept for 14 days, deleted with removed servers). It changes only the order in which servers are tried and never overrides your chosen server, favourites, refusals, or protection rules.

## Check voice calls (Telegram, WhatsApp, Discord, Zoom)

When you are connected through a server, run:

```sh
python -m proxy_workbench.unblock.service calls telegram
python -m proxy_workbench.unblock.service calls all --switch
```

The command checks whether the current server carries UDP (via STUN Binding Requests through the proxy) and reaches official signaling endpoints for Telegram, WhatsApp, Discord, or Zoom without signing into any account. Nothing is sent directly past the VPN.

If the current server fails, the app tests other allowed servers in the background and suggests one that passes both calls and required sites. It switches only when you add `--switch` (or call `calls.check` with `"switch": true`). Desktop call apps need Whole computer (VPN) mode.

## Check CapCut templates and video services

When you are connected through a server, run:

```sh
python -m proxy_workbench.unblock.service media capcut
python -m proxy_workbench.unblock.service media video
python -m proxy_workbench.unblock.service media https://www.netflix.com/title/80057281
```

You can also pass `capcut` or `video` in `must_open` and with `retry`. The check opens the relevant section (such as CapCut templates or a specific HTTPS catalog page) through the current server and uses the same result codes as ordinary site checks (`site_country`, `site_captcha`, `site_refused`, and others). User-supplied URL query parameters are never echoed back in responses.

## Pin one server to a site or AI service

This feature is turned off by default. When you want a site or AI service (for example `chatgpt` or `claude`) to keep using the same server, run:

```sh
python -m proxy_workbench.unblock.service pin chatgpt
python -m proxy_workbench.unblock.service pin chatgpt --server SERVER_ID
python -m proxy_workbench.unblock.service pin list
```

While pinned, that site (and related AI service hosts) routes only through the chosen server. If the server disappears, fails health checks, or no longer meets your protection rules, the app does not switch servers silently and never sends the site directly. The site waits on `REJECT` and the app asks what to do:

```sh
python -m proxy_workbench.unblock.service pin chatgpt --answer wait
python -m proxy_workbench.unblock.service pin chatgpt --answer switch --server OTHER_ID
python -m proxy_workbench.unblock.service pin chatgpt --unpin
```

Double protection, chains, Tor, and manual mode take priority and pause per-site pins without weakening protection.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
