# Save traffic on the personal gateway

[Русский](media-budget.ru.md)

Enable the traffic saver when connecting one checked account in **My proxies**.
The setting lasts until you disconnect. The default is off. Other gateways,
private checks and provider synchronization are unaffected.

## Rotating gateway: keep media off the paid tier

On the rotating gateway, set `skip_paid_media: true` (and optional exact
`media_domains`) in the rotation policy or `gui-rotation.json`. It is off by
default. When enabled, requests that match the media suffix list on plain HTTP
or an exact hostname in `media_domains` (HTTP, CONNECT or SOCKS5) are never
sent through the `paid` tier. If a free tier exists, only free tiers are tried.
If only the `paid` tier is configured, the gateway refuses the request locally
with HTTP `403` or SOCKS5 code `2` and counts it in `savings.media_blocked_paid`.

Inside HTTPS tunnels and SOCKS5 streams, encryption hides the URL path and
response `Content-Type`. The gateway can only match the exact host name sent by
the client; it never decrypts HTTPS, looks up reverse DNS or guesses media hosts.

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
playback or fonts. To restore normal behavior, disconnect and reconnect with
the setting off.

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
