# Save traffic on the personal and rotating gateways

[Русский](media-budget.ru.md)

Enable the traffic saver when connecting one checked account in **My proxies**:

1. Open Proxy Workbench and choose **Sources** on the left. In the simple view, open **More settings** first, then open **My proxies**.
2. Select one checked, working proxy with a password (not quarantined).
3. Tick **Save traffic for this session**.
4. Optionally enter exact domain names (one per line, up to 100) in **Media hosts to block on all protocols (optional)**.
5. Press **Start private gateway** and confirm.

The setting lasts until you press **Stop private gateway** or close the app. The default is off. Other gateways, private checks and provider synchronization are unaffected.

## Rotating gateway: keep media off the paid tier

On the rotating gateway, set `"skip_paid_media": true` (and optional exact `"media_domains"`) in `gui-rotation.json` in your data folder (with `"enabled": true`, `"paid"` in `"tiers"`, and a daily paid limit) or in `rotation.Policy`. It is off by default. The app’s **Change the exit automatically** panel and the `gateway --auto-change` CLI do not yet have controls for these two fields, and pressing **Save settings** in that panel resets both to off/empty in `gui-rotation.json`.

When enabled and `paid` is in the active tiers for a covered host, requests that match the media suffix list on plain HTTP or an exact hostname in `media_domains` (HTTP, CONNECT or SOCKS5) are never sent through the `paid` tier, and each such request increments `savings.media_blocked_paid` (visible in the gateway’s JSON `/status` or `POST /api/rotation` status, not on the UI counters line). If a non-paid tier (`public` or `personal`) is also configured, only non-paid tiers are tried. If only the `paid` tier is configured, the gateway refuses the request locally with HTTP `403` or SOCKS5 reply code `2`.

Inside HTTPS tunnels and SOCKS5 streams, encryption hides the URL path and response `Content-Type`. The gateway can only match the exact host name sent by the client; it never decrypts HTTPS, looks up reverse DNS or guesses media hosts. If the client sends only an IP address or a site serves images from the same host as ordinary pages, they cannot be separated without decryption.

## What gets blocked

- **Plain HTTP** checks the end of the URL path, ignoring case, the query
  and the fragment. Percent escapes in the path are decoded once.
  For example, `/cover.JPG?v=2` is blocked and `/article?next=cover.jpg`
  is allowed unless the host is on your list.
- **HTTP, CONNECT and SOCKS5** also block an exact destination name on your
  optional list, on any port. Blocking `media.example.org` affects everything
  on that host, including non-media pages, but leaves `other.media.example.org`
  alone.
- **HTTPS tunnels and SOCKS5** use only the name sent by the client. The
  gateway cannot see a path inside a tunnel. If the client sends only an IP
  address, the gateway does not look up a name. It does not decrypt traffic,
  inspect a response body or guess media hosts.

The ordinary HTTP path filter covers these suffixes.

| Type | Extensions |
| --- | --- |
| Images | jpg, jpeg, jfif, png, apng, gif, webp, avif, bmp, ico, svg, svgz, tif, tiff, heic, heif, jxl |
| Video and streaming | mp4, m4v, mov, webm, mkv, avi, mpg, mpeg, ogv, flv, 3gp, m3u8, m4s, mpd |
| Audio | mp3, m4a, ogg, oga, wav, flac, aac, opus, weba |
| Fonts | woff, woff2, otf, ttf, ttc, eot |

A suffix cannot establish the actual content type. Pages may lose images,
playback or fonts. To restore normal behavior, press **Stop private gateway**
and start it again with the setting off.

## Local API

Use the usual authenticated `POST /api/personal/connect` with a selected
account and explicit confirmation. Both traffic saver fields are optional.

```json
{
  "ids": ["<selected access ID>"],
  "confirm": true,
  "save_traffic": true,
  "media_domains": ["media.example.org", "fonts.example.org"]
}
```

With `save_traffic: true`, an empty or omitted list enables only HTTP path
filtering. Supply up to 100 unique ASCII domain names, using Punycode for
internationalized labels. Case and a single final dot are ignored. URLs, IP
addresses, single-label names, ports, wildcards, duplicates and invalid
labels reject the request with `invalid_request`. A nonempty domain list
requires `save_traffic: true`.

The listener refuses matching requests locally with HTTP 403 or SOCKS5
reply code 2 before queueing for a provider slot, choosing an upstream,
resolving it or sending data. Neither the [account budget](traffic-budget.md)
nor the [provider budget](../proxies/provider-budget.md) is charged. The filter keeps
no request log. The response and `POST /api/personal/list` show only
`listener.save_traffic`, `listener.media_domain_count` and
`listener.media_blocked` for this option. The count resets on disconnect.
It counts refusals, since the size of an avoided download is unknown.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
