# Check your own HTTPS service with Crawlee

These adapters run one health check through an existing **private**
Proxy Workbench gateway. They use Crawlee's basic crawler, one proxy URL,
an in-memory request queue and a single operator-supplied DNS name. Each
invocation makes one local `GET /status` and, when ready, one HTTPS
`HEAD /health` on port 443. Only the HTTP status is returned.

Start the [private gateway](clients.md) for your selected access. Keep it
open for the entire check. Read the temporary port from the app and leave
`PROXY_WORKBENCH_GATEWAY_TOKEN` unset. Export `PRIVATE_PORT` as that number
and `MY_TEST_HOST` as the lowercase DNS name of a test service you own
where `HEAD /health` is permitted. Supply the hostname alone, without a
scheme, port, user information, path or query. Use a host whose name can
appear in Crawlee logs.

The readiness check requires exactly one available exit. This count cannot
authenticate the program listening on the port. Confirm the port in the
app and start a new session if the listener changes. No credentials or
control API key are needed.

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
an explicit proxy and environment routing disabled. Each call creates and
drops its own in-memory queue so a second call for the same host still runs.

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
limit the session to one request. The handler checks the assigned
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
PROXY_WORKBENCH_TEST_CRAWLEE=1 python -m unittest -v tests.test_crawlee164
```

A single loopback listener serves the gateway status, accepts CONNECT and
terminates HTTPS itself with a temporary test certificate for `site.test`.
It never forwards connections or changes the system trust store. Each SDK
checks the same name four times in one process. The tests verify 204, 302,
403 and 429, then confirm that two available exits stop the next call
before CONNECT. No private gateway or environment values from the examples
are needed for these tests.
