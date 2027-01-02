---
layout: guide
lang: en
title: "Export OpenStreetMap places to a table"
description: "Save cafes, shops and other places in a small area to CSV or JSON with OpenStreetMap attribution and ODbL license."
entrance: proxies
order: 31
---

# Export OpenStreetMap places to a table

[По-русски](osm-places.ru.md)

The `places` command fetches places from OpenStreetMap through the Overpass API and writes them to CSV or JSON. Every exported file includes the source, copyright attribution and the `ODbL-1.0` license.

## Check a query offline first

Use `--dry-run` to validate your bounding box (`south,west,north,east`) and preview the Overpass query without making any network request.

```sh
proxy-workbench places --bbox 48.85,2.34,48.86,2.36 --category cafe --dry-run
```

## Export to CSV or JSON

```sh
proxy-workbench places --bbox 48.85,2.34,48.86,2.36 --category cafe --format csv --output cafes.csv
proxy-workbench places --bbox 48.85,2.34,48.86,2.36 --category shop=bakery --format json --output bakeries.json
```

Built-in categories: `all`, `cafe`, `restaurant`, `pharmacy`, `shop`, `hotel`, `bank`, `fuel`, `hospital`, `bar`, `bakery`, `supermarket`. You can also pass `key=value` for `amenity`, `shop`, `tourism`, `leisure`, `healthcare`, `office` or `craft`.

To send the request through a local proxy listener, add `--proxy http://127.0.0.1:8899`.

## Built-in limits

- **Area limit:** at most 25 km² per query (can be lowered with `--max-area`). Larger boxes are rejected before any request is sent.
- **Request rate limit (in-memory only):** within a single Python process (library calls to `fetch_places`), at most 10 requests per hour per endpoint, with a pause of at least 5 seconds between requests and `Retry-After` pauses on `429`, `503` or `504` (capped at 24 hours; 60 seconds default when the header is missing or invalid). The counter is not saved to disk, so separate `proxy-workbench places` CLI runs do not share it.
- **Response limits:** at most 4 MiB and 5,000 places per export. If the area has more, or the server ran out of time, the command says that the list is incomplete and `truncated` is `true`: choose a smaller area. The Overpass query timeout (`--timeout`) is bounded to 5 to 30 seconds (default 20 s; the HTTP client waits 5 seconds longer).
- **No automatic retries:** busy or refused responses stop immediately instead of repeating queries.

## Source and license in every file

- **CSV columns:** `osm_type`, `osm_id`, `name`, `category`, `address`, `phone`, `website`, `opening_hours`, `lat`, `lon`, `source`, `attribution`, `license`. Every row carries OpenStreetMap attribution and `ODbL-1.0` with the license URL.
- **JSON fields:** top-level `source`, `attribution`, `license` (`ODbL-1.0`), `license_url`, `bbox`, `area_km2`, `category`, `count`, `truncated` and `places`. Each entry in `places` also includes `source`, `attribution` and `license` with the URL.

Keep the attribution and ODbL-1.0 license when you share or publish exported tables.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
