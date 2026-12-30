# Review and approve signed private searches from the terminal

**After 3.2.0, from source.** Use `signed-find` against your trusted
Workbench [control API](../automation/api.md#apply-signed-limits-to-one-private-search).
The server must have a verified [signed release](region-presets.md#review-and-install)
and the trusted publisher key. Choose your own private collection and
a saved HTTPS profile. Check the profile's targets and your permission
to contact them before approving any work.

Supply the existing scoped key privately through `PROXY_WORKBENCH_KEY`.
The key needs `jobs.submit` and `read.results`. For continuation it must
also have `jobs.read` and `jobs.control` from the start. Use the same key,
permissions, workspace and listener throughout. The client only contacts
`127.0.0.1`, ignores proxy settings and refuses redirects. If the port
differs from 8765, add `--api-port PORT` to both preview commands.
Confirmations and retries use the port recorded in the corresponding file.

## Start a search

Use a fresh filename inside a private local directory you own. The examples
assume you are in that directory and the Python package is on the import path.
Use the IDs and revisions from your workspace. This preview creates no job.

```sh
python -m proxy_workbench signed-find plan first.plan \
  --collection "$COLLECTION_ID" --profile "$PROFILE_ID" --profile-revision 1 \
  --region DE --region-revision 7 --want 3 --workers 2 --rate 5 \
  --max-items 5 --max-seconds 45 --max-requests 20 --max-bytes 32768
```

- `--region` selects signed limits. Use `--countries DE,NL` and
  `--protocol http` separately to filter members. The queue only uses
  eligible private manual or imported entries. No sources are loaded.
- Check the collection, profile, counts, exclusions, evidence and budget.
  The item cap is 500. `budget.max_bytes` covers the whole queue.
  `region.effective.max_bytes` limits each response.
- Read `region.warning` and compare the publisher and release fingerprints,
  revision, expiry, signed options and effective limits with your approved
  release. Timestamps are Unix seconds. The preview expires at
  `expires_at`, at most 60 seconds after creation.

To approve that exact queue and its signed limits, replace `CODE` with
the displayed `review_code`. This step can start real checks.

```sh
python -m proxy_workbench signed-find run first.plan --confirm-plan CODE --confirm-region
```

Keep the returned `job_id`. To read current progress and any interruption
with `jobs.read`, replace `JOB_ID` in the following command. Include the
same `--api-port PORT` when needed. [watch-jobs](../automation/watch-jobs.md#inspect-recovery-for-several-jobs)
only reads the job.

```sh
python -m proxy_workbench watch-jobs --job JOB_ID --snapshot-recovery
```

## Continue a paused job

Check connectivity and the affected services first. Request a fresh review
of the [remaining work](../automation/api.md#resume-an-interrupted-signed-search).

```sh
python -m proxy_workbench signed-find resume-plan next.plan --job JOB_ID
```

Check the job, pause reason, pending positions, signed limits, cumulative
`spent`, `last_pass`, crash `reservation` and `budget_remaining`.
The balance already deducts the reservation. Time can continue to accrue.
If `can_resume` is false, there is no code or plan file. Wait until
`next_attempt_at` and review again. Nothing is scheduled automatically.

To authorize one more pass on those pending positions, use the new
`review_code`. The client sends the reviewed `last_seq` and cannot add
items or increase the original budget.

```sh
python -m proxy_workbench signed-find resume next.plan --confirm-resume CODE --confirm-region
```

## Recover a lost confirmation response

If `run` or `resume` lost its response, use `replay` with the file for that
specific approval. For example, after a lost continuation response, run

```sh
python -m proxy_workbench signed-find replay next.plan
```

For the first submission use `replay first.plan`. The client records approval
before sending and resends the identical request with the original idempotency
key. If the first request never reached the server, replay can still start
the approved work while the preview is valid. An accepted request returns a
receipt for the same job, even after preview expiry. Its state can reflect the
original acknowledgement. Read current progress separately with `watch-jobs`.

Keep the files private and out of version control. They are authenticated
with your API key and contain private IDs, the approval token and the
idempotency key. They are unencrypted and omit the API key. Use a new file
for each new review. A changed key or file invalidates confirmation.
On `plan_expired` or `api_http_409`, check job status, permissions, service
delays and the installed release before reviewing again. The client never
falls back to an unsigned run. Exit status 0 means a report or receipt was
returned, 2 indicates an error and 130 indicates interruption.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
