# Trust one corporate CA for one personal HTTPS service

Use this option only for an HTTPS service you own or have permission to
check. The default is off. An approved root can certify the selected
service name, including a replacement leaf certificate. Obtain the public
root and its SHA-256 through independent trusted channels. Keep private
keys and credentials out of the PEM file and command line.

Desktop and the CLI share one approval per Workbench data directory.
Managing trust does not contact the service, run a proxy check or change
operating-system trust. Only a manual check in **My proxies** can use
this extra trust.

## Desktop

1. In **Sources → Corporate CA for one service**, choose **Review trust**.
   The panel shows the current approval, both SHA-256 values and the
   validity interval in UTC. For CLI approvals, compare the site digest
   with `origin_sha256` from the preview command below. The CLI keeps
   only a digest of the origin.
2. Enter the HTTPS origin, for example `https://service.example:8443`.
   Select a local file containing exactly one public, self-signed CA in
   PEM format, at most 16 KiB. Omit comments, extra blocks and private
   keys. Choose **Preview certificate**. The browser checks the file
   format before sending the public certificate to the local app.
   Preview does not save an approval.
3. Confirm the site and whole-file SHA-256 with the administrator over
   an independent trusted channel. Re-enter the exact canonical origin
   shown, including any nonstandard port. Enter the 64 hexadecimal digits
   of the approved **PEM file** digest. The DER fingerprint is separate.
   Confirm your authority and choose **Approve for this site**. If an
   approval already exists, compare both records and explicitly confirm
   **Replace existing approval**. This changes the single approval in
   one operation, including when you change sites.
4. Choose **Go to My proxies** and start a manual check as described
   below. To remove the extra trust, choose **Revoke approval** and
   confirm the displayed site or site digest and file digest.

Each preview is usable once for two minutes. A new preview replaces the
previous one. Cancellation, restart or a change to the current approval
requires a new review. After a timeout, refresh before trying again.
Refresh also shows changes made through the CLI.

Desktop stores a **copy** of the public certificate and the canonical
HTTPS origin in the private approval record. The selected filename and
path stay in the browser. Editing or deleting the selected file later has
no effect on that copy. To rotate or withdraw it, replace or revoke the
approval. The CLI can show the status of an imported copy or revoke it.

## CLI review and enable

Use an existing Workbench data directory under your control and an
absolute local PEM path. Substitute your own approved origin. Specify a
nonstandard port explicitly. The origin may have a trailing slash but no
user information, path, query or fragment.

```sh
python -m proxy_workbench personal-ca preview \
  --origin https://service.example:8443 --pem /local/company-root.pem
```

Compare `pem_sha256` with the independently approved SHA-256 of the entire
PEM file, including its line endings. `ca_sha256` is the fingerprint of
the certificate's DER encoding. `origin_sha256` identifies the canonical
HTTPS host and port. The preview also shows the certificate validity
interval. For a separate local subject and issuer inspection, see
[Corporate CA](corporate-ca.md). Stop if the certificate, identity or
fingerprint differs from the administrator's information.

Supply the independently verified whole-file digest as `PEM_SHA256`.

```sh
python -m proxy_workbench personal-ca enable \
  --data ./workbench-data --origin https://service.example:8443 \
  --pem /local/company-root.pem --confirm-sha256 "$PEM_SHA256" --confirm-owner
python -m proxy_workbench personal-ca status --data ./workbench-data
```

The PEM must contain exactly one currently valid self-signed signing CA.
The loader rejects private keys, leaf certificates, incomplete chains,
extra certificates, symbolic links and explicit network paths. It requires
the optional X.509 dependency. CLI enable creates the approval file
exclusively. Revoke the existing approval before using CLI enable again.

## Check personal accesses

Open Workbench with the **same data directory**. In **Sources → My
proxies**, select the personal accesses to check. Enter a health URL for
the approved origin, for example `https://service.example:8443/health`.
Choose a successful 2xx status or keep the default success range. Leave
exit address lookup off. Start the selected check explicitly.

The approval covers paths on that origin. Each client is restricted to
the exact URL of its single GET. A different host, subdomain, scheme or
port keeps ordinary TLS policy. Queries, target credentials, custom
target headers and redirect success rules are excluded for scoped
requests. Redirects are never followed. The destination client checks
the server name against the certificate SAN and verifies the chain with
TLS 1.2 or newer. The additional root is loaded alongside the normal trust
roots. This is a CA approval, not a pin to one server leaf.

The personal proxy can still require authentication. The normal private
transport handles that authentication separately. HTTPS to the proxy
itself retains the original TLS context. The approval is never loaded into
the shared context or used by public discovery, scheduling, provider trials,
exit address lookups, gateway relays or third-party programs. No TLS
interception or certificate installation is involved.

## Replacement and revocation

```sh
python -m proxy_workbench personal-ca revoke --data ./workbench-data --confirm
```

Revocation also works if the PEM has disappeared or changed. A subsequent
manual check uses ordinary trust. If the root was already present in the
system or normal Python trust store, removing this local approval does
not remove that independently established trust.

The private `personal-ca-approval.json` in the data directory records the
two fingerprints, the origin digest and an approval revision. CLI approval
stores the PEM path instead of importing the certificate.
Protect the data directory and PEM from untrusted writers. These checks do
not protect against someone who can replace the owner's approval record.
Changing the approved CLI file or the stored Desktop copy, even just the
formatting, invalidates the corresponding approval.
The application will not silently accept the new file or retry a matching
request under a different trust policy. Review and approve it anew.

The worker checks the approval before dispatch and again before retaining
the result. Revocation cannot recall a request already sent. Stop a running
check before planned changes. The per-site history and resume identity
include the approval revision, origin and fingerprints. Re-enabling creates
a new revision, even for the same certificate. If an interrupted check
cannot resume after a change, select the accesses and start a fresh check.
Existing ordinary profile records keep their prior identity.

Each management command prints a JSON result. Exit code 0 indicates
success. A refusal returns 2 with a fixed code. `already_enabled` requires
explicit revocation. For `pem_pin_mismatch` or `ca_changed`, obtain an
independent fingerprint again. For `unsafe_storage` or `invalid_approval`,
have the owner review file permissions and integrity before proceeding.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
