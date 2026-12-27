# Sign requests to your own HTTPS service

Use this opt-in feature when your service accepts a named automated
client. The site operator must establish which agent and public keys to
trust. A valid signature identifies a key. The server still decides
whether a particular request is allowed.

Workbench implements a restricted profile of
[Web Bot Auth draft 01](https://datatracker.ietf.org/doc/html/draft-ietf-webbotauth-httpsig-protocol-01#section-5.2)
and [HTTP Message Signatures](https://www.rfc-editor.org/rfc/rfc9421.html).
It uses Ed25519, a per-request nonce, a 60-second lifetime, and the
`web-bot-auth` tag. The signature covers the method, exact target URI and
the `pwb` member of the Signature-Agent dictionary. The key identifier
is the [public JWK thumbprint](https://www.rfc-editor.org/rfc/rfc8037.html#appendix-A.3).
Older implementations using a bare Signature-Agent string may be incompatible.

## Try it without network or files

~~~sh
python -m proxy_workbench web-bot-auth self-test
~~~

This generates an ephemeral key and verifies one message. The same signature
must then fail for a modified request and for a replay of the original request.

## Create and rotate a key

On a POSIX filesystem, use a private directory you own, separate from the
site root, project, data directory and backups you plan to share. The file
is unencrypted PKCS8 PEM with mode 0600. The containing folder must not be
writable by other users. Avoid symlinks. The filesystem must support hard
links. Windows file-key storage is unavailable.

~~~sh
mkdir -m 700 wba-private
python -m proxy_workbench web-bot-auth init --key wba-private/agent.pem
python -m proxy_workbench web-bot-auth public --key wba-private/agent.pem
~~~

Both commands print **only the public directory**. The first refuses to
overwrite an existing key. Save the public JSON as a separate file such
as `agent-public.json`. To rotate keys, generate a different file and
pass multiple `--key` flags to `public` to prepare a directory with both
public keys. After the verifier receives the new directory, start signing
with the new key. Retire the old public entry after outstanding signatures
expire. Keep private keys out of logs, URLs and command arguments.

The directory URL must be the exact HTTPS origin of the agent followed by
`/.well-known/http-message-signatures-directory`. If you operate a public
directory, serve only its JWKS at that path with HTTP 200 and media type
`application/http-message-signatures-directory+json`, as described in
[the directory format](https://datatracker.ietf.org/doc/html/draft-ietf-webbotauth-httpsig-protocol-01#section-5.5.1).
Workbench does not publish keys or download a directory. The supplied
verifier requires an independent local copy tied to that exact URL.
It does not check a remote directory response or prove domain ownership.

## Sign and verify one message offline

Substitute the approved origin, the agent directory URL and the request
URL. Use lowercase ASCII hostnames and the full, already encoded path,
including the root slash when appropriate. Keep the query order and
percent escapes intact. No fragment, user information or request body
is accepted. Avoid secrets in the URL or in shell history.

~~~sh
agent=https://agent.example.test/.well-known/http-message-signatures-directory
origin=https://service.example.test
url="$origin/health?version=1"
python -m proxy_workbench web-bot-auth sign --key wba-private/agent.pem \
  --agent "$agent" --origin "$origin" --url "$url" |
python -m proxy_workbench web-bot-auth verify --directory agent-public.json \
  --agent "$agent" --origin "$origin" --url "$url"
~~~

The example uses placeholder domains and opens no connection. It pipes the
short-lived headers directly into a single verification. A fresh CLI process
has no record of earlier messages. Do not rely on separate CLI invocations
for replay protection.

## Check a configured service

Among `web-bot-auth` subcommands, only `check` sends a request. First review the destination
and the [local gateway](clients.md) settings. Use it only with your own
service and an approved local route. The gateway must already be running.
The destination can see the agent directory URL and key identifier.
The provider may charge for traffic.

~~~sh
python -m proxy_workbench web-bot-auth check --port 8899 \
  --key wba-private/agent.pem --agent "$agent" --origin "$origin" \
  --url "$url" --confirm-owner service.example.test
~~~

The command checks the local listener, then sends one signed GET or HEAD
with TLS verification. It follows no redirects and does not retry a refusal.
It prints the HTTP status, omitting the response body and the signature.
Exit code 0 indicates a 2xx reply, 1 indicates another HTTP status and
2 indicates a local error. HTTP success alone does not confirm that the
server enforced a signature policy.

## Use the Python clients

Review the [local gateway configuration](clients.md) and
[owner fetch guide](../proxies/owner-fetch.md). Replace the example hosts with your
approved service and agent directory. Keep the key path outside the project.
Use the following setup together with **one** client example below. Run
from the directory containing `wba-private`, or pass an absolute key path.

~~~python
from proxy_workbench import clients, web_bot_auth, web_bot_keys

agent = "https://agent.example.test" + web_bot_auth.DIRECTORY_PATH
origin = "https://service.example.test"
url = origin + "/health"
signer = web_bot_auth.Signer(web_bot_keys.load("wba-private/agent.pem"),
                             agent=agent, origin=origin)
~~~

Signing covers one exact HTTPS origin. Use only a bodyless `GET` or `HEAD`
and an already encoded URL. Keep verification enabled. Do not combine the
signature with cookies, credentials, or other authentication. Review any
redirect separately and respect refusals and rate limits. Do not log request
headers, traces, or exception objects containing wire data.

### HTTPX or Requests

~~~python
with clients.httpx_client(port=8899, signer=signer) as client:
    response = client.get(url, timeout=5)
    print(response.status_code)
~~~

`clients.requests_session` also accepts `signer=signer`. These clients sign
each eligible prepared request for the lifetime of the client. A cookie
saved from an earlier response can prevent the next call from being signed.

### Playwright request API

Install the optional Python Playwright package. This standalone synchronous
call needs its driver only. Choose a small approved endpoint. Playwright
buffers the response, even though the helper returns only its integer status.

~~~python
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    status = clients.signed_playwright_request(
        pw, url, signer=signer, method="HEAD", port=8899)
    print(status)
~~~

Each call creates and disposes a separate API request context with an
eight-second request timeout, no redirects and no retries. It does not open a
browser, sign page resources or share a cookie jar. Avoid explicit `:443`,
dot path segments (including encoded dots) and apostrophes in the query.
The helper rejects these forms because the driver can rewrite them. Keep
Node TLS verification enabled. On driver failure the helper raises
`web_bot_auth.AuthError` with code `request_failed`.

### Scrapy spider

Install Scrapy 2.15 or later. Put the setup and this spider together in a
file such as `health.py`. Update `allowed_domains` to match the service.
Run `scrapy runspider health.py` in your approved environment. The helper
can also be awaited inside an async spider callback.

~~~python
import scrapy

class HealthSpider(scrapy.Spider):
    name = "signed_health"
    allowed_domains = ["service.example.test"]
    custom_settings = {"ROBOTSTXT_OBEY": True, "DOWNLOAD_TIMEOUT": 8,
                       "TELNETCONSOLE_ENABLED": False}

    async def start(self):
        response = await clients.signed_scrapy_fetch(
            self.crawler, url, signer=signer, method="GET", port=8899)
        yield {"status": response.status}
~~~

Do not yield a separate `scrapy.Request`. Each call checks `allowed_domains`
and uses an HTTPX worker thread to fetch `/robots.txt` **unsigned** through
the gateway. A separate client sends the signed request only if the
configured robots parser permits both the outgoing user agent and any
`ROBOTSTXT_USER_AGENT`. This applies even with `ROBOTSTXT_OBEY` disabled.
Each client makes its own local `/status` check. The robots check accepts
200 with UTF-8 plain text (a missing content type is allowed), 404 or 410.
Other statuses, including redirects, stop the call. The robots path itself
cannot be a signed target.

The helper honors download timeout, delay and supported crawl-delay rules,
and accepts uncompressed responses up to 1 MiB for robots and 16 MiB for the
target, subject to a smaller positive `DOWNLOAD_MAXSIZE`. It bypasses the
scheduler and downloader middleware. Set your own concurrency and quota
limits across calls. Only the chosen user agent is carried over. Spider
request headers, cookies and credentials stay out of both clients.
The returned Scrapy response has no attached request and includes selected
headers such as `Location` and `Retry-After`. Redirects and refusals are
returned without retry. A policy denial or HTTPX transport error raises
`scrapy.exceptions.IgnoreRequest`. Local gateway failures raise
`clients.GatewayError`. Leave the URL unscheduled on failure.

The ordinary browser, Scrapy middleware and scanning engine remain unsigned.

## Verify at a trusted origin

~~~python
import json
from pathlib import Path
from proxy_workbench.web_bot_auth import Verifier

# Pin both values independently in the server configuration.
agent = "https://agent.example.test/.well-known/http-message-signatures-directory"
origin = "https://service.example.test"
directory = json.loads(Path("agent-public.json").read_text(encoding="utf-8"))
verifier = Verifier(directory, agent=agent, origin=origin)
~~~

Keep this instance alive. Pass the method, exact HTTPS target, original
header pairs including any duplicates, and actual body to
`verifier.verify(method, url, headers, body=body)`. Require an empty body.
Use the receiving server's approved origin and the exact request target.
Never derive trust from a directory URL supplied by the requester.
The method returns the key ID or raises `AuthError` with a fixed reason code.

A verifier remembers up to 4,096 live nonces by default. It rejects a
replay, a full replay window, an invalid signature or a clock rollback.
The cache belongs to one instance in one process. A multi-worker service
needs shared replay enforcement. A process restart discards this cache.
Only this exact Workbench signature profile and the generated public
directory format are supported.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
