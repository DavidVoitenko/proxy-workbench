# Use a private collection with a legacy proxy_pool client

Run `proxy-workbench proxy-pool` on a trusted computer. It serves a
loopback-only compatibility API for **one private collection, profile and
revision**. It reads a current Workbench publication and rechecks the
measurement and membership in the workspace. It does not collect addresses,
start a check, relay traffic or change the shared gateway publication.

## Prepare the workspace

1. Check your own HTTP endpoints in a private collection and publish its
   results. Note the collection ID, profile ID and revision. A
   [stored-only run](../automation/api.md#checking-only-an-existing-collection) records
   checks without replacing the active publication. Publish the selection
   separately if you use that mode.
2. In [API Keys](../automation/api.md), create a dedicated reader with exactly
   `collections.read` and `read.results`. Restrict it to that one collection,
   with no pool scope. An administrator key, a global reader or a guest key
   will be refused. Provide the key through `PROXY_WORKBENCH_POOL_KEY` in the
   listener process. Keep it out of command lines and client URLs.
3. Choose a free local port. Omitting `--port` selects a temporary port and
   prints its number. Use the same data directory that produced the export.

```sh
proxy-workbench proxy-pool --data ./data \
  --collection "$COLLECTION_ID" --profile "$PROFILE_ID" --revision 1 \
  --port 8898 --confirm-local-access
```

**Any local program can read these endpoint addresses or remove them from
the adapter's view while the command is running.** The confirmation enables
this behavior so existing clients need only a new base URL. Use it on a
single-user machine. Stop with Ctrl+C. The listener binds to `127.0.0.1`,
checks the exact Host and rejects browser-origin and credential headers.

## Read the pool

Set the old client's base URL to `http://127.0.0.1:8898` or the port printed
at startup. Both forms with and without a final slash are accepted.
The JSON routes follow the [proxy_pool API](https://github.com/jhao104/proxy_pool/blob/master/api/proxyApi.py).
The plain-text route follows [ProxyPool's random endpoint](https://github.com/Python3WebSpider/ProxyPool/blob/master/proxypool/processors/server.py).

| GET request | Response |
| --- | --- |
| `/get` | One JSON record with a `proxy` field in IPv4:port form |
| `/all` | JSON array of eligible records |
| `/count` | JSON object with `count`, `http_type` and `source` |
| `/pop` | Return and remove one record from the current local view |
| `/delete?proxy=192.0.2.1:8080` | Remove that record from this view, with `src` equal to 1 if present, otherwise 0 |
| `/random` | One address as text, or up to 100 lines with `?count=N` |

For example, to read the current total, run
`curl --noproxy '*' http://127.0.0.1:8898/count`.
Use `?type=https` on get, all, pop or count to require a successful recorded
HTTPS target through the HTTP listener. An HTTPS proxy scheme alone does
not establish that evidence. An empty get or pop returns
`{"code":0,"src":"no proxy"}`. An empty random request returns 404.

A pop or delete is serialized with all other selections. It affects this
process until the next publication or restart. The underlying addresses,
measurements and memberships stay in Workbench.

## Eligibility and limits

- Only HTTP listeners represented by IPv4 and a port are eligible. No
  usernames, passwords, source identifiers, provider labels, free-form
  notes or exit addresses are copied. The source label is always
  `workbench`. Check counts describe the selected observation only.
- Each read passes through the local v1 permission and quota checks.
  The publication must be intact and match the pinned scope, request
  profile and current collection. Removed endpoints and mismatched or
  superseded measurements are excluded. Results require explicit expiry,
  a successful admission, a current membership and a maximum age of
  15 minutes. A local deny rule wins over previous success.
- A missing or changed publication, archived profile, revoked key, invalid
  access or more than 1,000 HTTP candidates fails the read with HTTP 503.
  Use a smaller dedicated collection if needed. No public list is used
  as a fallback. Only the six routes and options above are supported.
- To use a saved Fresh JSON file with an asyncio consumer, see the
  [offline ProxyBroker adapter](../automation/proxybroker.md).

## Schedule Redis updates

Follow the [private Unix socket and Redis requirements](pool-redis.md)
first. Use a dedicated Redis 7+ instance and an unused `pwb:` hash name.
To publish the current view at startup and every 30 seconds, append the
following options to the listener command.

```sh
--redis-socket "$REDIS_SOCKET" --redis-name pwb:approved --redis-every 30
```

The interval is 5–450 seconds, with a default of 60. Use `--redis-once`
with the same selection and Redis options, omitting `--port` and
`--confirm-local-access`, to write one expiring snapshot without an HTTP
listener. An independent process cannot take over an unexpired hash.

The publisher checks the previous hash and its exact deadline before
replacement. The TTL is capped by the first measurement or key expiry
and twice the interval. A failed authorization or invalid selection triggers
a guarded attempt to remove the previous snapshot on the next sync. If
Redis is unavailable the old TTL remains. A stopped publisher cannot
recall a copy a client has already read.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
