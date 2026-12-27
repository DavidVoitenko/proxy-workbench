# Local Redis snapshots for proxy_pool

The optional adapter publishes one expiring hash in database 0 of a
dedicated local Redis 7+ server. It follows the
[proxy_pool Redis client](https://github.com/jhao104/proxy_pool/blob/master/db/redisClient.py)
and its [JSON record format](https://github.com/jhao104/proxy_pool/blob/master/helper/proxy.py).
Use a read-only consumer with the exact same table name. Operations that
pop, delete or update a proxy change the snapshot and block the next refresh.

## Before publishing

Use a standalone, disposable Redis instance with TCP, persistence and
replication disabled. Choose a private Unix socket in a directory controlled
by the current user. The socket must belong to that user, with no group or
other access. Its immediate directory must have the same owner and no group
or other write permission. Neither may be a symbolic link. The adapter does
not accept server URLs, credentials or command paths. It uses a bounded RESP
request over the socket with no extra Python dependency.

Treat this local instance as sensitive. The hash necessarily contains the
published proxy addresses. Other clients with access to the instance may
read them or observe commands, even after the snapshot expires. Keep logs,
diagnostics and access to the socket private. No authentication data from
the source, provider names, exit addresses or API keys belong in these rows.

## Publisher contract

Call `pool_redis.push(socket_path, name, rows, ttl=seconds)`. It returns
the number of unique rows written. The caller must authorize the collection,
pin the approved profile revision and select fresh, confirmed results before
each call. The adapter does not read Workbench storage or verify access.

- Use an absolute socket path and a dedicated name such as `pwb:approved`.
  After `pwb:`, use 1–64 ASCII letters, digits, underscores, dots or hyphens,
  beginning with a letter or digit.
- Supply at most 1,000 distinct records. Each hash field is a canonical IPv4
  address and decimal port. Its UTF-8 JSON value contains exactly the nine
  fields below. The example uses a documentation address.

```json
{"proxy":"192.0.2.1:8080","https":true,"region":"DE","source":"workbench","check_count":1,"fail_count":0,"last_status":1,"last_time":"2026-12-16 12:00:00","anonymous":""}
```

- `https` is a boolean, `region` is empty or a two-letter uppercase code,
  and `last_time` is a UTC timestamp in the displayed format. The remaining
  metadata is fixed as shown. An empty `anonymous` makes no anonymity claim.
- Pass a positive TTL in seconds up to 900, bounded by the **earliest**
  remaining validity of any row. The deadline is set at call entry and
  rounded down to milliseconds. Redis checks it before replacing the hash,
  so time spent preparing and sending the update consumes the TTL.
- Pass an empty list with `ttl=0` to remove the publisher's snapshot. A
  missing key without an active lease is already empty. Stopping a publisher
  or revoking authorization cannot recall data already read by a consumer.

## Ownership and errors

A single Redis script checks the previous contents and exact expiration
before replacing or clearing the hash. It touches only the supplied key.
There is no ownership field for proxy_pool to mistake for an endpoint.
A process remembers the acknowledged image's checksum, socket identity
and deadline in memory. A pre-existing key is refused. A changed field,
different TTL or premature deletion invalidates the lease. Once the old
lease expires, a new publication requires a vacant key.

After a restart or an uncertain reply, wait for the prior key to expire
before trying again. A checksum detects changes to the observed image.
It cannot distinguish a byte-identical replacement with the same expiration
or authenticate another writer. This is why the instance and key must be
dedicated to a single publisher.

`RedisError` exposes a fixed code. `key_conflict` leaves the other writer's
data alone. `expired` requires a fresh selection. `redis_unavailable` can
mean that the server did not acknowledge a completed operation. Other
validation failures use `invalid_name`, `invalid_socket`, `invalid_rows`,
`invalid_row` or `invalid_ttl`.

Run `python -m unittest tests.gateway.rotation.test_pool_redis138` to exercise the adapter.
The integration cases start only their own temporary Unix-socket instance
and skip when the required local Redis tools are unavailable.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
