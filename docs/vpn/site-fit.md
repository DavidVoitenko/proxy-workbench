# Keep the site you need open

[Русский](site-fit.ru.md)

These controls help when a site refuses the current server, asks you to prove that you are a human, or loads slowly.

**The button you need: What opens and what is wrong with a site**

## Start from buttons on a computer

1. Open Proxy Workbench, go to **Internet**, and press **Connect**.
2. Press **What opens** beside the connection status (or open **All ways and settings → What opens and what is wrong with a site**, **Speed and cleanliness → What opens and what is wrong with a site**, or the button inside **How it works → Three questions, one step → Connected, but nothing opens**).
3. In **What opens**, press **Check now**. You get the same list of popular services as on Android (YouTube, Instagram, TikTok, Facebook, X, Telegram, WhatsApp, Discord), AI services (ChatGPT, Claude, Gemini, Copilot), and your own required sites. Each row shows one of three answers:
   - **Opens**
   - **Does not open**
   - **Wants to see that you are a human**
4. On a closed or human-check site while connected, press **Find another server**. Your current connection stays on until a better server is found.
5. In **What is wrong with this site?**, enter a site address or press a ready chip (YouTube, Telegram, Instagram, ChatGPT, CapCut) and press **Check site**. The result turns `site`, `server`, `network`, `ok`, and `unknown` into plain sentences with three next steps right underneath:
   - **Another server for this site**
   - **Pin a server**
   - **Check video**
6. Under **Pinned sites**, you can remove any pin. When a pinned server disappears or fails checks, the site stays closed instead of switching silently, and a card on both the main screen and this panel asks whether to **Keep waiting**, **Switch server**, or **Unpin**.

## Use the same commands in a terminal

The installed command `proxy-workbench unblock` works from the packaged files on all three systems as well as from Python:

- **Windows:** `proxy-workbench-cli.exe unblock ...`
- **macOS:** `"/Applications/Proxy Workbench.app/Contents/MacOS/Proxy Workbench" unblock ...`
- **Linux AppImage:** `./Proxy-Workbench.AppImage unblock ...`
- **From source:** `python -m proxy_workbench.unblock.service ...`

## Switch to another server for one site

When you are already connected through a server, run:

```sh
proxy-workbench unblock retry example.org
```

The command checks `example.org` through the current server, remembers a refusal (`403`, `429`, or a robot check) for this pair of server and site for a short time, and tests other allowed servers in the background. It switches only to a server that opens both this site and every other required site, without weakening your address protection or chain rules. Your saved server list does not change.

If no replacement works, the current server stays in place. Nothing is sent directly past the VPN.

Add `--json` for machine-readable output.

## Find out why a site is slow

When you are connected through a server, run:

```sh
proxy-workbench unblock slow example.org
```

The command sends one small request to the site and one small reference request through the same server, keeping total traffic well below 2 MB. It never follows redirects or contacts the site directly.

The answer starts with a plain sentence and one code with numbers:

- `site`: the site itself refuses, asks for a robot check, or answers slowly while the reference is fast.
- `server`: the reference is slow or fails through this server, while another recent server check was fast.
- `network`: the reference is slow or fails and at least two other recent servers were slow too.
- `ok`: both the site and the reference answered quickly.
- `unknown`: there is not enough evidence to blame one side.

Add `--json` for machine-readable output.

## Refusals, site families, and server order

- A refusal (`403`, `429`, or a Google search check) is different from silence. It does not remove a server from your list and does not penalize its protocol type. For the refused site, that server simply moves lower for a short time.
- When **Compare the direct way and the VPN** is turned on, subdomains of one site (for example `shop.example`, `www.shop.example`, `api.shop.example`, and `cdn.shop.example`) share one decision so a page does not split across two paths. Shared hosting suffixes such as `github.io`, `pages.dev`, and `s3.amazonaws.com` stay separate per tenant. If one name fails on the chosen path, the whole family returns to the usual path.
- When the public openness list (`opens.json`) contains rows for `instagram`, `reddit`, or `google_search`, the search uses them to put better countries first. If they are missing, everything works as before.
- The app keeps a small local memory of how servers answered by hour of day on each network (limited in size, kept for 14 days, deleted with removed servers). It changes only the order in which servers are tried and never overrides your chosen server, favourites, refusals, or protection rules.

## Check voice calls (Telegram, WhatsApp, Discord, Zoom)

When you are connected through a server, run:

```sh
proxy-workbench unblock calls telegram
proxy-workbench unblock calls all --switch
```

The command checks whether the current server carries UDP (via STUN Binding Requests through the proxy) and reaches official signaling endpoints for Telegram, WhatsApp, Discord, or Zoom without signing into any account. Nothing is sent directly past the VPN.

If the current server fails, the app tests other allowed servers in the background and suggests one that passes both calls and required sites. It switches only when you add `--switch` (or call `calls.check` with `"switch": true`). Desktop call apps need Whole computer (VPN) mode.

## Check CapCut templates and video services

Press **Check video** in **What opens and what is wrong with a site**, or run:

```sh
proxy-workbench unblock media capcut
proxy-workbench unblock media video
proxy-workbench unblock media https://www.netflix.com/title/80057281
```

You can also pass `capcut` or `video` in `must_open` and with `retry`. The check opens the relevant section (such as CapCut templates or a specific HTTPS catalog page) through the current server and uses the same result codes as ordinary site checks (`site_country`, `site_captcha`, `site_refused`, and others). User-supplied URL query parameters are never echoed back in responses.

## Pin one server to a site or AI service

This feature is turned off by default. In **What is wrong with this site?**, enter a site or AI service, pick a server if you want a specific one, and press **Pin a server**, or run:

```sh
proxy-workbench unblock pin chatgpt
proxy-workbench unblock pin chatgpt --server SERVER_ID
proxy-workbench unblock pin list
```

While pinned, that site (and related AI service hosts) routes only through the chosen server. If the server disappears, fails health checks, or no longer meets your protection rules, the app does not switch servers silently and never sends the site directly. The site waits on `REJECT` and the app asks what to do in the window or in the terminal:

```sh
proxy-workbench unblock pin chatgpt --answer wait
proxy-workbench unblock pin chatgpt --answer switch --server OTHER_ID
proxy-workbench unblock pin chatgpt --unpin
```

Double protection, chains, Tor, and manual mode take priority and pause per-site pins without weakening protection.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
