# When a private check pauses during setup

In **My proxies**, start a check of your own accounts against your service.
If the service asks Workbench to pause while another account is waiting for
DNS or a TCP connection, Workbench stops waiting for that setup. It also
does this when the device reports a network failure or the check detects
[a repeated outage](../proxies/personal.md#continue-an-interrupted-manual-check).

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

## Continue while an earlier DNS lookup is still running

A manual stop or pause now releases the unfinished list even if the operating
system is still resolving a proxy name. You can continue as soon as the check
ends and any service delay expires. Workbench discards late answers. A late
answer cannot start a connection or change history. A service or network
pause can still wait for an established connection to finish. An isolated
slow lookup or TCP timeout keeps the normal deadline and
[history rules](../proxies/personal-history.md#when-a-manual-check-stops-on-this-device).

The operating system may continue a lookup until it returns. For manual
checks, up to 16 such calls can be active across the app, including calls
from stopped checks. They receive only the host and port. If no slot is
available for a new lookup, the check shows **Unavailable** and keeps
the unfinished entries. Wait for a slot to clear and choose **Continue
unfinished checks** again. There is no background retry.

In a local test with two synthetic entries, one resolver reported a network
failure while the other was held for another 1.5 seconds. The check used to
finish 1.502 seconds after the failure. With the change it finished in under
5 milliseconds, with both entries still pending. This example measures the
check worker, excluding screen refresh time. The offline regression test
holds the resolver through continuation to verify that the check can finish
before the old answer arrives.

```sh
python -m unittest -v tests.proxies.own.test_dnsreturn187
```
