# Limit the optional speed test

In the scan settings, enter a file URL you are authorized to download.
Set the byte limit and **Total speed test timeout** in seconds. Leave the
URL empty to skip the test. Each address that reaches every configured
target successfully at least once can incur one download per pass.

The total timeout accepts **0.1 to 600 seconds**, including fractions.
Leaving it blank preserves the automatic duration and the identity of
existing profiles. An explicit timeout becomes part of the profile.

## CLI and profile

For a single address, set `PROXY`, `TARGET_URL` and `FILE_URL` to the values
for your test environment. This example allows 12 seconds per speed test,
up to 5 MB of file data and 4 seconds of waiting for each read.

```sh
python -m proxy_workbench test "$PROXY" --url "$TARGET_URL" \
  --speedtest-url "$FILE_URL" --speedtest-bytes 5000000 \
  --speedtest-timeout 12 --timeout 4 --deadline 90 --json
```

In a JSON profile, add `timeout_s` inside the existing `speedtest` object.
`--speedtest-timeout` can override that value when the file URL comes
from `--config`. Omit `timeout_s` to restore automatic timing.

## How the limits interact

The speed timer starts after request pacing and byte reservation. It covers
the connection, response headers and the entire download. New chunks do
not restart it. The connection timeout and the wait for each chunk still
apply. The job deadline and remaining byte allowance can stop the test
earlier. A shorter speed timeout does not shorten ordinary target checks.

A timed-out download records the bytes received. An interrupted sample
can provide `speed.partial_mbps` if at least 1,048,576 bytes arrived in two
or more chunks over at least 0.25 seconds. The estimate uses the time
between the first and last received chunks, excluding the final wait.
Only a completed, sufficiently large and long sample populates `mbps` for
ranking. An interruption of the whole job can leave the address pending.

## Interpret the result

Check `items[].speed` in the JSON output for each address. The speed test
measures the whole path to the file server. A single slow download cannot
identify which part of that path caused the delay.

| Result | What happened |
| --- | --- |
| `state: ok` | Enough data arrived and the download completed. A low `mbps` still counts as a measurement. |
| `CONTENT_TRUNCATED` | After HTTP 200 the body ended before its declared length or the body read failed. This can happen even before the first body byte. |
| `TIMEOUT` | A request operation timed out, for example while waiting for the next chunk. |
| `WHOLE_PROBE_TIMEOUT` | The total time for the speed test ran out. |
| `INSUFFICIENT_SAMPLE` | The sample was too small or brief, or the byte allowance ran out without proof of completion. |

At the byte limit the reader stops immediately. A matching `Content-Length`
can confirm completion only when no `Transfer-Encoding` overrides it.
With concurrent downloads, each `speed.bytes` counts its own body data up to
its reserved limit. Unused bytes return to the shared budget.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
