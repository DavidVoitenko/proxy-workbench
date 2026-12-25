# Pauses in scheduled public checks

A recurring check or recheck of the public collection gives an address a
15-minute pause after three consecutive confirmed proxy failures. Each
additional confirmed failure doubles the pause, up to six hours. The clock
starts at the latest confirmed failure. Only comparable observations from
the last seven days count, using the same collection, profile revision,
request network and anonymous access.

An explicit connection refusal or proxy authentication failure can count.
A target's HTTP 403, 429 or 503, local network trouble or incomplete
evidence cannot establish a proxy failure. An intervening confirmed success
ends the streak. Several retries in one measurement count at most once.

The scheduler checks the saved history when it creates a job and again
before measuring pending entries, including after a pause or restart.
An address already on hold stays outside that occurrence's frozen queue.
A newly confirmed pause before execution leaves a blocked queue entry
without a measurement. Neither case removes the address from the
collection. The next regular occurrence at or after the deadline can
include it. No timer or extra job is created for the deadline itself.

**Run now** keeps the manual selection and existing power, schedule and
budget rules. Direct checks, collection, export, refill and private
schedules do not use this calendar filter.

## Reading the counters

The scheduled run's `counters_json` and the job's execution checkpoint
record `quarantine_skipped` for the number of addresses skipped and
`quarantine_until` for the earliest observed pause deadline in Unix seconds
when available. This deadline describes the decision for that occurrence.
It does not promise a run at that instant. The counters contain no paused
addresses. `checked` covers the measured part of the queue only.

When no addresses remain, the job finishes as `partial`. The stop reason
is `E_PUBLIC_QUARANTINE` if a pause applied or `E_STATE_NO_OBSERVATION`
for an empty selection. The worker sends no requests, leaves the current
publication untouched and charges no additional budget. A resumed job
retains costs it incurred before the interruption.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
