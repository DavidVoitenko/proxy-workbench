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

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
