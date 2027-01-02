# Keep the site you need open

[Русский](site-fit.ru.md)

Does a site refuse the server, ask you to prove that you are a human, or load slowly? The app shows what opens, says who is to blame and finds a server through which the site works.

**The button you need: What opens and what is wrong with a site**

## See what opens

1. Open Proxy Workbench, choose **Internet** on the left and press **Connect**.
2. Press **What opens** under **You are connected**. **All ways and settings → What opens and what is wrong with a site** opens the same page.
3. Press **Check now**. The app checks YouTube, Instagram, TikTok, Facebook, X, Telegram, WhatsApp, Discord, ChatGPT, Claude, Gemini, Copilot and your own sites. Your sites come from the list [**Which sites must open?**](connection-checks.md#check-again-when-a-site-stops-opening)
4. Each site has one of three answers: **Opens**, **Does not open** or **Wants to see that you are a human**. Closed sites come first, and the reason stands under the name when it is known.
5. Press **Find another server** beside a closed site. The app looks for a server that opens this site and your needed sites. Until it is found, everything goes on through the present one. After a change check the other sites again: the answers of the old server say nothing about the new one. Your list of servers stays as it is, so the app can return to the old one later. To keep the site on the server that was found, [pin it](#pin-a-server-to-a-site).

Without a connection the check goes directly, and the sites see your usual address. This is written above the button. If you always hide your address, the app asks first. If only some sites go through the server, each is checked on its own way, and no other server is looked for.

## Find out what is wrong with one site

1. On the same page, under **What is wrong with this site?**, type the address or press one of the ready buttons. Press **Check**.
2. Read the answer:
   - **It is the site.** It refuses the address of the server, is silent, answers slowly or is broken itself. A sentence says which.
   - **It is the server.** It is slow or silent, and another one was fast a short time ago.
   - **It is your internet.** Several servers are slow at the same time.
   - **The site and the server answer quickly**, or **The reason is not clear.**
3. When another server can help, **Another server for this site** stands out. For YouTube, Netflix, Disney+, Prime Video, Twitch, Vimeo and CapCut there is **Check video**: the app opens a page with a video or with templates, but it plays nothing.

The check goes only through the server and uses at most half a megabyte. Without a connection another check finds the reason: [A site does not open?](connection-checks.md#find-out-why-a-site-will-not-open)

## Pin a server to a site

Does a site ask you to sign in each time because the address changes? Type it under **What is wrong with this site?**, choose a server in the list **One server for…** and press **Pin**. Nothing is pinned at the start.

From then on the site opens only through this server. When the server has gone, the site is closed, and the main screen asks:

- **Wait**: the site stays closed until the server is back.
- **Change to…**: the site moves to the server named on the button. **Choose another one** opens the list.
- **Remove the pin**: the site goes the usual way again.

**Pinned sites** are listed at the end of the page, each with **Remove**. Double protection, a chain, Tor and a server that you have chosen yourself come first: while they are on, the pins do not work.

## The same in a terminal

The commands are part of the finished program and need no Python:

- **Windows:** `proxy-workbench-cli unblock ...`
- **Mac:** `"/Applications/Proxy Workbench.app/Contents/MacOS/Proxy Workbench" unblock ...`
- **Linux:** the AppImage file and then `unblock ...`
- **Python package:** `proxy-workbench unblock ...`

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

The command sends one small request to the site and one small reference request through the same server, at most half a megabyte together. It never follows redirects or contacts the site directly.

The answer starts with a plain sentence and one code with numbers:

- `site`: the site itself refuses, asks for a robot check, or answers slowly while the reference is fast.
- `server`: the reference is slow or fails through this server, while another recent server check was fast.
- `network`: the reference is slow or fails and at least two other recent servers were slow too.
- `ok`: both the site and the reference answered quickly.
- `unknown`: there is not enough evidence to blame one side.

Add `--json` for machine-readable output.

## Refusals and the order of servers

- A refusal (`403`, `429`, or a Google search check) is different from silence. It does not remove a server from your list and does not penalize its protocol type. For the refused site, that server simply moves lower for a short time.
- When **Compare the direct way and the VPN** is on, all names of one site go one way. [More](network-modes.md).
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

In the window these are the buttons **Video services** and **Check video**. In a terminal:

```sh
proxy-workbench unblock media capcut
proxy-workbench unblock media video
proxy-workbench unblock media https://www.netflix.com/title/80057281
```

You can also pass `capcut` or `video` in `must_open` and with `retry`. The check opens the relevant section (such as CapCut templates or a specific HTTPS catalog page) through the current server and uses the same result codes as ordinary site checks (`site_country`, `site_captcha`, `site_refused`, and others). User-supplied URL query parameters are never echoed back in responses.

## Pin a server with a command

The same as the button **Pin**:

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
