# Local HTTP Asset Cache

Proxy Workbench provides an explicit, opt-in, RAM-only cache and single-flight request coalescer for static HTTP assets in `proxy_workbench.gateway.http_asset_cache` and `Gateway.handle_http`. It is **disabled by default** (`asset_cache=None` / `enabled=False`).

## Start from the desktop

1. Open **Sources → My proxies**. Select one previously checked, authenticated entry that you own.
2. Select **Cache public HTTP assets for this connection**. Enter up to eight distinct origins you control, one per line. Include the HTTP scheme and optional port. Omit credentials, paths and trailing slashes.
3. Choose **Start private gateway** and review the exact destinations before you confirm. Clients that can reach this local port can share eligible public responses. The panel shows hits, misses, files and cache size. Stop the listener to discard its contents.

The local `personal/connect` action accepts `asset_cache_origins` with the same list. Omitting the field leaves caching off. Only the aggregate counters appear in `listener.asset_cache`. Access and local policy are checked before serving a hit and again after waiting for another response.

## Replay a development run offline

1. Start a private gateway with caching enabled. Send the first run through
   the local port and wait for **Cached files** to show the expected assets.
   Check the site's cache directives if the count is lower than expected.
2. Close active connections. Choose **Replay offline** and confirm. Wait for
   **Offline replay is on**. A pending handshake, unfinished request or an
   empty or expired cache prevents the switch.
3. Repeat the run against the same port. Only matching, unexpired files can
   be served. A missing file, a cookie, a query string, POST or CONNECT
   cannot reach the upstream. The gateway returns a local refusal, usually
   HTTP 504. SOCKS5 is refused during negotiation. **Offline misses** counts
   unsuccessful HTTP cache lookups. A policy refusal or tunnel request can
   be rejected before lookup.
4. Stop the listener to discard the recording. Starting another listener
   permits ordinary forwarding again. There is no automatic online fallback.

The recording is the set of eligible public assets still in this listener's
RAM. Normal size limits, eviction and original expiration times apply. It is
not a page archive. HTML, authenticated requests and HTTPS are outside the
recording. Offline mode applies only to this port. Other programs, direct
connections and other listeners remain independent.

### Local control

Read `listener.asset_replay` from authenticated `POST /api/personal/listener-status`
with an empty object. Only cache-enabled listeners have this field. Post
`{"binding":"<current binding>","confirm":true}` to
`/api/personal/asset-replay`. Check the returned `listener.asset_replay.active`
before starting the next run. A stale binding cannot change a new listener.
An idle listener with eligible files returns `entered: true` on its first
transition. A busy listener, an empty cache or a repeated request returns
`entered: false`. Refresh the listener state if the response was lost.

## Safety Boundaries

- **Loopback-only and pinned upstream**: The cache can only be enabled on a local loopback listener (`bind.local == True` and `bind.lan == False`) serving a single pinned trusted upstream (`pinned_upstream`) with no multi-proxy rotation. Passing an enabled cache to a LAN or non-loopback listener fails immediately with `ValueError`.
- **Explicit HTTP origins only**: Requests are eligible only for full `http://` origins listed in `allowed_origins` (no `https://`, no wildcards, no paths/queries/userinfo). There is no TLS interception and `CONNECT` tunnels always bypass the cache.
- **RAM-only**: Cached headers and bodies stay strictly in memory with LRU eviction and are cleared on `Gateway.shutdown()`. Nothing is written to disk.
- **During recording**: Uncacheable requests, misses, bypassed requests, and error paths preserve normal gateway forwarding, status codes, rate limits, and traffic accounting.

## Cacheability Rules

A request enters the cache and coalescer only when **all** of the following hold:

1. `GET` over HTTP/1.0 or HTTP/1.1 with no query string (`?`), no fragment (`#`), and no request body (`Content-Length: 0` absent or zero, no `Transfer-Encoding`).
2. Clean normalized path ending in a supported static asset extension:
   - **Images**: `.png`, `.jpg`, `.jpeg`, `.jfif`, `.gif`, `.webp`, `.avif`, `.ico`, `.bmp`, `.svg`, `.tif`, `.tiff`, `.apng`, `.jxl`
   - **Styles**: `.css`
   - **Scripts**: `.js`, `.mjs`
   - **Fonts**: `.woff`, `.woff2`, `.ttf`, `.otf`, `.eot`
3. Strictly allowlisted request headers (`Host` once matching the origin, `Connection`, `Proxy-Connection`, `Proxy-Authorization`, `Keep-Alive`, `User-Agent`, `Accept`, `Accept-Encoding` accepting `identity`). Requests carrying `Authorization`, `Cookie`, `Range`, `If-*`, `Cache-Control`, `Pragma`, `Origin`, `Referer`, or any non-allowlisted header bypass both cache and coalescing.

A response from `pinned_upstream` is cached and shared with waiting callers only when **all** of the following hold:

1. Exact `200 OK` status with unambiguous integer `Content-Length` (`<= max_object_bytes`, never `Transfer-Encoding: chunked`).
2. `Content-Type` matches the URL extension's asset family.
3. Explicit `Cache-Control` containing `public` and a positive `max-age` (and optional `immutable`), with no `private`, `no-store`, `no-cache`, `must-revalidate`, `proxy-revalidate`, `s-maxage`, `no-transform`, or unknown directives.
4. No `Set-Cookie`, `Vary`, `WWW-Authenticate`, `Content-Encoding`, `Content-Range`, `Pragma`, `Upgrade`, `Access-Control-*`, `Content-Disposition`, `Location`, or other non-allowlisted headers.
5. Valid RFC 9111 `Age` / `Date` / `Expires` freshness with remaining TTL `> 0`, capped by `max_ttl_seconds`.

## Single-Flight Coalescing

Concurrent identical cache-eligible requests share one in-flight leader key `(origin, clean_path, scope_key)` up to `max_waiters_per_key` and `coalesce_wait_timeout`. Waiters use `asyncio.shield` so a client timeout or cancellation never disrupts the leader. If the leader response fails validation, aborts, or times out, waiters wake up immediately and proceed with their own independent upstream requests after re-checking current gateway policies.

## Per-Request Admission, Isolation, and Invalidation

- **Every request** (including warm cache hits) still runs `auth_backoff`, gateway Basic/`407` authentication, `local_client` verification, `route_policy`, `_domain_blocklist`, `_media_filter`, pool/denylist/cooldown checks, `valid_until`/`expires` checks, and `traffic_budget` exhaustion checks.
- Cache keys isolate entries by `origin`, normalized path, `owner_id` / row `access_id`, `owner_session`, `exit_country`, `binding.pool_id`, and client `session`.
- Calling `set_binding()`, `set_denylist()`, changing policies/exports/credentials, or bumping `policy_version()` / failing `admission_check()` invalidates cached entries and aborts active coalescing immediately.

## Constructor API & Gateway Integration

```python
from proxy_workbench.gateway import server as gateway
from proxy_workbench.http_asset_cache import HttpAssetCache, HttpAssetCacheConfig

config = HttpAssetCacheConfig(
    enabled=True,
    allowed_origins=("http://127.0.0.1:8080",),
    pinned_upstream="http://127.0.0.1:9000",
    exit_country="DE",
    owner_id="acc-1",
    owner_session="sess-1",
    max_object_bytes=512 * 1024,
    max_entries=256,
    max_total_bytes=16 * 1024 * 1024,
    max_ttl_seconds=3600,
    max_waiters_per_key=32,
    coalesce_wait_timeout=10.0,
)
cache = HttpAssetCache(config)
server = await gateway.start(data_dir, asset_cache=cache)
```

`Gateway.state()['asset_cache']` exposes aggregate counts and configured limits (`enabled`, `entries`, `bytes`, `hits`, `misses`, `coalesced_hits`, `bypasses`, `evictions`, `expirations`, `invalidations`, `rejected_responses`, `inflight`, `replay_only`, `offline_misses`) without publishing origins, paths, upstream addresses, or credentials.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
