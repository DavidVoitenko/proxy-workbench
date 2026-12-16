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
