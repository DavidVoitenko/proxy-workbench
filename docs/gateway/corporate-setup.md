# A corporate CA for one task

[Русский](corporate-setup.ru.md)

`corporate-setup` checks your HTTPS service and finds its root certificate in Python’s default TLS context. If your administrator allows this root to be used in a specific program, you can prepare a portable bundle. The command does not install certificates, change application or system settings, or start client programs.

## 1. Check your service

You need Python 3.13+ with access to both TLS chains. Use a separate terminal without `SSL_CERT_FILE` and `SSL_CERT_DIR`. Enter your HTTPS address without a path, parameters or credentials. Repeat the exact name in lowercase (ASCII or Punycode) or the IP address without square brackets or a port.

```sh
python -m proxy_workbench corporate-setup \
  --origin https://service.example:8443 \
  --confirm-owner service.example
```

Each run with these options authorizes a direct connection. The service sees the address you connect from and, if you use a domain name, the SNI. The command performs a TLS handshake without HTTP, a proxy or a client certificate. If direct connections are not allowed, use the [offline chain check (in Russian)](corporate-chain.md).

In preview mode, the command only prints JSON. When the result is `matched`, `verified_chain_sha256` contains the SHA-256 of each certificate in DER form, in order from the server certificate to the root. The last certificate must be in the local store, even if the server sent it. `root_not_after` shows when it expires, in UTC.

If you know the current fingerprint of the server certificate and got it from the service owner through an independent channel, add `--expected-leaf-sha256 "$SERVER_DER_SHA256"`. If the certificate differs, the command returns `unexpected_leaf`, shows the observed `leaf_sha256` and does not create a bundle. Ask your administrator for the reason. The certificate may have changed because it was renewed, because another node of the service responded or because the company inspects HTTPS traffic. The chain alone cannot prove that traffic is intercepted or that the root belongs to the company. Without a reference fingerprint, `leaf_matches_expected` is `null`.

## 2. Choose and confirm the root

Get your administrator’s permission to transfer this specific root to the chosen client. Check both hashes through an independent channel. Use 64 hexadecimal digits without colons. Copying the values from the report alone does not confirm where the CA came from.

| Report field | What to check | Option |
| --- | --- | --- |
| `anchor_sha256` | Fingerprint of the root certificate in DER form | `--root-sha256` |
| `root_pem_sha256` | SHA-256 of a single public root PEM with LF line breaks and a newline at the end | `--confirm-sha256` |

Enter the values you checked and a new absolute path inside an existing local folder. To repeat the check without writing anything, omit `--bundle-dir`. If you compare the server certificate with a reference fingerprint, repeat `--expected-leaf-sha256` here too.

```sh
python -m proxy_workbench corporate-setup \
  --origin https://service.example:8443 \
  --confirm-owner service.example \
  --root-sha256 "$ADMIN_ROOT_DER_SHA256" \
  --confirm-sha256 "$ADMIN_ROOT_PEM_SHA256" \
  --bundle-dir /local/task-ca
```

The command makes a new TLS connection and always verifies the name against the SAN, the validity dates and the full chain. Then `cryptography` independently builds a path from the server certificate through the intermediate CAs sent by the server to the only suitable self-signed root in the same TLS context. The two paths must match completely. If there are several matching roots, an intermediate CA is missing or the hashes do not match, nothing is exported.

When the result is `bundle_created`, `company-ca.pem` contains one public root. Save `ca_sha256` separately and check the file against it after the transfer. An existing folder is not replaced. Exit code 0 means success, 1 means the command refused and 2 means there is an error in the arguments.

## 3. Connect the chosen client and revoke access

Go to the bundle folder. For a one-off task in a POSIX shell, set only the variable you need before the command, for example `NODE_EXTRA_CA_CERTS="$PWD/company-ca.pem" node /local/task.js`. The paths in `session.env` are relative to the working folder of the process. The [examples for Python, Requests, pip, Node.js and Git (in Russian)](corporate-ca.md#один-запуск-клиента) show how to pass an absolute path. For [Docker and Compose (in Russian)](corporate-ca.md#docker-и-compose), review `Dockerfile.example` and `compose.example.yaml`. They mount the certificate for a single build step or a single service. Which registries Docker trusts does not change.

The chosen CA can also vouch for other addresses the program connects to. Limit its use to one task. Do not add the variables to a shared shell profile. To stop trusting the CA, close the process and its child processes, stop the affected containers, remove the reference to the environment file or the PEM mount, and start the client again without these settings. Stop using any copies of the bundle. A client that is already running may keep the CA in memory. Revoking the certificate with its issuer and changing company policy remain up to the administrator.

### Local check without system roots

In the project source tree, run `python -m unittest -v tests.base.test_corporate_setup150`. The test runs `python -m proxy_workbench corporate-setup` against a temporary HTTPS service on `127.0.0.1`. It gives the TLS context two test roots instead of the system store. It checks that one root is selected, that an ambiguous match is refused and that no bundle is written when the fingerprints do not match.

Three separate Python processes start with an empty store. Only the second one loads the root from a copy of the bundle, using the `SSL_CERT_FILE` path from `session.env`, and gets HTTP 200. The first and third reject the service certificate. This shows how long the setting stays in effect in a test client. How a specific application behaves depends on how it loads trusted CAs.

### Checking the standard OpenSSL store in a disposable Linux

The tested configuration is Linux ARM64, Python 3.14.11 and OpenSSL 3.5.10. Use only a separate virtual machine with no network adapter and no folders shared with the host. Bring up the `lo` interface. You need the project source with its dependencies and Python 3.13+ where `ssl.get_default_verify_paths().openssl_cafile` is `/etc/ssl/cert.pem`.

When this machine boots, mount an empty `tmpfs` file system at `/etc/ssl` with the source name `pwb-trust` and write access for the test user. The test checks these conditions before it creates a file. Run it from the project root as a regular user, without `SSL_CERT_FILE` and `SSL_CERT_DIR`.

```sh
PWB_DISPOSABLE_TRUST=1 python -m unittest -v tests.project.test_corporate_setup154
```

The test creates temporary certificates inside the machine. At first, the standard file contains only an unrelated root. The command and a separate Python HTTPS client reject the certificate of the service on `127.0.0.1`. Once the required root is added, the client gets HTTP 200. The command checks the whole chain, refuses to select the unrelated CA and exports only the confirmed root. The test then deletes the store file it created. Both connections are rejected again, although the bundle is still on disk. The `corporate-setup` command itself does not change the store.

### One bundle for several clients

For an end-to-end check, run `python -m unittest -v tests.base.test_corporate_clients152` from the project root with Python 3.13+. The test substitutes two temporary roots only when `corporate-setup` loads the roots. The temporary services listen only on `127.0.0.1`. The command checks a chain of three certificates and creates one bundle. The test moves the whole folder and checks that every file is unchanged after each client runs.

Python with the regular `http.client.HTTPSConnection`, curl, Git, Node.js, pip and Requests each get one value from `session.env` in a separate process with a temporary home folder (`session.env` lists five variables: `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`, `PIP_CERT`, `NODE_EXTRA_CA_CERTS` and `GIT_SSL_CAINFO`; both `http.client` and curl use `SSL_CERT_FILE`). On Windows, the test passes the `SSL_CERT_FILE` value to curl via `--cacert` with `CURL_SSL_BACKEND=openssl`, and runs Git with `-c http.sslBackend=openssl`. Git reads the list of references. pip requests versions from a test index with `--use-deprecated=legacy-certs` and does not download packages. Programs and modules that are not available are marked `skipped`.

| Launch conditions | Expected result |
| --- | --- |
| Before the variable is passed | The client rejects the certificate before sending any HTTP. |
| The variable is set for one process | The client gets the expected response from the service. |
| Another port and another certificate from the chosen CA | The request succeeds. Trust within the process also covers other addresses. |
| Another port and a certificate from the second CA | The client rejects the certificate before sending any HTTP. |
| A new process without the variable, with the bundle still on disk | The original service fails the TLS check again. |

If Compose is available, the test checks the output of `docker compose config` for the same bundle. For the Dockerfile, it checks the `RUN` step and the path to the temporary secret. The Python commands from both examples load the PEM locally. The test does not include a BuildKit build or running containers. It does not change certificate stores or confirm how clients behave on a specific company’s network.

### Checking containers in a disposable Linux

Check the PEM from the bundle folder with the commands in its `README.md`. Verify `ca_sha256` before you start. Keep the `--no-cache` flag in the `docker build` command. If the contents of the secret change, BuildKit may reuse the result of the previous step and skip loading the new PEM. The `--network=none` flag turns off the network for build steps. It does not restrict Docker’s requests to the registry for the base image.

For a separate test, prepare a disposable Linux machine with no network adapter and no folders shared with the host. It needs Python 3.13+ with the project dependencies, a local Docker Engine with BuildKit, Compose and the `python:3.12-slim` image downloaded in advance. Inside this machine, run the following command from the root of the source tree.

```sh
PWB_DISPOSABLE_BUILDKIT=1 python -m unittest -v tests.project.test_corporate_buildkit153
```

The test creates an image and a cache in the local Docker. Delete the disposable machine after the check. The tested configuration is Linux ARM64, Docker Engine 28.5.2 and Compose 2.40.3. To build `Dockerfile.example`, the test uses the client built into Compose with `COMPOSE_BAKE=false`. This version of Compose already marks this mode as deprecated. The test does not cover the separate Buildx plugin or the `docker build` command from the instructions.

The test creates a bundle through `corporate-setup` with two temporary roots and checks both examples. After the build, a container from the new image without the PEM mounted rejects the test certificate. The service from `compose.example.yaml` gets the file as read-only. When the test client runs in this service, a request to `127.0.0.1` returns HTTP 204. A new container without the PEM rejects the certificate again. If the PEM is missing or damaged, both the build and the service start fail. The test verifies that the bundle files and the original Docker client settings are unchanged.

## If the check stops

| Code | What to do |
| --- | --- |
| `system_roots_overridden` | Run the command in a clean environment that does not override the CA paths. |
| `unsupported_verification` | Check the Python version, its support for the chain methods and the certificate algorithms. |
| `hostname_mismatch`, `tls_certificate_rejected` | With your administrator, check the name, the validity dates, that the chain is complete and that Python can find the root. |
| `ambiguous_ca_match`, `tls_chain_inconsistent` | Ask your administrator for an unambiguous chain. |
| `root_fingerprint_mismatch`, `pem_pin_mismatch` | Run the preview again and check both values again through an independent channel. |
| `bundle_exists`, `local_bundle_required` | Enter a new absolute local path without links or `..`. |

Coverage depends on the Python build and its default OpenSSL. Roots that your browser or the system keychain can see may be missing from this context. External policies of the store are not carried over to the PEM. Revocation is not checked through OCSP or CRL. See [details of the check and other codes (in Russian)](corporate-chain.md) and [the mode with a PEM issued by your administrator (in Russian)](corporate-ca.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
