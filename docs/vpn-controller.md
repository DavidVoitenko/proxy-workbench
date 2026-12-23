# Core controller client

`proxy_workbench.vpn.controller` is a narrow client of the HTTP controller of
the pinned external core (mihomo). It is meant for the isolated test stand and
the local pool supervisor. It does not start the core, change a route,
enable TUN or touch system settings.

## What it can do

| Call | Requests | Result |
| --- | --- | --- |
| `verify()` | `GET /version` without a token (must be `401`), then with the token | `None` or `ControllerError` |
| `provider_ids()` | `verify()` + `GET /providers/proxies/Approved` | sorted tuple of `Exit.id` |
| `counters()` | `verify()` + `GET /connections` | `Counters(upload_total, download_total, connections)` |
| `connections()` | `verify()` + `GET /connections` | Private tuple of `LiveConnection` objects |
| `close_connection(row, confirm=True)` | Verify and re-read, `DELETE /connections/{id}`, verify and re-read | `None` on confirmed disappearance |
| `replace(exits)` | `verify()`, `GET`, file swap, `PUT /providers/proxies/Approved`, `GET` | `UpdateStatus.APPLIED` or `ROLLED_BACK` |

Nothing else is exposed. The client never selects a proxy in a group, never
reloads the configuration and never reacts to site failures. The pool changes
when the caller requests a replacement, including when a running
`PoolSupervisor` narrows the owner's existing approval.

The opt-in `packaging/vpn_core_lab.py --relay-test` fixture holds two
authenticated transfers open in the pinned macOS core. It selects a row
from the actual controller, closes that row and requires one surviving
transfer to deliver its entire response. Only non-forwarding loopback
responders are available to the isolated process. TUN remains off.

## Test automatic pool updates on macOS

Use the local archive matching this checkout's manifest and your Mac's
architecture. For example, on Apple Silicon run

```sh
python packaging/vpn_core_lab.py --archive ./mihomo-darwin-arm64-v1.19.35.gz --pool-watch
```

This opt-in mode runs the pinned core in a disposable private directory
under `sandbox-exec`. The core can connect only to three temporary loopback
responders. Two answer with synthetic data. The third detects a direct
request. None forwards traffic. TUN and the core DNS server stay off.
Choose one mode per run. Use `--pool-watch` for expiry, `--pool-failure`
for a refused TCP connection, or `--relay-test` for selective closure.

The lab approves two synthetic entries and starts a response through
the first one. It advances the test clock for saved observations until the
other entry expires. The supervisor must discover this on its timer and
update the running provider without a manual refresh or notification.
The controller then has to report just the surviving ID. Both a new request
and the original transfer must complete through that responder.

Finally, while another response is open, the lab advances the same test
clock to the last expiry and signals `changed()`. The supervisor must revoke
the approval and stop the process, cutting off that response. A successful
report includes `approved_counts: [2, 1, 0]`, `automatic_updates: 1`,
`stopped_streams: 1`, `direct_requests: 0` and `child_stopped: true`.
The last zero counts approvals after shutdown. The provider is never
reloaded with an empty list. This verifies expiry and local HTTP delivery.
It does not measure internet availability or change the system clock.

### Loss of the selected exit

```sh
python packaging/vpn_core_lab.py --archive ./mihomo-darwin-arm64-v1.19.35.gz --pool-failure
```

The same sandbox first delivers a request through the selected responder.
The lab then closes that responder's listening socket and asks the personal
desk to check only that access once. The normal resolver excludes private
addresses, so the lab temporarily supplies a resolver that accepts only
the exact loopback endpoint it just closed. The TCP connection, HTTPX
transport, classification and history write are real. No target site is
contacted. The lab requires a saved `proxy_error` for this check.

The supervisor must remove the failed exit on its timer. The controller
must report only the previously approved survivor before the lab sends
one new request. Both responders must have delivered exactly one complete
response each. The lab does not replay a failed request, add a new exit,
or treat an HTTP rejection by a website as evidence of a failed TCP dial.
Closing the supervisor stops the core and revokes approval.

The failure report times start immediately before the private check.
`check_ms` ends at completion of that check. `update_confirmed_ms` includes
a successful re-read of the provider. `next_delivery_ms` includes a fresh
request through the surviving exit. These measurements do not include
the time until the next scheduled check.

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

## Inspect and close one connection

Keep the tuple returned by `controller.connections()` in the local view. Associate
each displayed line with its original row object, even when sorting the view.
After the user explicitly confirms that line, call
`controller.close_connection(selected_row, confirm=True)`. Refresh the view after
the attempt. The client accepts no index, caller-supplied ID, path or bulk action.

The [pinned tracker](https://github.com/MetaCubeX/mihomo/blob/v1.19.35/tunnel/statistic/tracker.go)
supplies the byte counts, start time, ID and routing context. The client exposes
`network`, `upload` and `download` on each row. Local display fields are
`application` (a short process name), `domain` (an ASCII hostname), `rule`
(a recognized rule type) and `exit_id` (from an `exit-<id>` adapter).
Unknown or unsafe labels appear as `None`. Paths, inbound users, IP addresses,
rule payloads, raw proxy chains and controller IDs are excluded.
Use only `row.public()` for an event or saved report. It contains the operation,
success flag, transport and byte counts. Never serialize the private row.
The controller releases its selection when the view drops the rows.

Each snapshot accepts at most 4,096 rows within the 16 MiB response limit.
Only the latest snapshot on this controller can authorize a close for 30 seconds.
Refreshing, starting a provider update or attempting a confirmed close of a
valid selection invalidates the snapshot. Copies and rows from another
controller fail with `stale_connection`. A missing explicit confirmation
returns `confirmation_required`.

The client checks the selected canonical UUIDv4 and a digest of the original
start time and context again before sending a single DELETE. Changing byte
totals and row order are allowed. The
[pinned HTTP handler](https://github.com/MetaCubeX/mihomo/blob/v1.19.35/hub/route/connections.go#L69-L75)
can return 204 even when the ID has gone away. The final read must show that
only the selected ID disappeared. If another connection also ended, or the
selected one remains, the client reports `close_unconfirmed`. A failed read
can also leave the result uncertain. The client never retries a close.
The checks cannot distinguish a natural disconnect during the request from
one caused by the command.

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
`rollback_failed`, `confirmation_required`, `stale_connection`,
`close_unconfirmed`, and pool codes from `vpn_core` (`invalid_pool`,
`unapproved_exit`, `duplicate_exit`, `invalid_exit`).

Errors, `repr` and `public()` never contain the token, response bodies, core
messages, paths, hosts or credentials. `counters()` keeps only the totals and
the number of connections. Hosts, rules and chains are discarded.

## Tests

`tests/vpn/test_vpn_controller.py` and `tests/vpn/test_vpn_live_connections.py` run synthetic controllers on `127.0.0.1`
under `tests.support.offline_guard.offline_network()` with environment proxies set to
an unused port. No real core, exit or external address is used.

To include both pinned-core tests in the local unittest run, set
`PROXY_WORKBENCH_TEST_CORE_ARCHIVE` to the same archive path and run
`python -m unittest tests.proxies.own.test_pool_watch_lab134`. With the variable
unset, this suite tests safeguards, cleanup and a local TCP refusal without starting a core.
