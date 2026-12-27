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

```sh
python -m proxy_workbench.proxies.sources.discovery check https://list.example/proxies.txt
python -m proxy_workbench.proxies.sources.discovery list
python -m proxy_workbench.proxies.sources.discovery approve PROPOSAL_ID
python -m proxy_workbench.proxies.sources.discovery dismiss PROPOSAL_ID
```

Each proposal is stored in `source-proposals.json` inside your data folder with:

- `url`, `name`, `origin`
- `license` (detected SPDX identifier or `unknown`)
- `unique_candidates`, `sampled`, `alive` and `forged`
- `status` (`proposed`, `approved` or `dismissed`) and `enabled: false`

## Safety rules

- Every fetch goes through `PolitePolicy` (per-site spacing, `Retry-After` and `robots.txt`).
- Already-known catalog URLs and previously saved or dismissed proposals are skipped.
- Private and loopback URLs are refused by default, and response size is strictly bounded.
- Approving a proposal marks it ready for manual import; it stays disabled until you add and enable it yourself.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
