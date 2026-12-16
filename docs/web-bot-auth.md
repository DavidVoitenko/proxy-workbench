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

Only the `check` subcommand sends a request. First review the destination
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

~~~python
from proxy_workbench import clients, web_bot_auth, web_bot_keys

agent = "https://agent.example.test" + web_bot_auth.DIRECTORY_PATH
origin = "https://service.example.test"
signer = web_bot_auth.Signer(web_bot_keys.load("wba-private/agent.pem"),
                             agent=agent, origin=origin)
with clients.httpx_client(port=8899, signer=signer) as client:
    response = client.get(origin + "/health", timeout=5)
    print(response.status_code)
~~~

`clients.requests_session` also accepts `signer=signer`. Both clients
sign only prepared, bodyless HTTPS GET and HEAD requests to the configured
origin. Do not combine signing with cookies or an Authorization header.
The default clients remain unsigned. Browser navigation, Scrapy and the
general scanning engine do not use this signer.

## Verify at a trusted origin

~~~python
import json
from pathlib import Path
from proxy_workbench.web_bot_auth import Verifier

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
