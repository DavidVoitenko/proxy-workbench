# Check your own HTTPS service with Crawlee

These adapters provide a [native SDK proxy configuration](#use-a-native-crawlee-configuration)
or run health checks through an existing **private** Proxy Workbench gateway. They use Crawlee's basic crawler, one proxy URL,
an in-memory request queue and a single operator-supplied DNS name. Each
check makes one local `GET /status` and, when ready, one HTTPS
`HEAD /health` on port 443. Only the HTTP status is returned.
For a response you already received through signed owner fetch, use the
separate [refusal callback](#report-a-refusal-for-one-signed-delivery).

Use the lowercase DNS name of a test service you own where `HEAD /health`
is permitted. Supply the hostname alone, without a scheme, port, user
information, path or query. Use a host whose name can appear in Crawlee
logs. Leave `PROXY_WORKBENCH_GATEWAY_TOKEN` unset. Keep the listener open
for the entire check.

## Install the local packages

Both adapters ship in `integrations/crawlee` in the source checkout. Their
monitor entry points require an authenticated Desktop session, an explicitly
selected personal listener port and the exact approved host. Installation
does not start a listener or contact Desktop. Neither package needs to be
published. Use the absolute path to your checkout in place of
`/path/to/proxy-workbench`.

### Python package

Use a Python 3.11+ virtual environment with Proxy Workbench from this
checkout, Crawlee 1.11.7, pip, setuptools 69+ and wheel already installed.
Install the local package without consulting an index.

```sh
python -m pip install --no-index --no-build-isolation /path/to/proxy-workbench/integrations/crawlee
python -c 'from proxy_workbench_crawlee import desktop_session, monitor_from_desktop, tiered_desktop_session'
```

### JavaScript package

Use Node.js 24.5+ and an application with `@crawlee/basic@4.0.1` installed
as a dependency. Run these commands in the application directory. The
adapter uses that existing peer. Check its version before installing.
The `--install-links` option installs the local package as a copy so the
application can run without the checkout.

```sh
npm ls @crawlee/basic@4.0.1
npm install --offline --ignore-scripts --no-audit --install-links /path/to/proxy-workbench/integrations/crawlee
node --input-type=module -e "import { withDesktopSession, monitorFromDesktop, withTieredDesktopSession } from 'proxy-workbench-crawlee'"
```

## Report a refusal for one signed delivery

Use this callback inside your own Crawlee request handler when your approved
service has returned a known denial in a successful signed response. Keep
the signed response and the scoped fetch token in private application memory.
Avoid request queues, dataset storage, logs and command-line arguments.
The personal listener HEAD monitor has no signed delivery to report.

1. [Configure signed owner fetch](../proxies/owner-fetch.md#configure-the-desktop)
   for the exact service and group. Before launching Desktop enable
   `PROXY_WORKBENCH_FETCH_FEEDBACK=1`, `PROXY_WORKBENCH_FETCH_UPSTREAM=1`
   and `PROXY_WORKBENCH_FETCH_ROUTE_FEEDBACK=1`. Limit this access to
   callers trusted with upstream addresses.
2. Use the [saved session](../proxies/owner-fetch.md#session-requests-from-local-scripts)
   pair from that response or a fresh receipt from a signed request made
   with both `request_receipt: true` and `route_headers: true`. Keep the
   receipt with the original response. Both forms expire within 120 seconds.
3. Disable retries and stop processing the service on refusal, including
   when reporting fails. Call the helper once with the verified Desktop
   port and the scoped `pwb_fetch_…` capability. Never pass the general
   Desktop token. The helper sends only the delivery identifiers and
   refusal flags to `POST /api/fetch` on `127.0.0.1`, authenticated with
   `X-Workbench-Fetch-Token`. It follows no redirects and opens no tunnel.

For a saved delivery, supply the boolean result of your own refusal check.
Here `saved` is the original session response. A private session file
already contains the two fields used for `delivery`.

```python
from proxy_workbench_crawlee import report_refusal

pause = await report_refusal(
    api_port=desktop_port, fetch_token=fetch_token,
    delivery={"client_session": saved["client_session"],
              "delivery_id": saved["delivery"]["delivery_id"]},
    refused=owner_refused,
)
```

For a receipt, the helper can match the original response bytes to a
known SHA-256 digest of your service's denial message. Configure the
64 lowercase hex digits independently of the response under test.

```js
import { reportRefusal } from 'proxy-workbench-crawlee';

const pause = await reportRefusal({
    apiPort: desktopPort, fetchToken,
    delivery: { receipt: response.receipt },
    body: Buffer.from(response.body_base64, 'base64'),
    denialSha256: knownDenialDigest,
});
```

Either language accepts either identifier form and either check. Use
`refused` alone or provide nonempty `body` bytes and `denial_sha256`
(JavaScript `denialSha256`). A false decision or digest mismatch returns
`None` or `null` without contacting Desktop. Body bytes stay local.
Only a confirmed [service pause](../proxies/owner-fetch.md#pause-a-reported-proxy-for-your-own-service)
returns `{"paused":true,"scope":"endpoint_service","retry_after":900}`.
Honor the actual returned delay in seconds, which can be longer.
Invalid inputs, stale deliveries, rejected reports and unconfirmed pauses
raise an error. Do not resubmit a report or switch routes.

## Read the approved port from Desktop

Use the [local packages](#install-the-local-packages) from a trusted
integration with an authenticated Desktop session.

1. Choose one checked access in **My proxies**. Issue a [metered grant for this access](../gateway/listener-usage.md) with a destination policy allowing just
   the exact hostname of your service. Confirm the traffic allowance and
   any provider charges before starting the private gateway for the grant.
2. Keep the access ID (`acc_…`) and personal listener port selected by
   the owner. Pass that listener port as `port`. The Desktop API runs on
   a separate verified loopback port (`api_port` or `apiPort`). Get that
   port and the current owner token from your host application. The token
   grants broad local control. Keep it in memory and out of environment
   variables, logs, CLI arguments and Crawlee settings.
   Desktop does not display this token. The separate `/v1` key
   and browser tab credentials cannot be used here.
3. Call one of the following functions in your async integration. Pass the
   approved DNS name in `host`. Each call below opens a session for one check.

```python
from proxy_workbench_crawlee import monitor_from_desktop

status = await monitor_from_desktop(
    api_port=desktop_port, api_token=owner_token,
    access_id=selected_access_id, port=selected_port, owner_host=host,
)
```

```js
import { monitorFromDesktop } from 'proxy-workbench-crawlee';

const status = await monitorFromDesktop({
    apiPort: desktopPort, apiToken: ownerToken,
    accessId: selectedAccessId, port: selectedPort, ownerHost: host,
});
```

The adapter sends `X-Workbench-Token` only to the supplied Desktop port on
`127.0.0.1`. It reads `POST /api/developer-export` with
`{"tool":"browser-use","gateway":"personal"}` to check the running listener
and exact approved host. This reuses the [Desktop export](mcp-status.md#connect-a-local-ai-browser-to-one-metered-personal-port)
without launching a browser or executing exported commands. It checks
`POST /api/personal/listener-status` with `{}` for the same loopback URL,
selected access ID and metered state. A port mismatch stops the call
before the adapter probes the listener. Once Desktop confirms the route,
the adapter opens and closes one TCP connection to the selected port
without sending data, as in [tier selection](#choose-an-approved-tier-before-a-session).
The adapter repeats both API checks after gateway readiness and before
CONNECT. A changed port, access, host list or lost approval stops the
check. A failure never switches
to the manual mode, another access or a public pool.

## Reuse one Desktop session

For several agreed checks, set a maximum of 1–50 calls, within the SDKs'
default session usage limit. Each `await check()` requests one new observation.
Call it only when the next check is due. There is no timer or automatic loop.

```python
from proxy_workbench_crawlee import desktop_session

async with desktop_session(
    api_port=desktop_port, api_token=owner_token,
    access_id=selected_access_id, port=selected_port, owner_host=host, max_checks=2,
) as check:
    first = await check()
    if 200 <= first < 300:
        second = await check()
```

```js
import { withDesktopSession } from 'proxy-workbench-crawlee';

const statuses = await withDesktopSession({
    apiPort: desktopPort, apiToken: ownerToken,
    accessId: selectedAccessId, port: selectedPort, ownerHost: host, maxChecks: 2,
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

## Use a native Crawlee configuration

The installed packages expose an SDK `ProxyConfiguration` for one authorized
Desktop session. Use one instance per session. The named tiers are optional.
Provide at least one of `free`, `owned` and `paid`. Each is the same
four-field Desktop connection defined [below](#choose-an-approved-tier-before-a-session).
The selection order is always free, owned, paid, regardless of key order.
The operator assigns the categories. For example, `free` can be your own
free-tier account. Workbench does not discover prices or admit public
lists. All tiers must already be approved for the exact same host.

A named paid tier requires a positive integer byte ceiling. The Desktop
device budget must exist and its **total limit** must fit this ceiling
before the first connection. The adapter does not buy access or change
the gateway's budget. Do not enable a paid tier without agreeing to the
provider's terms. The gateway counts bytes, not currency. Omit both the
paid tier and its ceiling if paid access is not intended.

```python
from proxy_workbench_crawlee import desktop_proxy_configuration

async with desktop_proxy_configuration(
    tiers={"free": free_route, "owned": office_route, "paid": approved_route},
    paid_limit_bytes=1_000_000, owner_host=host, max_routes=3,
) as (configuration, selected):
    url = await configuration.new_url(session_id="my-check")
```

```js
import { withDesktopProxyConfiguration } from 'proxy-workbench-crawlee';

await withDesktopProxyConfiguration({
    tiers: { free: freeRoute, owned: officeRoute, paid: approvedRoute },
    paidLimitBytes: 1_000_000, ownerHost: host, maxRoutes: 3,
}, async (configuration, selected) => {
    const info = await configuration.newProxyInfo();
});
```

Pass the configuration to your own Crawlee client inside the scope. Python
pins the first session ID. JavaScript revalidates even a previously supplied
proxy info object. The SDK may cache a URL, so keep the gateway grant limited
to the one approved host, stop the client before leaving the scope and never
reuse the URL elsewhere. Each route lookup rechecks Desktop and the listener.
Use 1–50 sequential lookups. A lookup cap is not a request cap. Configure
your client to stop on refusals and disable retries and direct fallback.
For an enforced limit on individual checks use the built-in monitor.

The same named inputs work with `tiered_desktop_session` and
`withTieredDesktopSession`, using `max_checks` or `maxChecks`. The chosen
tier is returned as a name. The original positional list still returns
a one-based number. Only a refused local TCP connection during selection
can advance to another approved tier. A refusal from the service never does.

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
from proxy_workbench_crawlee import tiered_desktop_session

tiers = [
    dict(api_port=first_api, api_token=first_token, access_id=first_id, port=first_port),
    dict(api_port=second_api, api_token=second_token, access_id=second_id, port=second_port),
]
async with tiered_desktop_session(tiers=tiers, owner_host=host, max_checks=2) as (check, tier):
    status = await check()
```

```js
import { withTieredDesktopSession } from 'proxy-workbench-crawlee';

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

The two original source files still support a manual check from the
checkout root. This mode is separate from the installed package API.
Without an embedded Desktop session, start the [private gateway](clients.md)
for your selected access. Export `PRIVATE_PORT` as its temporary port and
`MY_TEST_HOST` as the approved DNS name. This manual mode needs no API token.
It checks that one exit is available. You must verify the access and site
permission yourself because the count cannot authenticate the listener.

## Python

Use the environment from [Python package](#python-package).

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

Use Node.js 24.5+ with `@crawlee/basic@4.0.1` available in
`integrations/crawlee/node_modules`. Run from the checkout root.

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

Run `python -m unittest tests.integrations.test_crawl227` on POSIX with Node.js 24.5+
for both refusal callbacks. The test supplies stand-ins for the SDK imports
and uses a real local Desktop, group and TLS service. It checks one report
per signed delivery and verifies that the service receives no second GET.

Run `python -m unittest tests.gateway.test_crawlee138 tests.project.test_crawlee197.LocalPackages`
from the checkout root. The packaging tests use local build tools to
install both packages in temporary directories without a registry.
The tests substitute Crawlee's documented interfaces. They also exercise
HTTPX and the Node HTTPS agent with connection attempts intercepted
before any network access. The Node test needs Node.js 24.5 or later.

For the integration tests, use the [Python environment](#python-package)
and make the JavaScript SDK available under
`integrations/crawlee/node_modules` as for the manual check.

```sh
PROXY_WORKBENCH_TEST_CRAWLEE=1 python -m unittest -v tests.integrations.test_crawlee164 tests.gateway.test_crawlee182 tests.integrations.test_crawlee184 tests.integrations.test_crawlee193 tests.project.test_crawlee197 tests.integrations.test_crawlee_cost197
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
The installed-package tests import both adapters by package name. They
verify the supplied hostname and port, the exact number of CONNECT and
HEAD requests, closure after 429 and rejection of a changed access ID.

### Verify live Desktop accounting on loopback

With the same SDKs and local build tools, run the installed packages against
three temporary Desktop instances. On Windows this check requires Python
3.13 or later for private grant storage.

```sh
PROXY_WORKBENCH_TEST_CRAWLEE=1 python -m unittest -v tests.vpn.sharing.test_crawlee_accept198
```

Each instance checks a synthetic account, issues a grant for `site.test`
and opens its own metered personal port with a 65,536-byte allowance.
The upstream names resolve only to the loopback test server. It terminates
the HTTPS connections locally. No provider account or payment is needed.

Both adapters select `free` first and report the same URL on two native
configuration lookups. Two health checks use the same Crawlee session and
proxy credentials. The test reads the remaining allowance after each check,
revokes the grant through Desktop and verifies that the next lookup and
check fail even while the other two ports are available. New sessions
explicitly select `owned` and then `paid`. A 65,535-byte ceiling rejects
the paid route before use. After disconnect, the test compares each port's
byte count with its settled device session and the access traffic total.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
