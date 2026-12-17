# When a private check pauses during setup

In **My proxies**, start a check of your own accounts against your service.
If the service asks Workbench to pause while another account is waiting for
DNS or a TCP connection, Workbench stops waiting for that setup. It also
does this when the device reports a network failure or the check detects
[a repeated outage](personal.md#continue-an-interrupted-manual-check).

For example, one connection may receive HTTP 503 while another is still
connecting. Both entries stay unfinished and keep their previous results.
A third connection that was already open can still return a valid result.
It then leaves the unfinished list. A cancelled wait adds no timeout,
failure streak or traffic estimate to the account history.

After any requested delay, use **Continue unfinished checks** with the
original settings. Names are resolved afresh. Only overlapping lookups for
the same proxy endpoint may share work. Each access still has its own
address checks, credentials, time limit and result. Request pacing and
provider limits stay in force.

A pause cannot interrupt a system resolver call already running in an OS
thread. Worker shutdown may still wait for that call or for an established
connection. An isolated slow lookup or TCP timeout keeps the normal deadline
and [history rules](personal-history.md#when-a-manual-check-stops-on-this-device).
