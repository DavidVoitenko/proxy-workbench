# Pools and collections over the API
[Русский](api-pools.ru.md)

Keep proxy addresses in a collection. Your script can ask a pool to keep a set number of working proxies ready and reserve some for a task.

## Connect my script

1. Open Proxy Workbench and turn on **Advanced mode** at the top.
2. Choose **API Keys** on the left. If you have no key yet, press **Issue the first key**. The app shows the secret once and grants the rights needed below. To restrict access, use a key created over `POST /v1/keys` with `collections.read`, `collections.write`, `pools.read` and `pools.write` for the lists and pools you need.
3. Set the base address in your HTTP client to the app’s local address, usually `http://127.0.0.1:8765` (without `/v1`, because the paths below already include `/v1`).
4. Set `Authorization: Bearer <key>` with your key. For JSON bodies, set `Content-Type: application/json`.
5. Give each new `POST`, `PATCH` or `DELETE` a unique `Idempotency-Key` header. Reuse it only to retry the same request after a lost reply.

Replace the values in braces with IDs from your replies. The addresses below are examples only. Use your own proxies. Never send passwords or use online banking through a stranger’s proxy.

## Make a list and edit one address at a time

1. In your HTTP client, send `POST /v1/collections` with `{"name":"Daily","kind":"own"}`. Save the returned `id`.
2. To rename the list, get its current `revision` with `GET /v1/collections/{id}`.
3. Send `PATCH /v1/collections/{id}` with `{"name":"Morning","revision":1}`. Replace `1` with the revision you read.
4. Add one proxy with `POST /v1/collections/{id}/members` and `{"endpoint":"http://192.0.2.10:8080"}`.
5. Find its `canonical` address and `endpoint_id` in `GET /v1/collections/{id}/members`.
6. To remove it from this list alone, send `DELETE /v1/collections/{id}/members/{endpoint_id}`.

For either kind of member list, pass `next_cursor` as `cursor` on the next request until it is empty.

## Combine two lists or replace one

1. In your client, find the source and destination IDs with `GET /v1/collections`. Use the destination as `{id}`.
2. Save the current list from `GET /v1/collections/{id}/members` before replacing anything.
3. Choose one of the requests below.
4. Check the destination again with `GET /v1/collections/{id}/members`.

- **Keep the old addresses.** Send `POST /v1/collections/{id}/merge` with `{"from_collection_id":"{source_id}"}`. The source stays intact. The reply shows how many new addresses were added in `added`.
- **Use only the new list.** Send `POST /v1/collections/{id}/replace` with `{"format":"txt","content":"http://192.0.2.10:8080\nsocks5://198.51.100.20:1080"}`. Put one proxy per line. Addresses left out disappear from this collection. Use real public IPs here. The default import rules reject the example ranges.

## Keep enough proxies ready

1. In your client, get the collection ID with `GET /v1/collections`. If you have never run a check, [check your list](../start/check-my-list.md) first. The pool uses the last check’s profile unless you supply `profile_id`.
2. Send `POST /v1/pools` with `{"name":"daily","collection_id":"{collection_id}","desired":5,"minimum":2,"reserve":1}`. This asks for five in service and one spare. Below two, `below_minimum` becomes `true`.
3. To change the target and the age limit for results, send `PATCH /v1/pools/{id}` with `{"revision":1,"desired":6,"reserve":2,"policy":{"max_age_seconds":3600}}`.
4. Start automatic refills with `POST /v1/pools/{id}/start` and `{"watch":true}`. The first refill runs immediately. Look for `watching` set to `true`.
5. To stop automatic refills, send `POST /v1/pools/{id}/pause`. Existing members stay in the pool.

The pool name is its permanent ID, here `daily`. For pool edits the API expects `1` in `revision`. This is separate from `profile_revision`. Keep `minimum` at or below `desired`. A `policy` can hold `max_age_seconds`, `countries`, `cooldown_s` (how long a failed proxy rests) and `quota`, for example `{"exit_ip":1}` for proxies with different exit addresses. Sending a new `policy` resets omitted rules to their defaults.

## Find out why the pool is short

1. In your client, find the pool with `GET /v1/pools`.
2. Check its collection, profile and target with `GET /v1/pools/{id}`.
3. Read `GET /v1/pools/{id}/status`. Compare `served` with `desired`. The gap is `shortfall`. The last refill left a reason in `deficit_reason` and a retry time in `next_attempt_at` if known.
4. Look up each member’s `endpoint_id` and `state` with `GET /v1/pools/{id}/members`.
5. If results are missing or old, send `POST /v1/pools/{id}/recheck` with `{"protocol":"all"}`. The request waits until this separate check of the pool’s collection finishes, then returns `202` with a `job_id`.
6. Send `POST /v1/pools/{id}/refill` with `{}`. It selects proxies from saved results without contacting them. Check `served` and the breakdown in `deficit_reasons`.

## Reserve proxies for one task

1. In your client, send `POST /v1/reservations/acquire` with `{"pool_id":"daily","count":2,"ttl_s":300}`. You can request 1 to 64 proxies for 1 to 86400 seconds.
2. Check `granted` before using the proxies in `items`. You may get fewer than requested. Keep `lease_id` and `expires_at`.
3. To keep them longer, send `POST /v1/reservations/lease` with `{"pool_id":"daily","lease_id":"{lease_id}","ttl_s":600}` before expiry. The new time runs from now. A short value can end the lease sooner.
4. Report a failed attempt with `POST /v1/reservations/feedback` and `{"pool_id":"daily","endpoint_id":"{endpoint_id}","ok":false}`. Take `endpoint_id` from the item you used. A failure puts it in `cooldown` for this pool. A success (`"ok":true`) makes it `active`.
5. To free all the addresses early, send `POST /v1/reservations/release` with `{"pool_id":"daily","lease_id":"{lease_id}","state":"returned"}`.

Use the same API key to renew or release a lease. Reservations apply within one pool on one server process. Restarting it clears them.

Feedback leaves global reputation unchanged. The API lists any supplied `target_id`, `latency_ms` and `error_code` in `not_stored.fields`. It saves no separate rating for a site.

## If it did not work

- **no profile was given and no check has run yet**. Run a check or supply an existing `profile_id` when creating the pool.
- **a collection cannot be merged into itself**. Use two different collection IDs.
- **E_CONFLICT_REVISION**. Read the collection again. Check the changes before retrying with the current revision and a new `Idempotency-Key`.
- **E_LIMIT_QUEUE** on `acquire`. Wait `error.details.retry_after_s` seconds (also in the `Retry-After` header). If no proxy is free, check the pool status and refill it.
- **E_STATE_NOT_FOUND** on renewal. Check the pool ID, lease ID and API key. If the lease expired, request a new one.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
