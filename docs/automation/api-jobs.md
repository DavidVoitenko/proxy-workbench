# Profiles, jobs and schedules over the API
[Русский](api-jobs.ru.md)

Save the rules for a proxy check once, then run it from a script or on a schedule. You can follow each job as it runs.

## Collect addresses for a check

1. Open Proxy Workbench and [connect your API client](../start/api-mcp-n8n.md). Use the local API address from the app for all requests below.
2. Send `GET /v1/collections`. Pick an active collection and copy its `id`. Replace `COL` in the examples with that value.
3. Set `Content-Type: application/json` for JSON bodies. Give each new operation that changes data or starts a job its own `Idempotency-Key` header, up to 128 characters. Reuse it only to retry the same request.
4. Send `POST /v1/checks/collect` with `{"collection_id":"COL","mode":"collect_only"}`. This queues collection only. The addresses still need a check.
5. Save the returned `job_id`. Use it as `{id}` in `GET /v1/jobs/{id}` to see when collection finishes.

From a terminal, you can also collect addresses with `python -m proxy_workbench collect`.

## Check one proxy or repeat a check

1. In your API client, send `GET /v1/collections/{id}/members` with the collection ID.
2. Copy the proxy’s `canonical` value. Replace the sample address below with it. Leave out logins and passwords.
3. Send `POST /v1/checks/quick-test` with `{"collection_id":"COL","endpoint":"http://192.0.2.10:8080"}`. This starts a separate job for one address already in that collection.
4. For fresh measurements of up to ten HTTP proxies, send `POST /v1/checks/recheck` with `{"collection_id":"COL","protocol":"http","budget":{"max_items":10}}`. It selects collection members by protocol and limit. You cannot pass a list of result IDs.

Each request returns its own `job_id`. Strangers who run proxies can see which sites you visit. Never enter passwords or use online banking through their proxies.

## Follow a job and pick up where you left off

1. In an API client that reads server-sent events (SSE), open `GET /v1/jobs/{id}/events` with the returned `job_id`. Each request returns up to 200 currently saved events (or up to 1000 with `?limit=1000`) and then closes.
2. Read the event type in `event:` and the JSON in `data:`. Keep the last `id:` value for this stream.
3. To read newer events later, request `GET /v1/jobs/{id}/events?cursor=CURSOR` with that value in place of `CURSOR`.
4. For events from all jobs you can see, open `GET /v1/events`. Keep a separate cursor for this stream.

## Save a profile and see what changed

1. In your API client, send `GET /v1/profiles/presets`. Each ready set in `items` lists the IDs of its checks in `targets` and says in `rule` how many of them must pass.
2. Send `POST /v1/profiles` with `{"name":"web","targets":[{"id":"one","kind":"required"}],"attempts":1}`. Put an ID from a ready set in place of `one`, or pass the whole `targets`, `rule` and `k` of the set. Save the returned profile `id`.
3. Send `POST /v1/profiles/{id}/versions` with `{"revision":1,"attempts":3}` for the new profile. Pass the current revision. The server assigns the next number and keeps the other settings.
4. Send `GET /v1/profiles` to find the saved revisions. An ID ending in `@2` identifies version 2.
5. Send `GET /v1/profiles/{id}` for the name, revision and digest. Use the bare ID for the latest version or `GET /v1/profiles/{id}@1` for the first.
6. Send `POST /v1/profiles/{id}/validate` with `{}` to check the saved rules. On success you get `valid: true` and the settings in `profile.revisions[0].config`. To compare, validate the first version with `POST /v1/profiles/{id}@1/validate`.

## Try different rules without changing the original

1. In your API client, find the version to copy with `GET /v1/profiles`.
2. Send `POST /v1/profiles/{id}/clone` with `{"name":"web-copy"}`. Use the ID including the version suffix to copy that version.
3. Use the copy’s new ID in `POST /v1/profiles/{id}/versions` with `{"attempts":2}`. The original keeps its settings.
4. To retire the copy, send `POST /v1/profiles/{id}/archive` with `{}` and the copy’s ID. This archives all its revisions. They remain in the list with a date in `archived_at`.

## Run checks at regular intervals

1. In your API client, send `GET /v1/schedules` to see which names are taken. Keep the scheduler running for checks to start.
2. Send `POST /v1/schedules` with `{"name":"day","kind":"check","collection_id":"COL","interval_minutes":60,"window":{"from":"08:00","to":"18:00","timezone":"UTC"}}`. This allows hourly checks during the window. The name becomes the ID.
3. Send `GET /v1/schedules/{id}` with `day` as the ID. Look for `enabled` and `revision`.
4. To switch to half-hour intervals, send `PATCH /v1/schedules/{id}` with `{"revision":1,"interval_minutes":30}`. Replace `1` with the current revision.
5. Send `GET /v1/schedules/{id}/next-run`. Read `next_at` as Unix seconds. The plan uses the time zone and window. Check `reason` if the time is `null`. A planned time can still appear while checks are disabled.
6. Send `GET /v1/schedules/{id}/counters`. The `counters` field tracks requests, bytes and seconds for the current budget period. The separate `runs` list shows up to 50 recent runs, newest first.

## Pause checks or stop them for good

1. In your API client, confirm the schedule ID with `GET /v1/schedules`.
2. Send `POST /v1/schedules/{id}/disable` with `{}`. Future checks pause and the settings stay saved.
3. When you want checks again, send `POST /v1/schedules/{id}/enable` with `{}`. Look for `enabled: true`.

If you no longer need the schedule, send `DELETE /v1/schedules/{id}`. This removes it. The reply includes `deleted: true`.

## If it did not work

- **the object does not exist or is not available to this key**. Check the ID and access to the collection. For a quick test, copy an address from its members.
- **a field did not pass validation**. Read `error.details.field` and `error.details.reason`. For a time window, supply both `from` and `to` with different times.
- **the Idempotency-Key was already used with a different body**. Give the changed request a new `Idempotency-Key`.
- **cursor of another stream**. Reconnect with the last event ID from that same stream or omit `cursor` to start over.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
