# Access to the API
[Русский](api-access.ru.md)

Give a script temporary access to results, pause a key or find out who changed it. You can also check whether the API is ready and save gateway settings.

## Connect my HTTP client

1. Open Proxy Workbench and turn on **Advanced mode** at the top (on a narrow window, open **Settings** and switch **Interface** to **Advanced**).
2. Choose **API Keys** on the left.
3. If you have no administrator key yet, press **Issue the first key**.
4. Save the secret in a password manager. You see it only once.
5. In your HTTP client, enter the **Base address** shown under **Your keys** up to but excluding `/v1`. The paths below already include it.
6. Set the header `Authorization: Bearer SECRET`. Replace `SECRET` with your administrator secret. Keep it out of URLs and scripts you share.

For each new `POST`, `PATCH` or `DELETE`, add a fresh header such as `Idempotency-Key: change-001`. Reuse the value only to retry the same request. Send JSON with `Content-Type: application/json`. Where no body is shown for a change, use `{}`.

## Check whether my script can start

1. In your HTTP client, send `GET /v1/health`. On the local loopback address this works without a key. A reply means the server answers, even if `state` is `error`.
2. Send `GET /v1/readiness` with a key that has `read.status`. Wait for `ready` to be `true`. This means the server can read the results.
3. Check `available` before asking for a proxy. Even a ready server can have zero fresh results.
4. Send `GET /v1/capabilities`. Look under `protocols`, `formats` and `probes` for what this version supports. The API reports `network.bind` as `loopback`. The list in `permissions` covers the installation, not just your key.

## Give a script read access for a day

1. In your HTTP client, send `GET /v1/collections` with your administrator key.
2. Copy the desired collection’s `id`. Omitting `collection_id` leaves the subscription unrestricted by collection.
3. Calculate tomorrow’s expiry in Unix seconds. In Python, use `import time` and then `int(time.time()) + 86400`.
4. Send `POST /v1/subscriptions` with `{"name":"report","collection_id":"COLLECTION_ID","expires_at":1900000000}`. Replace both the ID and the sample number with your values before sending.
5. Save the returned `secret` for the script’s Bearer header. It appears only once and allows reading status, results and export files. Keep the administrator key private.
6. Send `GET /v1/subscriptions` to check the subscription’s `id` and `expires_at`.
7. To end access early, send `POST /v1/subscriptions/{id}/revoke`. Replace `{id}` with the subscription ID.

Without `expires_at`, access has no end date. Instead of a date you can send a length of time: `"max_age_seconds":86400` ends access a day after the request. If you send both, the earlier end counts.

## Pause a key and update its description

1. In your HTTP client, send `GET /v1/keys` with a key that has `admin.keys`.
2. Find the script’s `id`. Use it in place of `{id}` below. Keep your own administrator key active.
3. Send `POST /v1/keys/{id}/disable` to pause access.
4. Read the current description with `GET /v1/keys/{id}`.
5. To change it, send `PATCH /v1/keys/{id}` with `If-Match: 1` and `{"name":"report","purpose":"Daily results"}`. The API requires a revision number here but does not check it against the key. Someone else’s edits could be overwritten.
6. Send `POST /v1/keys/{id}/enable` to use the same secret again if the key has not expired.

From the terminal, with your administrator secret in `PROXY_WORKBENCH_ADMIN_KEY`, use `python -m proxy_workbench api-key disable ID` or `python -m proxy_workbench api-key enable ID`. Replace `ID` with the script’s key ID.

## Change a secret without stopping my script

1. In your HTTP client, send `POST /v1/keys/{id}/rotate` with `{"rotation_grace_seconds":3600}`. Use a key that has `admin.keys` and the script’s key ID.
2. Save the new `secret`. You see it only once. For the next hour the previous secret works too.
3. Give the script the new secret within that time.

Without `rotation_grace_seconds` the previous secret stops at once. Within that time it reads and runs what the key may do, but it no longer manages keys.

## Check who changed access and remove an old key

1. In your HTTP client, send `GET /v1/audit` with a key that has `admin.audit`. The newest entries come first.
2. Find the change by `operation` and `object_id`. The field `key_id` identifies the caller. Check `result` and `error_code` for the outcome.
3. Before removing a key, check its `id` and `state` with `GET /v1/keys`.
4. If you want to end access permanently and the key is still unrevoked, send `POST /v1/keys/{id}/revoke` with its ID. You cannot undo this with `enable`.
5. To remove the revoked record from the list, send `DELETE /v1/keys/{id}`.

## Find the gateway address and save limits and a pool

1. In your HTTP client, send `GET /v1/gateway/listeners` with `gateway.read`. Read `host` and `port` in `items`. `running` tells whether a proxy answers at this address right now.
2. Send `GET /v1/gateway/config` to find the current `revision`.
3. With `gateway.write`, send `PATCH /v1/gateway/config` with `{"max_per_proxy":4,"connect_timeout_s":10}`. Set `If-Match: 1` if the revision is 1, otherwise use the number you read. This saves a limit per proxy and a connection timeout in seconds.
4. Send `GET /v1/pools` with `pools.read` to find the pool’s `id`.
5. Send `GET /v1/gateway/bindings` to find the entry for your listener. Each listener name has one pool and its own `revision`.
6. Send `POST /v1/gateway/bindings` with `{"listener":"default","pool_id":"POOL_ID"}`. Substitute your listener name and pool ID. Use `If-Match: 1` for a new binding or the binding’s current revision for a replacement.
7. Check the saved choice in `items` with `GET /v1/gateway/bindings`.

The binding does not open a port. The API saves its settings separately from the desktop gateway. A reply with `restart_required: true` means the running gateway has not changed.

## If it did not work

- **the key has no permission for this operation** (`E_AUTH_PERMISSION`). Check the key’s rights. Managing keys and subscriptions needs `admin.keys`.
- **the revision is stale: read the object again and retry** (`E_CONFLICT_REVISION`). Read the settings or binding again. Review the changes before sending the new revision in `If-Match`.
- **only a revoked key can be deleted** (`E_STATE_KEY_NOT_REVOKED`). If you want to keep the option to resume access, leave the key disabled. Otherwise revoke it first.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
