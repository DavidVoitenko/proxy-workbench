# Connect Python applications to the local gateway

With this checkout installed in your application environment, open **How it works → Python and the local gateway** for five copyable examples. Use Python 3.11 or later. To install from the repository root, run `python -m pip install .`. Keep the GUI running while your application uses its gateway.

The helpers use HTTP proxying through **127.0.0.1**. Each factory asks the listener for `GET /status` once before returning a client. This checks availability without visiting a website. A positive count is a snapshot. Later connections can still fail. The helpers do not retry failed requests, switch gateways or select a new address after a refusal. The gateway retains its existing connection policy.

## 1. Check the pool before starting a job

1. Start the local gateway and check its port. The default is 8899. Set `PROXY_WORKBENCH_GATEWAY_PORT` in the client environment if your listener uses another port.
2. For a password-protected gateway, provide its password in `PROXY_WORKBENCH_GATEWAY_TOKEN`. If starting the GUI yourself, you can supply the same variable to the GUI and the client before starting either. The GUI otherwise creates a password at its first start and keeps it. **Copy address** on the gateway screen can include it. Treat the full address as a secret. Do not paste it into code or logs. The client variable takes only the password. A control key in `PROXY_WORKBENCH_KEY` is separate and stays out of these requests.
3. Run this snippet in the client environment.

```python
from proxy_workbench.clients import check_gateway
print(check_gateway())
```

Expect a positive integer. On failure, catch `proxy_workbench.gateway.client_adapters.GatewayError` and inspect its `code`.

| Code | What to check |
| --- | --- |
| `offline` | Start Proxy Workbench and the local gateway. Verify the port. |
| `invalid_port` | Use a decimal port from 1 to 65535. |
| `invalid_status` | Verify that this port serves the Workbench gateway and its status response. |
| `authentication` | Check the current gateway password on the gateway page. It is another one while LAN access is on. |
| `empty` | Run a scan. Check the active export, pool filters and available slots. |
| `missing_requests` | Install Requests in the Python environment running your script. |
| `missing_playwright` | Install the Playwright Python package for the signed request API. |
| `missing_scrapy` | Install Scrapy 2.15 or later in the spider environment. |

For a [private gateway](../proxies/personal.md), use its temporary port and unset `PROXY_WORKBENCH_GATEWAY_TOKEN` in the client environment. This listener holds the upstream credentials and permits local applications to connect without a password. Stop the private listener when finished.

## 2. Create a Requests session

1. Install the optional client with `python -m pip install requests`.
2. Run the pool check above in the same environment.
3. Run the snippet. Put your authorized requests inside the `with` block and set a timeout on each request.

```python
from proxy_workbench.clients import requests_session
with requests_session() as session:
    print(session.proxies["https"])
```

Expect a local URL without credentials. Both HTTP and HTTPS use the listener. If the import fails, check that the application runs in the environment where you installed Requests.

## 3. Create an HTTPX client

1. Activate the environment containing this checkout and its HTTPX dependency.
2. Run the pool check.
3. Use the synchronous client in a `with` block.

```python
from proxy_workbench.clients import httpx_client
with httpx_client() as client:
    print("HTTPX ready")
```

Expect `HTTPX ready`. This example creates and closes the client. If the client fails to authenticate, compare your gateway password and port with the current listener. Requests and HTTPX ignore environment proxy settings for these sessions.

### Optional signing for a service you control

Follow the [key setup and local verification guide](web-bot-auth.md). For a service that verifies your agent, create
`proxy_workbench.sites.web_bot_auth.Signer(private, agent=agent, origin=origin)`
with the agreed HTTPS origin. Pass the object as `requests_session(signer=signer)`
or `httpx_client(signer=signer)`. Keep the private key in your application.
The default `signer=None` leaves requests unsigned. The signed Requests adapter
always uses the selected local gateway, even with a per-request proxy setting.

Use a dedicated client for bodyless GET and HEAD requests. The signer checks
the prepared URL, including encoded query parameters. The client adds
`Signature-Agent`, `Signature-Input` and `Signature` inside the verified TLS
connection. The gateway password stays on the local status and CONNECT
requests. Neither carries an agent signature.

Signed requests reject a conflicting Host, caller-supplied signature headers,
cookies, authorization headers and disabled TLS verification. This includes
cookies saved automatically from an earlier response. The client returns
the original redirect response even if you enable automatic redirects.
Review the destination and make a separate signed request only if it belongs
to the agreed origin.

## 4. Launch Chromium with Playwright

1. Install the optional package with `python -m pip install playwright`.
2. Install its browser with `python -m playwright install chromium`.
3. Check the local pool and run the code as a synchronous script.

```python
from playwright.sync_api import sync_playwright
from proxy_workbench.clients import launch_chromium
with sync_playwright() as pw:
    browser = launch_chromium(pw)
    try:
        print(browser.version)
    finally:
        browser.close()
```

Expect a browser version followed by a clean exit. If the executable is missing, repeat step 2 in the environment running the script. The helper supplies [Playwright proxy settings](https://playwright.dev/python/docs/network) at browser launch. It does not navigate to a test site.

For an existing Chrome installation, use `browser = launch_chromium(pw, channel="chrome")` on the launch line. This variant needs the Playwright package and Chrome. The example copied from the interface uses Playwright’s own Chromium by default.

## 5. Connect an existing Scrapy project

1. Install this checkout in your Scrapy environment and check the local pool.
2. Append the following to your project's `settings.py`. It preserves existing middleware entries.
3. Run your own spider against a permitted target. Inspect the local gateway counters to confirm activity.

```python
DOWNLOADER_MIDDLEWARES = {
    **globals().get("DOWNLOADER_MIDDLEWARES", {}),
    "proxy_workbench.gateway.client_adapters.ScrapyGatewayMiddleware": 760,
}
```

Expect one local route. This middleware sets `request.meta["proxy"]` and `dont_retry=True`. If a request uses a different proxy, review other [downloader middleware](https://docs.scrapy.org/en/latest/topics/downloader-middleware.html) and the [configured order](https://docs.scrapy.org/en/latest/topics/settings.html). Priority 760 puts this adapter after the standard HTTP proxy middleware. The request can carry a gateway authentication header until it reaches the listener. Keep request headers and serialized requests out of logs and shared files.

## Signed calls for a service you control

Import `proxy_workbench.gateway.client_adapters` with just the project dependencies. Install
the optional package for the client you choose. Read the
[key setup and runnable examples](web-bot-auth.md#use-the-python-clients)
and the [owner fetch guide](../proxies/owner-fetch.md) before contacting your service.
Confirm the origin, exact URL, agent directory, route and request budget
with the service operator. Passing a `Signer` opts in for that call only.

| Explicit call | Result and scope |
| --- | --- |
| `clients.signed_playwright_request(pw, url, signer=signer, method="HEAD")` | HTTP status from a fresh synchronous Playwright API request context. No browser installation or navigation is required. |
| `await clients.signed_scrapy_fetch(self.crawler, url, signer=signer)` | Scrapy response without an attached request. Each call first sends an unsigned robots check through the gateway. |

Both helpers accept `port=` and a bodyless `GET` (default) or `HEAD`.
They verify TLS, use the local gateway and stop on redirects and refusals.
Neither changes the behavior of `launch_chromium`, ordinary spider requests
or `ScrapyGatewayMiddleware`. Do not retry a failure by scheduling the URL
through an unsigned client.

## Report a signed service refusal

An operator may want a client to stop a particular route if their own
health endpoint returns a known refusal page with status 200. Enable
[route headers and feedback](../proxies/owner-fetch.md#request-route-headers-on-the-local-http-response)
and issue the normal authenticated local POST with
`request_receipt:true` and `route_headers:true`. Save a trusted SHA-256
digest of the exact refusal body separately. Use nonempty fixture bytes
from your own service. Do not derive the expected digest from the reply
under test.

Choose `clients.report_playwright_refusal` for a Playwright API response
or `await clients.report_scrapy_refusal` in a Scrapy callback. The
[client callback examples](../proxies/owner-fetch.md#report-from-playwright-or-scrapy)
use the same trusted digest and private header file.

Both helpers require an exact `http://127.0.0.1:PORT/api/fetch` response,
successful delivery and valid receipt. The comparison uses the decoded
response body. A mismatch returns `{"reported": false}` without loading
the capability file. A match sends exactly one local report and returns
`reported: true` and `retry_after` in seconds. Stop requests for at least
this period. On `GatewayError`, stop and check the service and receipt.
The helper cannot resolve a lost reply by sending the report again.
There is no request to the remote page, metadata inspection of another
session or automatic change of proxy.

## Verification scope

A Playwright request context and a running Scrapy spider submitted
the refusal report to a loopback Desktop instance using disposable
credentials. The service received one signed GET in each case. A digest
mismatch sent no report. The same hold was exercised from the installed
Python and JavaScript Crawlee adapters.

The local integration check used HTTPX 0.29.0, Requests 2.34.2, Scrapy 2.20.0 and Playwright 1.66.0 with installed Chrome. Each client made one request through a password-protected loopback gateway. The test server received all four requests without the gateway password. Additional checks verified that HTTPX and Requests returned HTTP 429 without retrying.

To repeat this test, install the four clients and the project dependencies in a dedicated environment. Run `python -m tests.support.local_clients` with Chrome installed. The fixture accepts requests on loopback and never forwards them to an origin. To use Playwright's own Chromium in your client code, leave out the optional `channel="chrome"` argument.

## Verify an installed wheel offline

Use a dedicated Python environment with the wheel’s dependencies, Requests,
Scrapy, Playwright and both browsers already installed. Run the following
from the matching trusted checkout on macOS. Substitute your wheel path as
needed. The empty target directory keeps the application installation apart
from the checkout. The verifier checks the package location and wheel metadata
before loading the test fixtures.

```sh
site_dir="$(mktemp -d)"
python -I -m pip install --no-index --no-deps --target "$site_dir" dist/proxy_workbench-3.1.0-py3-none-any.whl
python -I -B packaging/verify_recipes.py --installed "$site_dir" \
  --chrome "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
```

The check opens the installed **How it works** page in an isolated Chrome
profile. It compares all five displayed snippets and their copy buttons with
the Python examples on this page. It runs those examples with a temporary
gateway, checks their outputs and runs a Scrapy spider using the resulting
middleware settings. The spider must deliver one request, increment the
gateway counter once and leave the gateway password out of the request
received by the fixture. The test captures clipboard writes inside the page.

In **Sources → Add my proxies** the check imports a synthetic SOCKS5h entry
with a random password into session storage. It checks the entry, selects
**Start private gateway** and confirms that the listener binds only to
`127.0.0.1`. The **Chrome** button supplies a command-line argument for a
separate headless Chrome process. The **Playwright** button supplies the
launch option for a second browser. Each must load the test page once.
The test then stops the listener from the interface. Only the fixture
hostname is mapped to loopback in the test. The fixture checks the SOCKS5
username and password and serves the page itself, without forwarding.

On macOS with the 3.1.0 wheel, Python 3.14.10, Requests 2.34.2, HTTPX
0.29.0, Scrapy 2.20.0, Playwright 1.66.0 and Chrome 159.0.8154.59, both
private gateway buttons passed. All five examples ran as copied from the interface.
Example 4 used Chromium 160.0.8195.19 (Playwright build 1259). A separate
run used the optional Chrome variant. The tests used local non-forwarding
fixtures. They did not exercise public websites or paid accounts.

## Other languages

See [Connect other languages to the local gateway](clients-other-languages.md) for aiohttp and Node.js examples.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
