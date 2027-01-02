---
layout: guide
lang: en
title: "Discover new open proxy lists"
description: "Find candidate public lists, check their license, alive count and site-forgery count without enabling them automatically."
entrance: proxies
order: 28
---

# Discover new open proxy lists

[Русский](source-discovery.ru.md)

The discovery helper checks candidate open proxy lists and saves them as proposals only. It never modifies `sources.json` and never enables a new source by itself.

## Run discovery and review proposals

Run `check` with one or more public list URLs (pass `--data /path/to/data` before the subcommand if you use a custom data folder). Copy the `id` value from the JSON output (for example `prop-...`) into `PROPOSAL_ID` for `approve` or `dismiss`:

```sh
python -m proxy_workbench.proxies.sources.discovery check https://list.example/proxies.txt
python -m proxy_workbench.proxies.sources.discovery list
python -m proxy_workbench.proxies.sources.discovery approve PROPOSAL_ID
python -m proxy_workbench.proxies.sources.discovery dismiss PROPOSAL_ID
```

Each proposal is stored in `source-proposals.json` inside your data folder with:

- `id`, `url`, `name`, `origin`, `checked_at`
- `license` (detected SPDX identifier or `unknown`)
- `unique_candidates`, `sampled`, `alive` and `forged`
- `status` (`proposed`, `approved` or `dismissed`) and `enabled: false`

## Safety rules

- Every fetch goes through `PolitePolicy` (per-site spacing, `Retry-After` and `robots.txt`).
- Already-known catalog URLs and previously saved or dismissed proposals are skipped.
- Private and loopback URLs and endpoints are refused by default, redirects are not followed, response size is capped at 2 MiB (up to 50,000 parsed lines), and `check` probes a sample of up to 30 addresses by default (`--sample`, max 50), skipping your local denylist. If a URL is skipped or rejected, `check` prints `[]`.
- Approving a proposal marks it ready for manual import; it stays disabled until you add and enable it yourself.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
