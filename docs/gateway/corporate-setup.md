# A corporate CA for one task

[Русский](corporate-setup.ru.md)

`corporate-setup` checks your HTTPS service and finds the root in Python's
standard TLS context. If an administrator has allowed using that root in a
specific program, you can prepare a portable bundle. The command does not
install certificates, does not change application or OS settings and does
not start client programs.

## 1. Check your service

You need Python 3.13+ with access to both TLS chains. Use a separate
terminal without `SSL_CERT_FILE` and `SSL_CERT_DIR`. Give your HTTPS
address without a path, parameters or credentials. Repeat the exact name
in lower case (ASCII or Punycode) or an IP without square brackets and port.

```sh
python -m proxy_workbench corporate-setup \
  --origin https://service.example:8443 \
  --confirm-owner service.example
```

Each run with these parameters allows a direct connection. The service
will see the connection address and, when a domain is used, will receive
SNI. The command performs a TLS handshake without HTTP, a proxy or a
client certificate. If a direct route is forbidden, use the [offline chain check](corporate-chain.md).

In preview mode the command only prints JSON. With `matched`, the
`verified_chain_sha256` value contains SHA-256 sums over DER in order from
the server certificate to the root. The last certificate must be in the
local store, even if the server sent it. `root_not_after` shows its expiry
time in UTC.

If the current fingerprint of the server certificate is known, obtained
from the service owner through an independent channel, add
`--expected-leaf-sha256 "$SERVER_DER_SHA256"`. If it differs, the command
returns `unexpected_leaf`, shows the observed `leaf_sha256` and does not
issue a bundle. Ask the administrator for the reason. The certificate may
have changed at renewal, on another service node, or during corporate
HTTPS inspection. From one chain alone you cannot establish interception
or that the root belongs to the company. Without a reference,
`leaf_matches_expected` is `null`.

## 2. Choose and confirm the root

Get the administrator's permission to carry exactly this root into the
chosen client. Compare both sums through an independent channel. Use 64
hexadecimal digits without colons. Copying values only from the report
does not confirm the CA's origin.

| Report field | What to compare | Parameter |
| --- | --- | --- |
| `anchor_sha256` | Fingerprint of the root certificate over DER | `--root-sha256` |
| `root_pem_sha256` | SHA-256 of one public root PEM with LF line breaks and a final newline | `--confirm-sha256` |

Substitute the compared values and a new absolute path in an existing
local folder. For a repeat check without writing, omit `--bundle-dir`.
If you compare the server with a reference, repeat `--expected-leaf-sha256` here too.

```sh
python -m proxy_workbench corporate-setup \
  --origin https://service.example:8443 \
  --confirm-owner service.example \
  --root-sha256 "$ADMIN_ROOT_DER_SHA256" \
  --confirm-sha256 "$ADMIN_ROOT_PEM_SHA256" \
  --bundle-dir /local/task-ca
```

The check establishes TLS again with mandatory SAN name verification,
validity periods and the full chain. Then `cryptography` independently
builds a path from the server certificate through the presented
intermediate CAs to the single suitable self-signed root from the same TLS
context. Both paths must match entirely. With several roots, a missing
intermediate CA or mismatched sums, export is excluded.

With `bundle_created`, `company-ca.pem` contains one public root. Save
`ca_sha256` separately and compare the file after carrying it over. An
existing folder is not replaced. Exit code 0 means success, 1 means
refusal, 2 means an argument error.

## 3. Connect the chosen client and revoke access

Go to the bundle folder. For a one-off task in a POSIX shell, set only the
needed variable before the command, for example
`NODE_EXTRA_CA_CERTS="$PWD/company-ca.pem" node /local/task.js`. The
`session.env` file contains paths relative to the process working folder.
The [examples for Python, Requests, pip, Node.js and Git](corporate-ca.md#один-запуск-клиента)
show how to pass an absolute path. For [Docker and Compose](corporate-ca.md#docker-и-compose),
study `Dockerfile.example` and `compose.example.yaml`. They mount the
certificate for one build step or one service. Docker's trust in
registries stays as it was.

The chosen CA can also certify other addresses the program contacts.
Limit the scope to one task. Do not add variables to a shared shell
profile. To end trust, close the process and its descendants, stop the
affected containers, remove the reference to the environment file or the
PEM mount, and start the client again without these settings. Take bundle
copies out of use. An already running client may have kept the CA in
memory. Certificate revocation at the issuer and changes to corporate
policy remain the administrator's task.

### Local check without system roots

In the project source tree, run `python -m unittest -v tests.base.test_corporate_setup150`.
The test starts `python -m proxy_workbench corporate-setup` for a temporary
HTTPS service on `127.0.0.1`. Instead of the system store, it passes two
test roots to the TLS context. It checks the choice of one root, refusal
on ambiguity and the ban on writing a bundle when fingerprints mismatch.

Three separate Python processes start with an empty store. Only the second
loads the root from a copy of the bundle at the `SSL_CERT_FILE` path from
`session.env` and receives HTTP 200. The first and third reject the
service certificate. This lets you check the setting's lifetime in a test
client. A specific application's behaviour depends on how it loads trusted CAs.

### Checking the standard OpenSSL store in a disposable Linux

The checked configuration is Linux ARM64, Python 3.14.11 and OpenSSL
3.5.10. Use only a separate virtual machine without a network adapter and
shared folders with the host. Bring up the `lo` interface. You need the
project sources with dependencies and Python 3.13+ whose
`ssl.get_default_verify_paths().openssl_cafile` equals `/etc/ssl/cert.pem`.

When this machine loads, prepare an empty `tmpfs` file system on
`/etc/ssl` with source name `pwb-trust` and write rights for the test
user. The test will check these conditions before creating a file. Run it
from the project root as a regular user without `SSL_CERT_FILE` and
`SSL_CERT_DIR`.

```sh
PWB_DISPOSABLE_TRUST=1 python -m unittest -v tests.project.test_corporate_setup154
```

The test creates disposable certificates inside the machine. At first the
standard file contains only an unrelated root. The command and a separate
Python HTTPS client reject the service certificate on `127.0.0.1`. After
the needed root is added, the client receives HTTP 200. The command
checks the whole chain, rejects the choice of the unrelated CA and
exports only the confirmed root. Then the test deletes the store file it
created. Both connections are rejected again, although the bundle remains
on disk. The `corporate-setup` command itself does not change the store.

### One bundle for several clients

For an end-to-end check from the project root, run
`python -m unittest -v tests.base.test_corporate_clients152` on Python
3.13+. The test substitutes two temporary roots only at the root-loading
stage in `corporate-setup`. The temporary services listen only on
`127.0.0.1`. The command checks a chain of three certificates and issues
one bundle. The test carries the folder over whole and checks that after
each client run all files stayed unchanged.

Python with the usual `http.client.HTTPSConnection`, curl, Git, Node.js,
pip and Requests each receive one line from `session.env` in a separate
process with a temporary home folder. Git reads a list of references, pip
asks for versions from a test index with `--use-deprecated=legacy-certs`
without downloading packages. Unavailable programs and modules are marked
as `skipped`.

| Run conditions | Checked result |
| --- | --- |
| Before the variable is passed | The client rejects the certificate before sending HTTP. |
| The variable is set for one process | The client receives the expected service response. |
| Another port and another certificate from the chosen CA | The request passes. Trust in the process extends to other addresses too. |
| Another port and a certificate from the second CA | The client rejects the certificate before sending HTTP. |
| A new process without the variable, the bundle still on disk | The original service fails the TLS check again. |

When Compose is available, the test checks the `docker compose config`
result for the same bundle. For the Dockerfile, the `RUN` step and the
path to the temporary secret are checked. The Python commands from both
examples load the PEM locally. BuildKit builds and container starts are
not part of the test. The check does not change certificate stores and
does not confirm behaviour in a specific organisation's network.

### Checking containers in a disposable Linux

Check the PEM from the bundle folder by the commands in its `README.md`.
Compare `ca_sha256` before starting. Keep the `--no-cache` flag in the
`docker build` command. When the secret contents are replaced, BuildKit
may reuse the previous step's result and skip loading the new PEM. The
`--network=none` flag disables the network for build steps. It does not
limit Docker's requests to the registry for the base image.

For the separate test, prepare a disposable Linux without a network
adapter and shared folders with the host. Inside you need Python 3.13+
with the project dependencies, a local Docker Engine with BuildKit,
Compose and a pre-loaded `python:3.12-slim` image. From the source tree
root inside this machine, run

```sh
PWB_DISPOSABLE_BUILDKIT=1 python -m unittest -v tests.project.test_corporate_buildkit153
```

The test creates an image and cache in the local Docker. After the check,
delete the disposable machine. The checked configuration is Linux ARM64,
Docker Engine 28.5.2 and Compose 2.40.3. To build `Dockerfile.example`,
the test uses the built-in Compose client with `COMPOSE_BAKE=false`. In
this version Compose already marks that mode as deprecated. A separate
Buildx plugin and the `docker build` command from the instructions are
not checked in this test.

The test issues a bundle through `corporate-setup` with two temporary
roots and checks both examples. After a build without the mounted PEM, a
container from the created image rejects the test certificate. The
service from `compose.example.yaml` receives the file read-only. When the
check client runs in it, a request to `127.0.0.1` returns HTTP 204. A new
container without the PEM rejects the certificate again. When the PEM is
absent or damaged, the build and the service start end with an error. The
test compares the bundle files and the Docker client's original settings.

## If the check stops

| Code | Action |
| --- | --- |
| `system_roots_overridden` | Run the command in a clean environment without CA path overrides. |
| `unsupported_verification` | Check the Python version, support for chain methods and certificate algorithms. |
| `hostname_mismatch`, `tls_certificate_rejected` | Check the name, validity periods, chain completeness and root availability for Python together with the administrator. |
| `ambiguous_ca_match`, `tls_chain_inconsistent` | Ask the administrator for an unambiguous chain. |
| `root_fingerprint_mismatch`, `pem_pin_mismatch` | Repeat the preview and compare both values again through an independent channel. |
| `bundle_exists`, `local_bundle_required` | Give a new absolute local path without links and `..` transitions. |

Coverage depends on the Python build and its standard OpenSSL. Roots
visible to the browser or the OS keychain may be absent from this
context. External store policies are not carried into the PEM, and OCSP
and CRL revocation checking is not performed. See the [check details and other codes](corporate-chain.md)
and the [mode with an administrator-issued PEM](corporate-ca.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or on [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
