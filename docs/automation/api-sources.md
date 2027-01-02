# Sources over the API
[Русский](api-sources.ru.md)

Your script can find out where a proxy list comes from, add your own list and pause downloads. Compare saved checks to see which lists add working addresses.

## Connect my script

1. Open Proxy Workbench and turn on **Advanced mode** at the top.
2. Choose **API Keys** on the left.
3. If you have no keys yet, press **Issue the first key**. Your script needs `sources.read` for lists, previews and comparisons, and `sources.write` for changes and refresh jobs.
4. Set your API client's base address to the address of the running app, usually `http://127.0.0.1:8765` (without `/v1`, because the paths below already include `/v1`).
5. Set the header `Authorization: Bearer <key>` using your own API key. Keep it private.
6. Set `Content-Type: application/json` for requests with a body.

For each new change or refresh job, add a fresh `Idempotency-Key` header. Reuse its value only to retry the same request. See the [API guide](api.md) for examples.

## Find a supported list and see who publishes it

1. In your API client, send `GET /v1/sources/catalog`.
2. Keep entries in `items` whose `support` is `supported`. Two entries with the same `dataset_group` may publish the same list.
3. Send `GET /v1/sources`. The response includes catalog entries too. Look in `selected` for chosen IDs, `disabled` for paused downloads and `custom` for your own lists.
4. Send `GET /v1/sources/{id}` with the source ID in place of `{id}`.
5. Check `publisher` and `homepage` for the origin, `endpoints` for the addresses and `history` for past downloads.

For either list, pass `next_cursor` as the `cursor` query parameter on the next request until `next_cursor` is empty. Support tells you whether the app can read a list. The proxies still need a check.

## Add my own list or change its address

1. In your API client, replace the example URL with the address of your list.
2. Send `POST /v1/sources` with `{"url":"https://example.org/list.txt","format":"text"}`. Other formats are `json`, `csv`, `page_json` and `html`.
3. Save the returned `id`. The app selects the new source and enables downloads.
4. If the list moves, send `PATCH /v1/sources/{id}` with the new address, for example `{"url":"https://example.org/new.txt","revision":1}`. You can also change `format`.
5. Save the `id` from the latest response. The address and format determine the ID.

Only your own sources can be edited. The API requires a revision number in `revision` or `If-Match`, but the source handler does not check for intervening edits. Set `interval_minutes` on a schedule (`/v1/schedules`) and `max_bytes` on the collection job (`budget.max_bytes` or `collect_budget.max_bytes`) or schedule (`budgets.max_bytes`). The source rejects both settings.

## Pause downloads without losing my settings

1. In your API client, find the ID in `selected` from `GET /v1/sources`.
2. Send `POST /v1/sources/{id}/disable` with `{}`. The response shows `"enabled":false`.
3. To resume, send `POST /v1/sources/{id}/enable` with `{}`. Look for `"enabled":true`.

These requests accept only IDs already in `selected` or `disabled`.

## See what a refresh would do

1. In your API client, send `POST /v1/sources/{id}/refresh/preview` with `{}`.
2. Read `outcome`, `reason_code` and `next_attempt_at`. The app uses the public collection’s saved state. The preview gives a decision without listing future HTTP requests.
3. To record that decision as a job, send `POST /v1/sources/{id}/refresh` with `{}`.
4. Copy `job_id` from the HTTP 202 response.
5. Send `GET /v1/sources/{id}/refresh/{job_id}` with both IDs. Check `feed.last_error` and `diagnostics` for problems.

The job finishes immediately without downloading a list. The status request checks that the job exists and reads the source’s latest saved state. It does not track download progress. To fetch lists, [start a search](../start/find-free-proxies.md).

## See which lists add working addresses

1. In your API client, replace `A` and `B` below with two source IDs that have saved checks.
2. Send `POST /v1/sources/compare` with `{"sources":["A","B"]}`. Without dates, the report spans the available measurements.
3. Compare `overlaps` with `unique_admitted` in each entry of `rows`. The latter counts addresses that passed and came only from that source among those compared.
4. Read `cost` for the time, bytes and attempts per accepted address. A missing value can mean no address passed.
5. For two suppliers, send `POST /v1/sources/compare/suppliers` with `{"sources":["A","B"],"left":"A","right":"B"}`. Keep all three fields.
6. Before comparing `left` and `right`, check `equal_terms`. If it is `false`, read `warnings` to see why.

Comparisons use saved results. If your key is limited to collections, include an allowed `collection_id` in the request (for `cohorts`, once for all periods or inside each one).

## Compare the same lists over time

1. In your API client, set `start` and `end` in each period below to Unix times in seconds. The start is included and the end is excluded.
2. Replace `A` and `B` with the same source IDs for all periods.
3. Send `POST /v1/sources/compare/cohorts` with `{"sources":["A","B"],"cohorts":[{"start":1735689600,"end":1735776000},{"start":1735776000,"end":1735862400}]}`.
4. Compare the `rows` in each entry of `cohorts`. Read `warnings` before combining figures from different periods.

Use 2 to 32 periods. You can put `collection_id`, `profile_id`, `profile_revision` and `min_success` once beside `cohorts`: they count for every period. A value inside a period replaces the shared one.

Never enter passwords or use online banking through a stranger’s proxy.

## If it did not work

- **the source is already added**. Find its ID in `custom` from `GET /v1/sources` and edit it with `PATCH`.
- **E_STATE_NOT_FOUND**. Check the latest source ID. For a pause or restart, check `selected` and `disabled` too.
- **SOURCE_NEVER_FETCHED**. [Run a search](../start/find-free-proxies.md) with the source enabled, then repeat the preview.
- **E_STATE_NO_SNAPSHOT**. Run a check for the chosen sources before comparing them without dates.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
