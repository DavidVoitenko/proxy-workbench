# Check your own HTTPS service with Crawlee

These adapters run health checks through an existing **private**
Proxy Workbench gateway. They use Crawlee's basic crawler, one proxy URL,
an in-memory request queue and a single operator-supplied DNS name. Each
check makes one local `GET /status` and, when ready, one HTTPS
`HEAD /health` on port 443. Only the HTTP status is returned.

Use the lowercase DNS name of a test service you own where `HEAD /health`
is permitted. Supply the hostname alone, without a scheme, port, user
information, path or query. Use a host whose name can appear in Crawlee
logs. Leave `PROXY_WORKBENCH_GATEWAY_TOKEN` unset. Keep the listener open
for the entire check.

## Read the approved port from Desktop

In a source checkout, use this mode from a trusted integration that already
owns an authenticated Desktop session. Install the [Python](#python) or
[JavaScript](#javascript) dependency below.

1. Choose one checked access in **My proxies**. Issue a [metered grant for
   this access](listener-usage.md) with a destination policy allowing just
   the exact hostname of your service. Confirm the traffic allowance and
   any provider charges before starting the private gateway for the grant.
2. Keep the selected access ID (`acc_…`) from the owner's selection. Use the
   Desktop server's verified loopback port and current owner token from
   your host application. The token grants broad local control. Keep it in
   memory and out of environment variables, logs, CLI arguments and Crawlee
   settings. Desktop does not display this token. The separate `/v1` key
   and browser tab credentials cannot be used here.
3. Call one of the following functions in your async integration. Pass the
   approved DNS name in `host`. Each call below opens a session for one check.

```python
from integrations.crawlee.monitor import monitor_from_desktop

status = await monitor_from_desktop(
    api_port=desktop_port, api_token=owner_token,
    access_id=selected_access_id, owner_host=host,
)
```

```js
import { monitorFromDesktop } from './integrations/crawlee/monitor.mjs';

const status = await monitorFromDesktop({
    apiPort: desktopPort, apiToken: ownerToken,
    accessId: selectedAccessId, ownerHost: host,
});
```

The adapter sends `X-Workbench-Token` only to the supplied Desktop port on
`127.0.0.1`. It reads `POST /api/developer-export` with
`{"tool":"browser-use","gateway":"personal"}` to check the running listener
and exact approved host. This reuses the [Desktop export](mcp-status.md#connect-a-local-ai-browser-to-one-metered-personal-port)
without launching a browser or executing exported commands. It checks
`POST /api/personal/listener-status` with `{}` for the same loopback URL,
selected access ID and metered state. The adapter repeats both checks
after gateway readiness and before CONNECT. A changed port, access,
host list or lost approval stops the check. A failure never switches
to the manual mode, another access or a public pool.

## Reuse one Desktop session

For several agreed checks, set a maximum of 1–50 calls, within the SDKs'
default session usage limit. Each `await check()` requests one new observation.
Call it only when the next check is due. There is no timer or automatic loop.

```python
from integrations.crawlee.monitor import desktop_session

async with desktop_session(
    api_port=desktop_port, api_token=owner_token,
    access_id=selected_access_id, owner_host=host, max_checks=2,
) as check:
    first = await check()
    if 200 <= first < 300:
        second = await check()
```

```js
import { withDesktopSession } from './integrations/crawlee/monitor.mjs';

const statuses = await withDesktopSession({
    apiPort: desktopPort, apiToken: ownerToken,
    accessId: selectedAccessId, ownerHost: host, maxChecks: 2,
}, async check => {
    const first = await check();
    return first >= 200 && first < 300 ? [first, await check()] : [first];
});
```

The adapter pins one Crawlee session to the selected personal access,
loopback port, exact host and reported byte limits. Each call uses a fresh
CONNECT tunnel. The session carries no cookies between checks. Before every
subsequent call the adapter rechecks Desktop, then checks again after
`/status`. Remaining bytes may decrease. An exhausted or malformed device,
access, account or provider budget, a changed limit or a missing prior
budget stops the session. The gateway enforces the actual byte limits.

Await each call before starting another. Overlapping calls are rejected.
The first non-2xx response returns its original status and closes the
session. A failed check also closes it. After the call limit or the end of
the context or callback, further calls fail locally. Do not retry refusals.

These checks are snapshots. The API does not provide an atomic reservation
through CONNECT. Use a trusted machine and stop the check if the app or
listener restarts, even on the same port. A HEAD response reports only
status and cannot distinguish a challenge page returning 200. No challenge
is solved or retried.

## Choose an approved tier before a session

Use this optional mode when your integration already has **one to three
independently verified Desktop sessions** on the same machine. Each Desktop
instance exports only its current personal listener. Keep using the
[single session](#reuse-one-desktop-session) for one Desktop instance.

List one listener per tier, in preference order. For example, put your own
no-cost test gateway first and another private gateway with an agreed
allowance second. Approve the exact same service and any traffic charges
on **every** tier before running. The adapter cannot determine prices,
buy access, start listeners or select a public pool. A metered route can
consume an existing allowance.

Use the current owner token, selected access ID and expected listener port
from each trusted Desktop session. Keep all API and listener ports distinct.
The adapter validates the whole list locally before contacting Desktop.
It reads the [two Desktop endpoints](#read-the-approved-port-from-desktop)
in order for each candidate and requires the returned port to match.
Never pass tokens through Crawlee settings, the command line or logs.

```python
from integrations.crawlee.monitor import tiered_desktop_session

tiers = [
    dict(api_port=first_api, api_token=first_token, access_id=first_id, port=first_port),
    dict(api_port=second_api, api_token=second_token, access_id=second_id, port=second_port),
]
async with tiered_desktop_session(tiers=tiers, owner_host=host, max_checks=2) as (check, tier):
    status = await check()
```

```js
import { withTieredDesktopSession } from './integrations/crawlee/monitor.mjs';

const tiers = [
    { apiPort: firstApi, apiToken: firstToken, accessId: firstId, port: firstPort },
    { apiPort: secondApi, apiToken: secondToken, accessId: secondId, port: secondPort },
];
const result = await withTieredDesktopSession(
    { tiers, ownerHost: host, maxChecks: 2 },
    async (check, tier) => ({ tier, status: await check() }),
);
```

The selected tier is numbered from 1. Only a **refused TCP connection** to
the approved listener on `127.0.0.1` during selection allows the next tier.
This probe sends no bytes. If Desktop already reports a stopped listener,
cannot confirm permission, reports different settings or fails to respond,
selection stops. A timeout also stops selection. If every port refuses the
connection, the adapter fails without creating a Crawlee session.

The first accepted connection ends selection. The adapter closes that
probe socket and pins one new Crawlee session to that listener. The
[session limits and rechecks](#reuse-one-desktop-session) still apply.
Failures during `/status`, CONNECT or HTTPS never trigger another selection.
Do not start a new session to retry a refusal or challenge.

## Use a port from the interface

Without an embedded Desktop session, start the [private gateway](clients.md)
for your selected access. Export `PRIVATE_PORT` as its temporary port and
`MY_TEST_HOST` as the approved DNS name. This manual mode needs no API token.
It checks that one exit is available. You must verify the access and site
permission yourself because the count cannot authenticate the listener.

## Python

Use Python 3.11 or later. In the virtual environment where you installed
Proxy Workbench, install the tested SDK with
`python -m pip install crawlee==1.11.7`. Run from the checkout root.

```sh
python - <<'PY'
import asyncio
import os
from integrations.crawlee.monitor import monitor

status = asyncio.run(monitor(port=int(os.environ['PRIVATE_PORT']), owner_host=os.environ['MY_TEST_HOST']))
print(status)
raise SystemExit(0 if 200 <= status < 300 else 1)
PY
```

The [BasicCrawler](https://crawlee.dev/python/api/class/BasicCrawler)
handler checks the assigned `context.proxy_info.url` against the chosen port
and uses the Workbench readiness helper. HTTPX sends the HEAD request with
an explicit proxy and environment routing disabled. Each session has a
separate in-memory queue. Distinct request keys allow each agreed check of
the same URL to run once.

## JavaScript

Use Node.js 24.5 or later. Install Crawlee's basic package in the directory
containing `monitor.mjs`. For a disposable checkout, run this once from its
root. The adapter does not need the optional browser or HTTP clients.

```sh
npm install --prefix integrations/crawlee --no-save --no-package-lock --ignore-scripts --omit=optional @crawlee/basic@4.0.1
```

Run the check from the checkout root.

```sh
node --input-type=module <<'JS'
import { monitor } from './integrations/crawlee/monitor.mjs';

const status = await monitor({
    port: Number(process.env.PRIVATE_PORT),
    ownerHost: process.env.MY_TEST_HOST,
});
console.log(status);
process.exitCode = status >= 200 && status < 300 ? 0 : 1;
JS
```

The [BasicCrawler options](https://crawlee.dev/js/api/basic-crawler/interface/BasicCrawlerOptions)
limit each run to one request. The handler checks the assigned
`proxyInfo.url` and uses a dedicated [Node proxy agent](https://nodejs.org/api/http.html#built-in-proxy-support)
with the pinned HTTP gateway. It rejects a direct DNS lookup of the origin.

Both implementations stop on an unavailable gateway or changed route.
Redirects and refusals, including 403 and 429, end the check with the
original status. There is no automatic retry, direct connection fallback,
link discovery or change of gateway. Stop the private listener when finished.

## Offline verification

Run `python -m unittest tests.test_crawlee138` from the checkout root.
The tests substitute Crawlee's documented interfaces. They also exercise
HTTPX and the Node HTTPS agent with connection attempts intercepted
before any network access. The Node test needs Node.js 24.5 or later.

With both SDKs installed as above, run the integration tests separately.

```sh
PROXY_WORKBENCH_TEST_CRAWLEE=1 python -m unittest -v tests.test_crawlee164 tests.test_crawlee182 tests.test_crawlee184 tests.test_crawlee193
```

A single loopback listener serves the gateway status, accepts CONNECT and
terminates HTTPS itself with a temporary test certificate for `site.test`.
It never forwards connections or changes the system trust store. Each SDK
checks the same name four times in one process. The tests verify 204, 302,
403 and 429, then confirm that two available exits stop the next call
before CONNECT. No private gateway or environment values from the examples
are needed for these tests.

The Desktop tests add a second loopback port with the real HTTP handler
and synthetic account and gateway selection. Both SDKs run the four status
checks. A wrong owner token, changed port or account, revocation, stopped
listener or extra approved host prevents CONNECT. The tests inspect the
gateway and HTTPS headers for leaked owner credentials.
The session tests also verify that two calls use the same SDK session,
then exercise call limits, closure, changed approval and depleted budgets.
The tier tests use a closed loopback port and two live listeners to verify
ordered selection, session identity and isolation, and a silent standby
after API errors, revocation, gateway authentication failure or HTTP refusal.
