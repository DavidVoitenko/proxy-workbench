# Core controller client

`proxy_workbench.vpn_controller` is a narrow client of the HTTP controller of
the pinned external core (mihomo). It is meant for the isolated test stand and
the future supervisor. It does not start the core, change a route, enable TUN
or touch system settings.

## What it can do

| Call | Requests | Result |
| --- | --- | --- |
| `verify()` | `GET /version` without a token (must be `401`), then with the token | `None` or `ControllerError` |
| `provider_ids()` | `verify()` + `GET /providers/proxies/Approved` | sorted tuple of `Exit.id` |
| `counters()` | `verify()` + `GET /connections` | `Counters(upload_total, download_total, connections)` |
| `replace(exits)` | `verify()`, `GET`, file swap, `PUT /providers/proxies/Approved`, `GET` | `UpdateStatus.APPLIED` or `ROLLED_BACK` |

Nothing else is exposed. The client never selects a proxy in a group, never
reloads the configuration and never reacts to site failures. The pool changes
only when the owner's application explicitly calls `replace`. The exit
location and IP address never change automatically.

## Integration

```python
from proxy_workbench.vpn_controller import Controller, ControllerError

controller = Controller(bindings, provider_dir, confirm_owner, expected_version=pin.version)
try:
    status = controller.replace(approved_pool)
except ControllerError as error:
    event = error.public()      # {'operation': 'core_controller', 'ok': False, 'code': ...}
```

- `bindings` is the `vpn_core.Bindings` object of the running session. The
  client always connects to `127.0.0.1:bindings.control_port` and sends
  `Authorization: Bearer <bindings.secret>`. There is no host, URL or proxy
  parameter. `http.client` is used directly, so environment proxies are
  ignored and redirects are refused (`redirect_refused`).
- `provider_dir` is a directory created by the supervisor inside
  `tempfile.gettempdir()`: a real directory (not a symlink), mode `0700`,
  owned by the current user. The core configuration declares
  `proxy-providers: {Approved: {type: file, path: <provider_dir>/approved.json}}`
  with no download URL or refresh interval. The file must already contain the
  provider the core was started with (`vpn_core.render_provider`).
- `confirm_owner(peer)` is called on every connected socket before any byte
  is sent, including the anonymous probe. `peer.local_port` and
  `peer.remote_port` describe the connection. The callback must prove that the
  listening socket belongs to the core process this supervisor started (for
  example PID from the OS socket table), not only that the port accepts TCP.
  Only the value `True` is accepted. Exceptions count as a refusal (`not_owned`).
- `expected_version` accepts `1.19.35` or `v1.19.35`. The answer of
  `GET /version` must match exactly after removing an optional `v`.

## Provider update

1. Render the new pool with `vpn_core.render_provider`. Only exits with
   `Source.OWNER_APPROVED` are accepted, as in the core preflight.
2. Read the current private file (regular, one link, owned by the user,
   no group or other access) and check that the core reports exactly the same
   IDs. Otherwise `state_mismatch`, and nothing is changed.
3. Write a sibling `0600` file, `fsync`, rename it over `approved.json`,
   `fsync` the directory. All file operations use the directory descriptor.
4. `PUT /providers/proxies/Approved` without a body must return `204`.
5. `GET` the provider again. The names must be exactly `exit-<id>` for the new
   pool: no extra, missing or duplicate entries.
6. On any failure in 4–5, the previous bytes are written back the same way,
   reloaded with `PUT` and verified with `GET` → `UpdateStatus.ROLLED_BACK`.
   If that verification also fails, `ControllerError('rollback_failed')` is
   raised. The supervisor must then stop the core while the kill switch keeps
   traffic blocked.

## Error codes

`invalid_bindings`, `owner_check_required`, `invalid_version_pin`,
`invalid_timeout`, `untrusted_directory`, `not_owned`, `unavailable`,
`timeout`, `response_too_large`, `auth_not_enforced`, `auth_rejected`,
`redirect_refused`, `unexpected_status`, `unexpected_response`,
`wrong_version`, `unexpected_provider`, `provider_file_invalid`,
`provider_write_failed`, `state_mismatch`, `provider_mismatch`,
`rollback_failed`, and pool codes from `vpn_core` (`invalid_pool`,
`unapproved_exit`, `duplicate_exit`, `invalid_exit`).

Errors, `repr` and `public()` never contain the token, response bodies, core
messages, paths, hosts or credentials. `counters()` keeps only the totals and
the number of connections. Hosts, rules and chains are discarded.

## Tests

`tests/test_vpn_controller.py` runs a synthetic controller on `127.0.0.1`
under `tests.offline_guard.offline_network()` with environment proxies set to
an unused port. No real core, exit or external address is used.
