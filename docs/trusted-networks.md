# Trusted networks, sleep and Wi-Fi login pages

`proxy_workbench.trusted_networks` decides whether the supervisor may enable
an **already approved** local profile on the current network, and whether it
may turn the VPN off. It answers only. It never applies a setting, changes a
route, starts a core, approves a profile or opens a socket. Each answer has
`"applied": false`.

The module does not read SSIDs, BSSIDs, MAC addresses or routes from the
operating system. The caller supplies every network snapshot explicitly, as
a file, a JSON line or a synthetic event.

## Snapshots

```json
{"type": "snapshot", "seq": 41, "observed_at": 1800000000.0,
 "medium": "wifi", "name": "<SSID>", "anchors": ["<BSSID or gateway MAC>"],
 "captive": "no", "online": true}
```

| Field | Values |
| --- | --- |
| `type` | `snapshot` for operator data, `sample` for training or demonstration data |
| `seq` | Increases strictly for each observer. Restart the tracker when the observer restarts. |
| `observed_at` | Wall-clock seconds. Must be no more than 30 s old and no more than 5 s in the future. |
| `medium` | `wifi`, `ethernet`, `cellular`, `none`, `unknown` |
| `anchors` | Up to 8 unicast MAC addresses (`:` or `-`). These are the BSSID for Wi-Fi or the gateway MAC for Ethernet. |
| `captive` | `no`, `yes`, `unknown` |
| `online` | `true`, `false`, `null` |

Snapshots carry data only. Any control key (`command`, `action`, `trust`,
`enable`, `disable`, `approve`, `approved`, `apply`, `policy`, `profile`,
`label`, `vpn`, `confirm`) rejects the record with `data_cannot_command` and
places the tracker in `hold`. Unknown keys are rejected as well.

## Decisions

| Network | State | `vpn` | `may_enable` | `may_disable` |
| --- | --- | --- | --- | --- |
| Name **and** an anchor match a rule | `trusted` | `optional` or `blocked_only` | approved profile, or the rule's pinned profile | `optional` only |
| Unknown Wi-Fi/Ethernet, or only the name matches (`name_only_match`) | `protect` | `required` | approved profile | denied `untrusted_network` |
| Cellular | `protect` | `required` | approved profile | denied |
| Wi-Fi login page (`captive: yes`) | `paused` for 5 min, not extended by repeats | `unchanged` | denied `captive_portal` | denied |
| `captive: unknown`, offline, unknown medium, invalid data | `hold` | `unchanged` | denied | denied |

`hold` is the safe state. A new tracker starts in it (`no_snapshot`). It
returns after these events:

- **Sleep.** `note_sleep()` and `note_wake()` handle native signals. A wall
  clock that jumps at least 90 s ahead of the monotonic clock, the same gap as
  the desktop observer, counts as a wake (`woke_from_sleep`). Snapshots
  observed before the wake are ignored. After an explicit sleep signal,
  observations are ignored until an explicit wake signal arrives.
- **Clock rollback.** A wall clock that moves back by more than 2 s produces
  `clock_rollback`. Deliveries from the old timeline then appear
  future-dated and produce `clock_skew`.
- **Expiry.** A classification expires after 300 s (`state_expired`), and a
  login-page pause expires as `pause_expired`. Send a fresh snapshot.

Stale events change nothing (`stale_event`). This covers a repeated or lower
`seq`, an observation older than the last one or than 30 s, and anything
queued before a wake. For example, a delayed "home" snapshot that arrives
after the move to a café cannot permit turning the VPN off.

## Policy file

Names and anchors are stored only as HMAC-SHA256 digests with a random
per-file salt. An SSID can be guessed, so keep the file private. The CLI
writes it atomically with mode `0600`. A rule has a `label` (which must not
contain the network name), `medium` (`wifi` or `ethernet`), the digests,
`vpn` (`optional` or `blocked_only`) and an optional pinned `profile`.

Trust never expands automatically:

- A rule matches only if the name and at least one anchor match.
- A known name with a new access point is untrusted, and `with_network`
  refuses it with `name_already_trusted`. Forget the rule and add it again
  deliberately.
- Rules can be created only from settled operator snapshots that have an
  anchor and are online, not captive and not of the `sample` type.

Decisions, the status and the journal contain only codes, the operator label
and a `ref`. The `ref` is an HMAC with a key that exists only in the current
process. It correlates events within one tracker and changes for every
tracker.

## Supervisor interface

```python
from proxy_workbench import trusted_networks as tn

policy = tn.TrustPolicy.loads(policy_bytes)
tracker = tn.NetworkTracker(policy)            # one per observer
tracker.observe(snapshot_dict_or_json)         # on every network change
tracker.note_sleep(); tracker.note_wake()      # optional native signals
if tracker.may_enable(profile_id, approved=approved_ids):
    ...  # the supervisor's own, separately revalidated enable path
if not tracker.may_disable():
    ...  # keep the VPN on
```

`approved` is the set of profile IDs the owner has already approved. The
tracker only checks membership. Every failure is a `VpnError` with a fixed
code, and the tracker is thread-safe.

## Offline CLI

```sh
python -m proxy_workbench.trusted_networks init  --policy trusted.json
python -m proxy_workbench.trusted_networks trust --policy trusted.json --snapshot home.json \
    --label home [--vpn blocked_only] [--profile ID] --confirm-change
python -m proxy_workbench.trusted_networks show  --policy trusted.json
python -m proxy_workbench.trusted_networks check --policy trusted.json --snapshot now.json \
    --profile ID --approved ID
python -m proxy_workbench.trusted_networks forget --policy trusted.json --label home --confirm-change
python -m proxy_workbench.trusted_networks interactive --policy trusted.json [--mode operator] --approved ID
```

`check` fills in an omitted `seq` and `observed_at` with the current time.
This states that the file describes the network now. Its mode comes from the
snapshot `type`.

`interactive` reads one command per line and prints one JSON line with
`input` (`data` or `command`), `mode`, `outcome` and `reason`. Data enters
only through `event <json>`. A bare JSON line is rejected with
`data_requires_event`. Policy changes (`trust`, `forget`, `approve`) are not
available there. The commands are `enable <profile>`, `disable`, `sleep`,
`wake`, `status`, `journal`, `help` and `quit`.

The default `sample` mode accepts only `type: sample` events and uses a
virtual clock that starts at 0. `advance <s>` moves both clocks. `jump <s>`
moves only the wall clock: a positive value simulates sleep and a negative
value a rollback. In sample mode every request is denied with `sample_mode`,
and `would` shows the operator-mode outcome. Operator mode uses the real
clocks, accepts only `type: snapshot` and rejects `advance` and `jump`.

Exit codes: 0 means the command ran, so read the JSON for the decision. 2
means invalid arguments. 3 means an invalid, unreadable or refused input.
