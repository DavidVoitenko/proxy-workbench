# Public proxy stability

Open **Results → Details → Proxy stability** for one saved measurement.
The card reads the existing local observation log. It sends no requests to
proxies or sites and never changes admission, sorting, or the published list.

- **Passed / measured** counts confirmed outcomes in the last 24 hours and
  seven days, ending when you open the details. Both windows include the
  starting instant. A dash means there are no confirmed checks in that window.
- **Last confirmed success** is the newest qualifying pass in the available
  log. It can predate both windows.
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

The chart displays 20 observations and the separate check log displays up to
200. For the summary, the same indexed read can examine up to 4,096 candidates
for that address, with a 512 KiB limit per verdict and 48 MiB in total. The
card warns if a read limit was reached. It cannot reconstruct observations
that were never logged or have already been removed.
