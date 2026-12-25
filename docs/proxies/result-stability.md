# Public proxy stability

Open **Results → Details → Proxy stability** for one saved measurement.
The card and the **Stable only** filter read the existing local observation
log. They send no requests to proxies or sites and never change admission,
sorting, or the published list.

## Stable only

Choose **Results → Proxy stability → Stable only**. The filter can be
combined with country, network type, notes and tags. Save a view to
remember the choice. Copy, fresh download and recheck all use the same
filtered scope. The server verifies the selection again and rejects a
stale request. Refresh before retrying.

In the local desktop API send `stable_only=1` or include `"stable_only":"1"`
in the query object. Omit the field for all results. This does not change
the separate published HTTP API. The application reuses a rating across
pages only within the same publication, SQLite data version and time
window. No read transaction stays open between page requests.

**First seen** is the timestamp at which the address joined the current
public collection. It can differ from **First confirmed check**. Removing
an address and adding it again starts a new membership. If the known
membership started after this result, the card leaves the date blank.
Dates from other lists are never used.

The filter narrows the current publication. For an address to qualify, it
needs at least five confirmed checks in the last seven days. At least 80%
of the latest ten such checks (or all available if fewer) must have passed.
The newest confirmed check must be a success less than 24 hours old. A
site refusal or a network problem cannot turn a failure streak into a pass.
The filter can be used with any freshness view. A stable address can still
have an expired measurement.

The card's `stability.stable` flag uses the same rule. The displayed score
can include older checks. A score of 100 based on two passes does not qualify.
The rating excludes checks at the exact seven-day boundary. Re-evaluate the
selection when the latest success reaches 24 hours or the oldest contributing
check reaches seven days, whichever happens first.

Only a visible public result with the matching collection, profile, network
and access revisions qualifies. A timestamp tie among the contributing
observations leaves the rating unverified. If lifetime counts indicate a
missing prefix, all ten recent outcomes must be available. Reaching a history
read limit prevents qualification. The function uses a single SQLite read
snapshot and never resolves a credential.

## Reading the card

- **Passed / measured** counts confirmed outcomes in the last 24 hours and
  seven days, ending when you open the details. Both windows include the
  starting instant. A dash means there are no confirmed checks in that window.
- **Last confirmed success** is the newest qualifying pass in the available
  log. It can predate both windows.
- **First confirmed check** is the earliest confirmed check in the comparable local
  history. It can be a failure. The app leaves this date blank if it reached
  a read limit, the lifetime counters show missing records, or no check
  qualifies. It cannot establish when a provider first listed the address.
- **Mean latency** is calculated separately for 24 hours and seven days. Each
  confirmed pass contributes at most one saved measurement in milliseconds.
  The number beside each mean is its sample count. Missing, negative, nonfinite
  and nonnumeric values, and timings above the saved request timeout, are
  excluded. A measured zero is valid. An empty sample has no mean.
- **Consecutive failures** counts confirmed proxy failures back to the last
  confirmed success or the start of the available history, even beyond the
  most recent ten checks. Site errors and ambiguous network failures neither
  add to nor reset the count. A success resets it to zero. A dash means the
  count cannot be established, for example after a read limit or when a
  failure and the latest success share a timestamp.
- **Score out of 100** is the rounded success percentage for the latest ten
  confirmed checks, or fewer if the log is shorter. The counts in parentheses
  show how many passed and how many contributed. For example, 75 (3 / 4)
  represents three passes and one confirmed proxy failure. Older checks may
  contribute even when the seven-day window is empty.

A check counts once regardless of the number of attempts. A pass requires the
original saved success verdict and evidence of a successful transfer. An
explicit connection refusal or proxy authentication rejection, including HTTP
407, can count as a proxy failure. Site refusals such as HTTP 401 and 403,
timeouts, DNS errors, generic transport failures, and inconclusive results do
not lower the score. Checks with mixed causes do not establish a proxy failure.
The general check log and lifetime pass ratio still describe profile outcomes,
including site failures, so their numbers can differ.

## History limits

The summary uses the selected address, measurement collection, profile and
revision, network, and consumer access revision. The measurement must match
the published scope. Newer observations than the selected result are ignored.
A missing log, an unverifiable scope, or a cumulative pass count alone cannot
supply this history.

The local detail response adds `first_seen` (Unix seconds), `failure_streak`,
`avg_latency_ms_24h`, `avg_latency_ms_7d`, `latency_samples_24h` and
`latency_samples_7d` under `stability`. Missing dates, means and streaks are
`null`. Means are rounded to two decimal places. The chart and summary use
one history read. Refresh the table after a new publication to obtain a
current detail token.

The chart displays 20 observations and the separate check log displays up to
200. For the summary, the same indexed read can examine up to 4,096 candidates
for that address, with a 512 KiB limit per verdict and 48 MiB in total. The
card warns if a read limit was reached. It cannot reconstruct observations
that were never logged or have already been removed.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
