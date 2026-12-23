# Digest-pinned OCI cache for dedicated CI runners

Use this cache for a small, reviewed set of images on one dedicated runner
or [share it with approved runners over mutual TLS](#serve-private-ci-runners-over-mutual-tls).
It imports a local [OCI image layout](https://github.com/opencontainers/image-spec/blob/v1.1.1/image-layout.md)
and serves a digest-pinned subset of the
[OCI Distribution pull API](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#pull).
Local import, export, verification and ordinary serving work offline. Registry
access requires an explicit `pull` or a fixed `serve --upstream` binding.
The cache never runs images, extracts layers or changes Docker or network
settings.

## Admit an image

Use a layout from a trusted source that contains no secrets. Independently
obtain the intended immutable image digest and assign a local repository
name. In the example, `DIGEST` is `sha256:` followed by 64 lowercase hex
digits. Use a fresh cache path under a private local directory. Keep the
layout and cache separate.

```sh
proxy-workbench oci-cache add --layout ./reviewed-layout --cache ./ci-cache \
  --name ci/build/base --digest "$DIGEST"
proxy-workbench oci-cache verify --cache ./ci-cache --allow "ci/build/base@$DIGEST"
```

The same commands are available via `python -m proxy_workbench.oci_cache`.
The digest must identify a descriptor in `index.json` or the exact bytes
of `index.json` itself. Selecting an index includes all of its descendants.
Selecting one manifest excludes unselected images. For each
[descriptor](https://github.com/opencontainers/image-spec/blob/v1.1.1/descriptor.md)
the importer verifies the declared byte count and SHA-256, including when
a blob already exists in the cache. It copies only selected content.
The JSON receipt reports unique objects and bytes in that graph,
`added_bytes` and `reused_bytes`. These counts exclude reference records.

A new repository and digest become usable only after all referenced files
have been checked. The cache shares identical bytes across repositories.
A failed publication can leave unreferenced blobs. They are never exposed
merely because their digest is known. Keep the cache owner-only on POSIX.
Do not modify its files in place. If verification fails, rebuild into a
new folder from a trusted local layout.

## Compact a CI cache

Choose the admitted roots the next CI job needs and a new directory outside
the source cache. Its parent must already exist and should be private.
Keep the source stable during the operation. For example, to check whether
two approved images fit a 256 MiB budget, run

```sh
proxy-workbench oci-cache compact --cache ./ci-cache --output ./ci-next \
  --allow "ci/build/base@$DIGEST" --allow "ci/build/test@$TEST_DIGEST" \
  --max-bytes 268435456
```

This preview verifies the selected graphs locally and writes nothing.
Use one to 64 distinct `--allow` references. An index includes every
platform it references. Review the JSON receipt before confirming.

- `logical_bytes` sums each selected graph separately. `bytes` counts
  each distinct object once, as in `verify`. Of those bytes, `shared_bytes`
  belong to objects used by two or more roots. `saved_bytes` is the
  difference between `logical_bytes` and `bytes`.
- `total_bytes` adds `reference_bytes` to `bytes`. The positive
  `--max-bytes` limit covers this sum of file lengths. Allow extra space
  for filesystem overhead and the original cache. If the total exceeds
  the limit, the command returns `byte_limit` with the estimate, exits
  unsuccessfully and issues no confirmation ID.

Set `PLAN_ID` to the reviewed `plan_id`. Repeat the command with that
ID and check the new cache before switching the job to it.

```sh
proxy-workbench oci-cache compact --cache ./ci-cache --output ./ci-next \
  --allow "ci/build/base@$DIGEST" --allow "ci/build/test@$TEST_DIGEST" \
  --max-bytes 268435456 --confirm "$PLAN_ID"
proxy-workbench oci-cache verify --cache ./ci-next \
  --allow "ci/build/base@$DIGEST" --allow "ci/build/test@$TEST_DIGEST"
```

Confirmation binds the selected references, source and destination paths
and byte limit. The command verifies the selection again, copies each
object once and checks the copies before publishing the directory.
A damaged selected object or an existing destination stops publication.
On success `published` is true. Unselected references and unreferenced
objects stay behind. The original cache remains intact and no running
listener switches automatically. This operation never contacts a registry.

## Transfer one image to an offline runner

On the source machine, choose an exact name and root digest already
admitted to the cache. Use a new directory outside the cache under an
existing private local directory.

```sh
proxy-workbench oci-cache export --cache ./ci-cache --name ci/build/base \
  --digest "$DIGEST" --layout ./transfer
```

The command checks each object's size and SHA-256 while copying, rechecks
the copies and publishes the complete directory without replacing an
existing path. Missing or damaged files, links and conflicting descriptors
stop the export. The receipt counts unique graph objects and bytes,
excluding the new layout metadata.

Copy the entire `transfer` directory to the offline runner. Keep it
private. Set `DIGEST` on that machine from the independently approved
reference. Use the same digest even when transferring an index. The new
`index.json` lists the original root as its only descriptor. The original
root bytes are in `blobs/sha256`.

```sh
proxy-workbench oci-cache add --layout ./transfer --cache ./offline-cache \
  --name ci/build/base --digest "$DIGEST"
proxy-workbench oci-cache verify --cache ./offline-cache --allow "ci/build/base@$DIGEST"
```

The receiving runner can assign its own repository name in both commands.
The layout excludes other roots, cache records and local tag bindings.
A selected index includes every referenced platform. For a smaller copy,
first admit the desired platform manifest as a separate root. All selected
content, including annotations and opaque layers, travels unchanged.
Neither machine needs a registry connection, a listener or Docker.

## Transfer a set of images to offline runners

Use `pack` once on the source runner and `unpack` on each isolated runner.
Give every runner the approved names and digests independently. Choose
1–64 distinct `--allow NAME@sha256:HEX` pairs already admitted to the
source cache. Set `DIGEST` and `TEST_DIGEST` to the approved values,
including the `sha256:` prefix.

On the source machine, choose a new directory outside the cache under
an existing private parent and run

```sh
proxy-workbench oci-cache pack --cache ./ci-cache --layout ./transfer-set \
  --allow "ci/build/base@$DIGEST" --allow "ci/build/test@$TEST_DIGEST"
```

Copy the entire `transfer-set` directory unchanged to each runner. The
OCI layout contains one copy of each selected object, including shared
layers and all platforms of selected indexes. It omits cache records,
tag bindings and unselected images. The index includes a checksum of the
selection and its descriptors. It provides no proof of origin. Keep the
directory private and stable while copying and importing it.

On each receiver, choose a **new cache path** outside the layout under
an existing private parent. Use the same approved pairs in any order.

```sh
proxy-workbench oci-cache unpack --layout ./transfer-set --cache ./ci-next \
  --allow "ci/build/base@$DIGEST" --allow "ci/build/test@$TEST_DIGEST"
proxy-workbench oci-cache verify --cache ./ci-next \
  --allow "ci/build/base@$DIGEST" --allow "ci/build/test@$TEST_DIGEST"
```

`unpack` requires the exact layout produced by `pack`. It checks the
selection, layout metadata, file list, sizes and SHA-256 digests of all
graphs before staging the cache. An extra file, a missing layer, a link
or a mismatched selection stops the import. Both commands recheck staged
copies and publish the complete directory in one step. Neither command
overwrites an existing destination. If a transfer fails, keep using the
old cache and recopy the approved layout to a fresh directory.

The two receipts should match. `roots` counts approved pairs, `objects`
and `bytes` count unique content, and `saved_bytes` shows how much smaller
the selection is than copying each graph separately. The counts exclude
layout metadata and cache records. Switch the CI job to `./ci-next` only
after verification succeeds. A running listener keeps using its old cache.

## Fill missing objects through one private gateway

Use this only for an image and a registry you are authorized to access.
Independently obtain the root manifest or index digest. Start your existing
private Workbench listener and use its current loopback port. Choose the
exact lowercase HTTPS origin on the standard port, with no trailing slash,
path, query, credentials or wildcard. Set `NAME` to the repository path
without a registry prefix, tag or digest. For example, with `NAME=ci/build/base`
and the approved origin, digest and private port supplied separately, run

```sh
proxy-workbench oci-cache pull --cache ./ci-cache \
  --allow-registry "$REGISTRY" --name "$NAME" --digest "$DIGEST" \
  --gateway-port "$PRIVATE_PORT" --max-requests 32 --max-bytes 268435456 --timeout 120
proxy-workbench oci-cache verify --cache ./ci-cache --allow "$NAME@$DIGEST"
```

The origin and repository apply to this invocation only. A complete local
graph requires no network requests. A missing root is requested by digest.
Each missing child is requested using its parent descriptor under the same
repository. An index includes **all** its supported descendants. Pin the
platform-specific manifest instead if you need only one platform.

Before each registry or token GET, the client requests the listener's local
`/metrics` and requires a private pool with one matching and available
address. A rotating public pool or an empty listener does not qualify.
Keep that private port under your control throughout the pull. The
metrics are a readiness signal, not cryptographic proof of the listener's
identity. The private gateway handles the upstream route and destination
resolution. The client never connects directly to the registry.

Every GET to an external service uses HTTPS with certificate verification
and a fresh transport. By default, reads are anonymous and a challenge
ends the pull. Each object requires a single Content-Length and an
identity-encoded body. The client ignores environment proxy settings,
cookies and alternate URLs. It refuses redirects by default. The separate [Docker storage option](#approve-docker-hub-blob-storage) permits one specific transfer.
An HTTP 429 or 503 ends the pull with `registry_paused`. Respect the
provider's waiting period. The command never retries those responses.

The example shows the defaults. The allowed limits are 1–1,024 external
GETs, 1 byte–8 GiB of external response bodies and a 1–900 second deadline
shared across the pull. Each local readiness response is capped at 64 KiB.
The byte limit excludes HTTP and TLS overhead, local readiness probes and the
gateway's own accounting. Set a separate gateway budget when required.
The deadline covers network waits and is checked between local operations.
An in-progress filesystem operation can take longer.

The receipt adds `registry_requests` and `downloaded_bytes` to the normal
cache counts. Cached objects are rehashed. A damaged local object fails
the operation rather than being overwritten. New objects are staged
privately, checked against their digests and sizes and published by
content address. The name and root digest become available together
only after the full graph passes. A running server never acquires new
allowlist entries.

### Handle a public Docker Hub or GHCR challenge

Use `--public-bearer` only for an approved public image. Supply the full
repository path, including the namespace, and its independently approved
OCI digest. For an official Docker Hub image, include `library/` in `NAME`.
Use the same private gateway as above.

```sh
proxy-workbench oci-cache pull --cache ./ci-cache \
  --allow-registry https://registry-1.docker.io --name "$NAME" --digest "$DIGEST" \
  --gateway-port "$PRIVATE_PORT" --public-bearer
proxy-workbench oci-cache verify --cache ./ci-cache --allow "$NAME@$DIGEST"
```

For [GitHub Container Registry](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry),
use `--allow-registry https://ghcr.io` with the approved owner and image
path. The option authorizes exactly one corresponding token endpoint.

| Registry origin | Token endpoint | Service |
|---|---|---|
| `https://registry-1.docker.io` | `https://auth.docker.io/token` | `registry.docker.io` |
| `https://ghcr.io` | `https://ghcr.io/token` | `ghcr.io` |

Each missing object starts with an anonymous GET. Only a single matching
[Bearer challenge](https://docs.docker.com/reference/api/registry/auth/)
on HTTP 401 permits a token request. The challenge must contain exactly
the expected realm, service and `repository:NAME:pull` scope. The token
service receives that service and scope without user credentials. The
client sends the returned token once on the same object GET. It never
saves the token or uses it for another object. A second 401 stops the pull.
The option excludes both private token input modes. It is unavailable
with `SSLKEYLOGFILE` or `serve --upstream`.

Allow **three GETs per challenged object** in `--max-requests`. Both
the 401 body and token JSON count toward `--max-bytes` and
`downloaded_bytes`. Each has a separate 64 KiB cap and accepts a single
Content-Length or chunked transfer encoding. All requests share the same
deadline and private gateway checks. By default, if a registry redirects a layer GET
to storage, the pull stops with `redirect_refused`. Use a reviewed
[local layout](#admit-an-image) for those images.

### Approve Docker Hub blob storage

Some Docker Hub blobs are served by [Docker’s storage
service](https://docs.docker.com/desktop/setup/allow-list/). For a public
OCI image add `--docker-storage` to the previous `--public-bearer` command.
Allow up to four GETs per challenged blob. The private gateway, shared
deadline, body budget, descriptor size and SHA-256 checks still apply.

Only a registry HTTP 307 on a pinned blob can authorize one GET on
`production.cloudfront.docker.com` over HTTPS. The path must name the
exact requested SHA-256. Storage gets no registry credentials, cookies
or referrer. Redirects from the issuer, manifests, GHCR, private pulls
or the storage service itself are refused. If the registry uses a different
storage host, use a verified local OCI layout. The option never applies
to a background pull-through listener.

### Pull from your private registry

For a registry you control, obtain a short-lived Bearer token restricted
to **pull** for the exact repository and registry. The issuer controls
expiry, audience and permissions. Workbench treats the token as opaque.
Use this only if the registry accepts the token directly on a digest GET.
Check the approved HTTPS origin and repository before supplying the token.

```sh
proxy-workbench oci-cache pull --cache ./ci-cache \
  --allow-registry "$REGISTRY" --name "$NAME" --digest "$DIGEST" \
  --gateway-port "$PRIVATE_PORT" --bearer-prompt
```

The hidden prompt shows the destination. Enter only the token, without
the word `Bearer`. If echo cannot be disabled, the command stops. For CI,
replace `--bearer-prompt` with `--bearer-stdin`. Have a trusted producer
write a single ASCII token of up to 8,192 bytes to a dedicated pipe and
close it. One final LF or CRLF is optional. Terminal input and ordinary
files are refused in pipe mode. Never put the token in a command line,
environment variable, configuration file or build log. Token input happens
once before the transfer deadline starts, even on a complete cache hit.
A configured `SSLKEYLOGFILE` prevents authenticated pulls.

The client adds the token only to HTTPS requests for missing, pinned
objects under the selected origin and repository. It sends no token in
the gateway readiness check or CONNECT headers and saves none in the
cache or receipt. There is no login, challenge exchange, refresh or
anonymous retry. A 401 or 403 ends the pull with `registry_refused`.
Check the issuer's scope and expiry before trying again.

Use `verify` and the offline `serve` command below for the admitted graph.
The default listener requires trusted clients. Anyone who can reach it can
read the allowed content even after the registry token expires.
`serve --upstream` supports anonymous registry reads only.

## Serve a fixed allowlist

```sh
proxy-workbench oci-cache serve --cache ./ci-cache --port 0 \
  --allow "ci/build/base@$DIGEST"
```

Repeat `--allow` for additional approved roots. Startup rechecks every
selected graph in this offline mode. Port 0 chooses an available port and prints a JSON receipt
containing the actual `url`. A fixed port must be in 1024–65535. Stop the
foreground process with Ctrl+C. Restart to change the allowlist.

The default listener uses plain HTTP on `127.0.0.1`. For example, with `PORT` set
to the printed port and `LAYER_DIGEST` taken from the allowed manifest, a
local HTTP client can use the following requests.

```sh
curl -q --noproxy '*' -f "http://127.0.0.1:$PORT/v2/"
curl -q --noproxy '*' -f "http://127.0.0.1:$PORT/v2/ci/build/base/manifests/$DIGEST"
curl -q --noproxy '*' -fI "http://127.0.0.1:$PORT/v2/ci/build/base/blobs/$LAYER_DIGEST"
```

GET and HEAD return the original content type for manifests and indexes,
and `application/octet-stream` for configs and layers. Successful object
responses include `Content-Length` and `Docker-Content-Digest`. Each request
rechecks its object. A missing route returns 404. Damaged storage returns
500. No failure redirects to another registry. Writes are refused.

## Serve private CI runners over mutual TLS

Use this mode on a private network you control. All approved runners can
read the same set of images. By default, prepare the cache with `add`,
`unpack` or `pull` first. This offline mode needs no registry access or
token. You can also [authorize fills on a cache miss](#allow-private-runners-to-fill-the-cache).

1. Choose one IPv4 address already assigned to the cache host and a fixed
   port reachable only by the runners. Use exact addresses in `10.0.0.0/8`,
   `172.16.0.0/12` or `192.168.0.0/16` for the server and runners.
   For a local TLS check, use `127.0.0.1` on both sides. Wildcards, network
   prefixes, public addresses and hostnames are rejected.
2. Keep the PEM files outside the cache in protected local storage.
   Give the server its certificate chain (leaf first, with the exact bind
   address as an IP subject alternative name), its matching unencrypted
   private key (owner-only, mode 0600 on POSIX) and one dedicated self-signed
   runner CA root certificate. Keep all CA signing keys off these machines.
3. Issue a separate client authentication certificate and key for each
   runner. Obtain the public leaf certificates through a trusted channel.
   For each runner, compute the SHA-256 of the DER leaf. Set `PIN_A` and
   `PIN_B` to the respective 64 lowercase hex digits. For example, with
   OpenSSL, use the final field printed by this command for runner A.

   ```sh
   openssl x509 -in runner-a.cert -outform DER -out runner-a.der &&
     openssl dgst -sha256 runner-a.der
   ```

Start the cache with each fingerprint bound to the exact source address
the server will see. Replace the example addresses and use the independently
approved image digest.

```sh
proxy-workbench oci-cache serve --cache ./ci-cache --port 5443 \
  --allow "ci/build/base@$DIGEST" --private-bind 10.20.0.5 \
  --tls-cert ./tls/server.pem --tls-key ./tls/server.key --client-ca ./tls/runners.crt \
  --client "10.20.0.11=sha256:$PIN_A" --client "10.20.0.12=sha256:$PIN_B"
```

Check for `"mutual_tls": true`, `"clients": 2` and an HTTPS URL in the
startup receipt. Provide 1–64 unique fingerprints. A shared source IP can
have several pins. Restart with an updated list to rotate a certificate
or remove access. There is no online revocation check.

### Allow private runners to fill the cache

Enable this only if every approved runner may spend the same download
budget. Use a private Workbench gateway on the cache host and an approved
HTTPS registry that permits anonymous digest reads. Set `PRIVATE_PORT`
to the gateway's loopback port and `REGISTRY` to the exact HTTPS origin
as in [the gateway instructions](#fill-missing-objects-through-one-private-gateway).
The runner CA is for client authentication only. The registry must pass
the normal upstream TLS check.

With the same server and runner identities as above, the cache may start
empty. Start the listener on the cache host with explicit approval.

```sh
REF="ci/build/base@$DIGEST"
proxy-workbench oci-cache serve --cache ./ci-cache --port 5443 \
  --private-bind 10.20.0.5 --tls-cert ./tls/server.pem --tls-key ./tls/server.key \
  --client-ca ./tls/runners.crt --client "10.20.0.11=sha256:$PIN_A" \
  --client "10.20.0.12=sha256:$PIN_B" --confirm-runner-fill \
  --allow "$REF" --upstream "$REF=$REGISTRY" --gateway-port "$PRIVATE_PORT" \
  --max-requests 32 --max-bytes 268435456 --timeout 120
```

Check for `mutual_tls` and `pull_through` both set to true, `bound_roots`
equal to 1 and the expected budget. Repeat the `--allow` and `--upstream`
pair for additional approved roots, up to 64. Use one origin per
repository. Any root without an upstream must be complete locally at
startup. Private serving always rejects tag bindings.

The server checks the source IP, client chain and pinned leaf before
handling a request. Only the operator's bindings determine the upstream
and gateway. No client headers, keys or tokens travel upstream. The
first GET or HEAD for a bound root can fetch its entire graph, including
when you run `runner-check` below. Allow time for this in the client's
deadline. Two runners requesting the same cold root share one fill.

The [shared limits and failure rules](#fill-an-approved-image-on-a-client-cache-miss)
apply across all runners. Verified hits stay available if the gateway
or registry stops responding. To return to offline serving, verify the
required graphs and restart with the first private command above.

### Check one approved manifest from the runner

Run this check on the runner before a job that uses the private Workbench
listener. Use the approved cache IP and port, the runner's client chain and
matching unencrypted private key (mode 0600 on POSIX), and a PEM file with
only the self-signed root that signs the **server** chain. Keep the files
in protected local storage. Disable TLS key logging.

Obtain `CA_SHA256` independently from the cache administrator. It must
contain the 64 lowercase hex digits of the SHA-256 of the root certificate
in DER form. The administrator can compute it from a trusted copy using
the final field printed by the following command.

```sh
openssl x509 -in ca.crt -outform DER -out server-root.der &&
  openssl dgst -sha256 server-root.der
```

Set `DIGEST` to the independently approved `sha256:…` reference and run

```sh
proxy-workbench oci-cache runner-check --private-host 10.20.0.5 --port 5443 \
  --server-ca ./ca.crt --server-ca-sha256 "$CA_SHA256" \
  --tls-cert ./client.cert --tls-key ./client.key \
  --allow "ci/build/base@$DIGEST" --max-bytes 4194304 --timeout 10
```

The check pins the root before connecting, verifies the server chain
and exact IP, then sends `HEAD /v2/` and one digest-pinned manifest GET
to that same address. It uses only the supplied CA. The host must be one
RFC 1918 IPv4 address or `127.0.0.1`, with a port in 1024–65535. Both
requests share the deadline in seconds (1–120, default 10). The byte
limit covers the manifest or index body (1–4194304, default 4194304).
There are no retries, redirects, proxy lookups or token exchanges.

Exit 0 prints JSON with `ok: true`, `digest`, `bytes` and `media_type`
after checking the response headers, body hash and OCI document. The
check never fetches child objects, writes a cache or invokes Docker.
It cannot establish that all layers are readable or that Docker is
configured. Use `verify` on the cache host to check the full graph.

Stop the job on a nonzero exit. Exit 2 reports invalid CLI syntax on
stderr. Exit 1 prints a JSON error code on stdout. Network checks also
identify the failing `stage` as `api` or `manifest`.

- For `server_ca_pin_mismatch` or `server_certificate_refused`, check
  the independently obtained pin, server chain, validity and IP SAN.
- For `runner_tls_failed`, `runner_connection_failed` or `runner_timeout`,
  check the route, port and server's source-IP and client certificate
  bindings. A rejected runner may receive no HTTP response.
- For `manifest_unavailable`, check the exact allowlisted name and digest.
  For `byte_limit`, compare the reviewed manifest size with the job limit.
  For `digest_mismatch` or `cache_http_error`, verify the cache on its host.

### Configure each Docker daemon

For a native Linux Docker Engine running as root, provision the following
files on the daemon host under `/etc/docker/certs.d/10.20.0.5:5443/`
using the exact cache IP and port. See the [Docker registry certificate
guide](https://docs.docker.com/engine/security/certificates/).

- `ca.crt` contains the root CA certificate that signed the **server** chain.
- `client.cert` contains this runner's client certificate followed by any
  required intermediate certificates.
- `client.key` is this runner's matching key, readable only by the daemon
  owner. Keep just one client pair in this directory.

Use a direct route and a clean Docker CLI configuration without login
credentials. Keep certificate verification enabled. Do not mark the
registry insecure. Have CI stop if the pull or digest check fails.

```sh
REPO=10.20.0.5:5443/ci/build/base
docker pull "$REPO@$DIGEST" &&
  docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$REPO@$DIGEST" |
  grep -Fx "$REPO@$DIGEST"
```

### Private listener failures

- A partial TLS configuration, `SSLKEYLOGFILE`, invalid key or IP mismatch,
  or an incomplete offline image graph prevents startup. Check the bind
  address, certificate validity, file permissions and `oci-cache verify`.
  No listener falls back to HTTP. Private upstream access requires
  `--confirm-runner-fill`, `--upstream` and `--gateway-port` together.
- The server requires TLS 1.2 or newer. An unlisted source IP, a failed
  client chain check or a mismatched fingerprint closes the connection
  before any OCI response. Check the runner's observed IP, leaf fingerprint
  and CA chain. A client must also trust and verify the server IP.
- Only GET and HEAD are supported. The server requires the exact numeric
  Host and port. Unlisted objects return 404. In offline mode, missing
  or damaged files after startup return 500. Repair the local cache
  and restart. In fill mode, a missing object from an admitted graph
  can trigger another fill. Corrupt bytes are never overwritten.

## Pin local tags for CI

If a CI job expects a tag, bind it to a reviewed root at startup. For
example, to let the job request `ci/build/base:stable`, run

```sh
proxy-workbench oci-cache serve --cache ./ci-cache --port 0 \
  --allow "ci/build/base@$DIGEST" --tag "ci/build/base:stable=$DIGEST"
```

The startup receipt includes `bound_tags` when aliases are configured.
Using the printed port, check the tag and compare the
`Docker-Content-Digest` header with `$DIGEST`.

```sh
curl -q --noproxy '*' -fI "http://127.0.0.1:$PORT/v2/ci/build/base/manifests/stable"
```

GET and HEAD return the same manifest or index headers as the digest URL.
GET serves the same verified bytes. Keep using digests for blobs.

- Repeat `--tag NAME:TAG=sha256:HEX` for more aliases. Each target must
  be an explicit `--allow` root in that repository. A child of an index
  needs its own approved root to receive a tag. Duplicate bindings for
  one name and tag are rejected.
- Tags are case-sensitive, 1–128 ASCII characters long. Start with a
  letter, digit or underscore. Subsequent characters may also include
  periods and hyphens. Unknown tags return 404, including `latest`
  unless explicitly bound.
- Bindings last only for this process. Restart with an updated allowlist
  and tag mapping to change a pin. No tag is inferred from layout
  annotations, saved in the cache or resolved against a registry.
- The example is offline. If you also configure `--upstream` for this
  root, a tag request can trigger the same digest-pinned fill as a
  digest request, with the same shared budget. The upstream receives
  only digest requests.

## Pull a local image with Docker

Use an isolated Linux runner where the Docker daemon shares the listener's
loopback interface. The daemon must already accept plain HTTP on loopback.
Use a clean CLI configuration without credentials or credential helpers.
A remote daemon or a Docker Desktop VM can have a different loopback
interface. Keep the listener on `127.0.0.1`.

Start the offline listener above. In another shell set `PORT` to the port
in the startup receipt and `DIGEST` to the reviewed manifest digest.
The image reference omits the HTTP scheme and the `/v2/` API path.

```sh
REPO="127.0.0.1:$PORT/ci/build/base"
docker pull "$REPO@$DIGEST"
docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$REPO@$DIGEST" |
  grep -Fx "$REPO@$DIGEST"
```

If you started the listener with the explicit `stable` binding above,
you can also pull the same image by tag and check its immutable reference.

```sh
docker pull "$REPO:stable"
docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$REPO:stable" |
  grep -Fx "$REPO@$DIGEST"
```

Both checks should print the exact repository and manifest digest. Docker
stores the image locally and unpacks its layers. These commands do not
start a container. Docker's image ID identifies the configuration and can
differ from the digest you approved.

## Fill an approved image on a client cache miss

For plain HTTP use a dedicated, trusted runner. A local client can spend
the configured allowance by requesting an approved image. Obtain the
root digest independently, start the private Workbench gateway and set
`REGISTRY` to an approved HTTPS origin as described above. For example,
the owner can authorize one repository and root digest for this process.

```sh
REF="ci/build/base@$DIGEST"
proxy-workbench oci-cache serve --cache ./ci-cache --port 0 \
  --allow "$REF" --upstream "$REF=$REGISTRY" --gateway-port "$PRIVATE_PORT" \
  --max-requests 32 --max-bytes 268435456 --timeout 120
```

Give the client only the printed loopback address, repository path and
immutable digest. A client supporting plain HTTP on loopback can request
`127.0.0.1:PORT/ci/build/base@sha256:HEX` using ordinary OCI GET and HEAD
requests. Replace `PORT` and `HEX` with the actual port and digest digits.
The cache does not configure the client's registry or fallback behavior.

- Each `--upstream` must match one exact `--allow` reference. Repeat the
  pair for more roots. Different digests of the same repository must use
  one origin. A root without a binding must be fully available locally.
  Bindings are read once at startup. Requests cannot supply an origin,
  redirect target, gateway, tag binding, digest mapping or credentials.
- A cold GET or HEAD for a bound root manifest fills its entire graph,
  including all platforms of a pinned index. The first request waits for
  the graph. Use a single-platform manifest digest for a smaller transfer.
  Unknown children, wrong repositories and unlisted roots return 404
  without reaching a registry. Once the parent graph has passed, its
  missing descendants can be recovered through that same binding.
- The listener serializes fills and rechecks the cache after waiting.
  Concurrent requests for one graph share the first fill, and another
  graph can reuse verified layers. Hits remain readable while a fill
  runs. The client receives no newly fetched graph until the complete
  set passes size, digest and descriptor checks. Corrupt local files
  cause a refusal. They are never silently replaced.
- The request and response-body limits above are **shared across all
  bindings for this process**, including bytes read before a failed
  digest check. Each fill has its own deadline including queue time.
  A local metrics probe precedes each registry GET. The same private
  gateway, HTTPS and redirect restrictions as anonymous `pull` apply.
  Keep the approved port under your control.
- The listener returns 429 when the budget is exhausted or the registry
  responds with 429 or 503. An upstream pause covers the entire origin.
  A failed fill blocks that root for the rest of the session. A missing
  private gateway, timeout or rejected upstream response can produce
  503, 504 or 502. Already verified hits remain available. Stop the
  listener and address the cause before starting a new session. Observe
  the publisher's waiting period and quotas.

## Limits

- Default loopback clients must be trusted. Other processes sharing this loopback
  interface can read permitted content. The server rejects credentials,
  cookies and browser origins. It does not configure Docker, system trust, proxies
  or a CI client's own fallback policy.
- Known credential patterns in JSON can block import. Opaque layers may
  still contain sensitive data. This is not a secret scanner or signature
  verifier. The operator must trust the original digest and image contents.
- Supported formats are OCI layout 1.0.0, schema 2 OCI indexes, image
  manifests, OCI image configs and tar layers with no compression, gzip
  or zstd. URL and inline descriptors, artifact and subject graphs and
  foreign layers are refused. No tag listing, push, deletion, catalog or
  range serving. Docker CLI and Engine 28.5.2 with overlay2 were tested
  on Linux ARM64 with a single-platform OCI manifest and one gzip layer.
  The daemon tried HTTPS first, then used HTTP on the same loopback port.
  Other clients, multi-platform Docker pulls and full OCI conformance
  remain unverified.
- Limits per selected graph are 1,024 unique objects, depth 12, 4 MiB per
  JSON document, 2 GiB per layer and 8 GiB total. Up to 64 roots can be
  selected. GET snapshots larger than 1 MiB use temporary storage so a
  change to a cache file cannot alter a response mid-transfer. Allow space
  for concurrent requests. The cache has no automatic eviction.

## Private runner acceptance

In a separate Linux ARM64 guest, the cache and clients ran in two network
namespaces linked by a private virtual Ethernet pair without a default
route or an external adapter. Docker Engine 28.5.2 pulled the approved
single-layer fixture over mutual TLS. The image ID, layer and repository
digest matched. A second client fetched the manifest with its own address
and certificate. The same certificate from the wrong source address was
refused. Docker could not pull an unlisted repository. This test used
temporary certificates and a preloaded cache. An external private registry
and a physical LAN were outside the exercise.

## Reproduce the checks

Run `python -m unittest tests.integrations.test_oci_runner184` for the runner CLI,
temporary mutual TLS identities, malformed responses, deadlines and
byte limits. All connections stay on IPv4 loopback.

Run `python -m unittest tests.integrations.test_registry_auth169` for Docker Hub and
GHCR challenges, token isolation, limits and refusals on a synthetic
transport. This check never contacts either service.

Run `python -m unittest tests.integrations.test_oci_fleet194` for concurrent cold HEAD
and GET requests from two pinned runners, shared limits, refusals and
reads after gateway failure. These tests use real loopback sockets,
temporary certificates and a synthetic HTTPS registry inside CONNECT.

Run `python -m unittest tests.integrations.test_oci_fleet168` for concurrent reads
from two temporary client identities over HTTPS, refusals and cache
damage. These checks use the CLI and real loopback sockets. They do
not exercise a LAN or a Docker daemon over mutual TLS.

Run `python -m unittest tests.integrations.test_oci_cache164` to check authorized
and anonymous pulls against a synthetic HTTPS registry inside a loopback
CONNECT tunnel. The tests use a temporary CA and a synthetic token.

Run `python -m unittest tests.integrations.test_oci_cache158 tests.project.test_oci_cache159 tests.integrations.test_oci_transfer167`
to check transfers, compaction and delivery to two independent temporary
caches with socket creation blocked.

Run `python -m unittest tests.integrations.test_oci_cache140 tests.integrations.test_oci_tags147 tests.integrations.test_oci_cache154`
for synthetic offline imports and real loopback requests. The Docker case
is skipped by default.

To include Docker, use a disposable Linux ARM64 VM with only loopback,
no host mounts and an empty local Docker daemon on `/var/run/docker.sock`.
From the checkout inside that VM run

```sh
PWB_DISPOSABLE_OCI=1 python -m unittest -v tests.integrations.test_oci_cache154
```

The test imports an image containing one text file through the Workbench
CLI. It checks refusal of an unlisted repository, an unbound tag and a
config digest used as a manifest. It then pulls by digest and by pinned
tag and compares the stored manifest, config and uncompressed layer
digests. The image stays in the guest until you discard the VM.

### Cold cache with two runners

In an isolated ARM64 Linux guest, two network namespaces were connected
over a virtual Ethernet pair with no external adapter or default route.
The cache started empty. The first authorized client fetched a pinned
manifest, configuration and one layer over a private Workbench gateway
and a synthetic HTTPS registry. The registry saw exactly three GETs.
A mismatched certificate and source IP were refused. After the registry
and gateway stopped, the first client still obtained the manifest and
Docker pulled the image with a different client certificate. The digest,
configuration ID and layer matched. An unlisted repository was refused.
No container was started. This checks an authorized local registry, without
using external registry accounts or a physical LAN.
