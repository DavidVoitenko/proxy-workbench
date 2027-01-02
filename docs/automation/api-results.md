# Results and export over the API
[Русский](api-results.ru.md)

Your script can pick proxies from the latest results, look up past checks and save a file for another program. First [check your list](../start/check-my-list.md).

## Connect my script

1. Open Proxy Workbench and turn on **Advanced mode** at the top.
2. Choose **API Keys** on the left.
3. If you have no key yet, press **Issue the first key**. The app shows the secret once.
4. Set your script’s server address to the one shown by the app, usually `http://127.0.0.1:8765` (without `/v1`, because the paths below already include `/v1`).
5. Add the header `Authorization: Bearer <key>` to each request. Replace `<key>` with your secret.

The key needs access to your collection. After the first administrator key is issued, the form starts with read-only permissions selected; tick more only if your script needs them. Use `read.results` for lists, `read.results.detail` for history, `export.create` to create files and `read.export.artifact` to read them.

Keep the key on your computer. Never enter passwords or use online banking through a stranger’s proxy.

## Pick the fastest proxies or get one at random

1. In your script, send `GET /v1/results/top?sort=speed&count=5`. The lowest response times come first.
2. Look in `items` for each address in `proxy` and its response time in `latency_ms`.
3. For a random choice, send `GET /v1/results/random?count=1`. You get at most as many proxies as qualify.

Add `country` with a two-letter code or `protocol` to narrow the choice, as in `GET /v1/results/top?country=<code>&count=50`. Both requests use fresh results by default. Without `count`, you get up to 10 for `top` or one for `random`. The limits are 1,000 and 100 respectively.

## Find specific addresses and see how one changed

1. In the previous reply, copy the `endpoint_id` values you want.
2. Send `GET /v1/results/selection?endpoint_ids=id1,id2`. Replace `id1,id2` with those values, separated by commas without spaces.
3. Pick one entry from `items`. Only fresh matches appear, 100 at a time. If `next_cursor` is not empty, repeat the request with it as `cursor`.
4. Send `GET /v1/results/{id}/observations` with that entry’s `endpoint_id` in place of `{id}`.
5. Compare the checks in `items` by `finished_at`. The newest come first, 200 at a time. For older ones pass `next_cursor` as `cursor`.

You can also use `192.0.2.10:8080` in place of an ID if that is the address in your results. The API stores no named selections: a request with `selection_id` alone is refused.

## Save selected results without changing the active list

1. In your script, take the IDs from one collection and one check profile.
2. Set `Content-Type: application/json` and `Idempotency-Key: <uuid>` for this request. Use a new UUID for each new export.
3. Send `POST /v1/exports` with the JSON below. Replace the three example values for the collection, profile and endpoints with your own.

   ```json
   {"kind":"selection","collection_id":"c1","profile_id":"p1","endpoint_ids":"id1,id2","format":"csv"}
   ```

4. Save the full `202` reply. The files have already been written. Check `exported` for the number of proxies included.
5. Send `GET /v1/exports/{id}` with `artifact_id` from the reply in place of `{id}`. Keep `job_id` for the job only.
6. Check `item.state` and `item.expires_at`. The names in `item.manifest_json` tell you which files you can download.

A selection needs 1 to 1,000 addresses in `endpoint_ids`. To save the whole list, send `"kind":"published"`: it also replaces the active list. The `format` field picks a file from the set the app creates.

## Check what my program can use and download the file

1. In the saved `POST` reply, find your file under `compat.files`, for example `clash.yaml`.
2. Check `unsupported_total` for that file. The `rows` list shows examples with `proxy`, `reasons` and `detail`.
3. To look up the saved export later, send `GET /v1/exports/{id}/compatibility` with the same `artifact_id`. An empty `item.compat` means the report is missing. Use the saved reply from step 1.
4. Send `GET /v1/exports/{id}/download/{name}` with the same ID. Replace `{name}` with an exact name from `item.manifest_json`, for example `ranked.csv`.
5. Save the response body directly as the file.

## If it did not work

- **E_STATE_NO_SNAPSHOT**. Run a check before you export.
- **E_STATE_NOT_FOUND**. Check the result or export ID and the collection your key can read. For a download, copy the filename from `item.manifest_json`.
- **E_VALIDATION_FIELD**. If the error lists `format` and `files`, choose an available format. For example, use `csv` for `ranked.csv`.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
