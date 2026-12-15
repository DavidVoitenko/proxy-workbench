# Export approved exits to a personal device

This local Python module prepares a private sing-box JSON fragment, Clash profile or
a list of personal proxy URIs in UTF-8 or Base64. It writes no files and starts no process, listener or
subscription. The target device needs its own client configuration.

## Approval and integration

Use the [personal exit contract](vpn-foundation.md). Resolve the selected
personal accesses again for each export. The calling adapter must check
ownership, the current access revision and eligibility before handing over
the pool. A previous successful check, an imported link and a stored password
do not grant approval. Discard resolved exits after use.

The module accepts a list or tuple of 1–1,000 distinct `Exit` objects with
`Trust.OWN`. One missing approval, raw URI, duplicate exit ID or invalid
member rejects the entire selection. An empty list produces no file.

```python
from proxy_workbench import vpn_devices
from proxy_workbench.vpn_exits import VpnError

# exits is the current selection returned by the trusted personal adapter.
try:
    report = vpn_devices.compatibility(exits, version=client_version)
    config = vpn_devices.render_sing_box(exits, version=client_version)
    links = vpn_devices.render_links(exits)
except VpnError as error:
    report = {"code": error.code}
```

Only the report and fixed error codes belong in status messages. Both
renderers return `vpn_core.PrivateConfig`. Its `to_bytes()` contains private
addresses even with credentials omitted. Pass the bytes directly to the
owner's private destination. Never log the payload or serialize the object
as a status response.

Both formats omit usernames and passwords by default. If
`credentials_required` is true, the owner must supply them on the receiving
device or explicitly opt in and confirm the plaintext export. Pass the two
separate boolean decisions as `include_credentials` and `confirm` to the
chosen renderer. Only two true values include credentials. Percent encoding
in a URI is reversible. Protect a file containing these bytes like a password.

## Additional device formats

`render_clash` produces JSON compatible with YAML. The document has a manual selector, local-only access, an explicit UDP refusal and no external controller or listener. A sandboxed external core accepted four synthetic variants on macOS. This tests syntax only.

`render_base64` encodes the output of `render_links`. It protects no secrets. The same two credential confirmations apply to all four formats. A file without credentials cannot authenticate by itself if the provider requires a password.

## Formats and compatibility

| Personal input | URI scheme | sing-box outbound |
| --- | --- | --- |
| HTTP | `http` | `http` |
| HTTPS | `https` | `http` with TLS enabled, server name set and certificate verification required |
| SOCKS5 | `socks5` | `socks`, version `5` |
| SOCKS5H | `socks5h` | `socks`, version `5` |

URIs retain the original scheme and bracket IPv6 addresses. Each line
represents one access in exit ID order. Distinct logins at the same endpoint
can produce identical lines when credentials are omitted. The sing-box
fragment uses a manual `Personal` selector with the first sorted exit as
default. Its final route selects that group. A rule rejects UDP. There is
no direct outbound, automatic test URL, inbound or DNS configuration.

`sing_box_structure` reports the local `exportsvc` version and routing checks.
With no version supplied, the check uses the project's minimum rule-action
schema. A supplied version must pass the existing version gate and support
rule actions. An incompatible target stops JSON export. The URI list remains
independent of sing-box.

An `ok` structure result provides no evidence about installation or traffic.
Client import, DNS handling, UDP and IPv6 forwarding remain `unknown`.
In particular the JSON version field alone cannot guarantee remote DNS for
SOCKS5H. No client binary or device was exercised in these offline tests.
