# Digest-pinned OCI cache for a dedicated CI runner

Use this cache for a small, reviewed set of images on one dedicated runner.
It imports a local [OCI image layout](https://github.com/opencontainers/image-spec/blob/v1.1.1/image-layout.md)
and serves a digest-only subset of the
[OCI Distribution pull API](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#pull).
Local import, verification and serving work offline. Only the explicit
`pull` command can contact an approved registry. The cache never runs
images, extracts layers or changes Docker or network settings.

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

Before each registry GET, the client requests the listener's local
`/metrics` and requires a private pool with one matching and available
address. A rotating public pool or an empty listener does not qualify.
Keep that private port under your control throughout the pull. The
metrics are a readiness signal, not cryptographic proof of the listener's
identity. The private gateway handles the upstream route and destination
resolution. The client never connects directly to the registry.

Registry GETs use HTTPS with certificate verification and a fresh client
for each object. Proxy settings from the environment, credentials, cookies,
redirects, authentication challenges and alternate URLs are not used.
The registry must support anonymous, nonredirecting reads with a single
Content-Length and an identity-encoded body. A registry that redirects
layers to storage or requires even an anonymous bearer token is unsupported.
An HTTP 429 or 503 ends the pull with `registry_paused`. Respect the
provider's waiting period. The command performs no automatic retries.

The example shows the defaults. The allowed limits are 1–1,024 registry
GETs, 1 byte–8 GiB of registry response bodies and a 1–900 second deadline
shared across the pull. Each local readiness response is capped at 64 KiB.
The byte limit excludes HTTP and TLS overhead, control traffic and the
gateway's own accounting. Set a separate gateway budget when required.
The deadline covers network waits and is checked between local operations.
An in-progress filesystem operation can take longer.

The receipt adds `registry_requests` and `downloaded_bytes` to the normal
cache counts. Cached objects are rehashed. A damaged local object fails
the operation rather than being overwritten. New objects are staged
privately, checked against their digests and sizes and published by
content address. The name and root digest become available together
only after the full graph passes. A running server never acquires new
allowlist entries or fetches cache misses.

## Serve a fixed allowlist

```sh
proxy-workbench oci-cache serve --cache ./ci-cache --port 0 \
  --allow "ci/build/base@$DIGEST"
```

Repeat `--allow` for additional approved roots. Startup rechecks every
selected graph. Port 0 chooses an available port and prints a JSON receipt
containing the actual `url`. A fixed port must be in 1024–65535. Stop the
foreground process with Ctrl+C. Restart to change the allowlist.

The only listener is plain HTTP on `127.0.0.1`. For example, with `PORT` set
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

## Limits

- Local clients must be trusted. Other processes sharing this loopback
  interface can read permitted content. The server rejects credentials,
  cookies and browser origins. It does not configure Docker, TLS, proxies
  or a CI client's own fallback policy.
- Known credential patterns in JSON can block import. Opaque layers may
  still contain sensitive data. This is not a secret scanner or signature
  verifier. The operator must trust the original digest and image contents.
- Supported formats are OCI layout 1.0.0, schema 2 OCI indexes, image
  manifests, OCI image configs and tar layers with no compression, gzip
  or zstd. URL and inline descriptors, artifact and subject graphs and
  foreign layers are refused. No tags, push, deletion, catalog or range
  serving. Full OCI conformance and Docker pull interoperability have not
  been established.
- Limits per selected graph are 1,024 unique objects, depth 12, 4 MiB per
  JSON document, 2 GiB per layer and 8 GiB total. Up to 64 roots can be
  selected. GET snapshots larger than 1 MiB use temporary storage so a
  change to a cache file cannot alter a response mid-transfer. Allow space
  for concurrent requests. The cache has no automatic eviction.

Run `python -m unittest tests.test_oci_cache140` for synthetic offline
imports and real loopback requests. The fixtures contain no executable
image payloads.
