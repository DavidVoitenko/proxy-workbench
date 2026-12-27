# Checking VPN evidence by OS
[Русский](vpn-platform-evidence.ru.md)

The command checks the raw measurements from your own tests against the baseline conditions in the "How to check for leaks" section. It shows the closed conditions and the concrete gaps separately for Windows, macOS, and Linux. The command works offline: it reads one local JSON file, opens no network connections, runs no commands or core, and changes no system settings.

```sh
python -m proxy_workbench.vpn_platform_evidence --file evidence.json [--json] \
  [--max-age-days N] [--expect-revision REV] [--expect-core VER]
```

| Flag | Meaning |
| --- | --- |
| `--file PATH` | Required. A local regular `.json` file no larger than 1 MiB. Symbolic links, URLs, and network paths (`//`, `\\`) are rejected. |
| `--json` | Print the report as JSON instead of text. |
| `--max-age-days N` | Runs older than N days are stale (`stale`); 1–365 is allowed, default 30. |
| `--expect-revision REV`, `--expect-core VER` | The app revision and core version the evidence must belong to. On a mismatch, no condition is closed. |

API: `evaluate(document, *, now=None, max_age_days=30, expect_revision=None, expect_core=None)`, `evaluate_json(raw, **options)`, `read_document(path)`, `render(report)`, the `_parser()` factory, and `main(argv=None)`.

## It permits nothing

The report always contains `can_enable_tunnel: false` and `protection_confirmed: false`. Even `baseline_closed` only means that the submitted numbers and addresses match the test conditions. Turning on the VPN and confirming leak protection remain outside this command. The authenticity of the snapshots can only be checked from a trusted source.

## Format v1

All data is embedded in the document. The format has no references to other files. Extra fields, duplicate keys, address ranges, or samples like `"passed": true` or `"status": "passed"` make the document invalid.

```json
{
  "format": "proxy-workbench.vpn-platform-evidence",
  "version": 1,
  "subject": {"app_revision": "a1b2c3d4e5f6", "core_version": "1.19.17"},
  "runs": [
    {
      "id": "linux-kill-1",
      "os": "linux",
      "os_release": "6.8.0-51",
      "scenario": "kill_switch",
      "phase": "core_failure",
      "app_revision": "a1b2c3d4e5f6",
      "core_version": "1.19.17",
      "collected_at": "2026-12-14T10:00:00Z",
      "source": "own_test",
      "status": "measured",
      "supersedes": [],
      "evidence": {"core_terminated": "observed", "duration_seconds": 30, "requests_attempted": 20,
        "requests_succeeded": 0, "packets_total": 0, "packets_outside_exit": 0}
    }
  ]
}
```

A document may contain up to 96 runs. The `id` field consists of 1–32 characters from `[a-z0-9-]`. The `os` field accepts `windows`, `macos`, or `linux`. The revision is given as 7–40 hexadecimal digits, the core version as `X.Y.Z` with an optional `v` prefix and suffix. The time is given in UTC as `YYYY-MM-DDTHH:MM:SSZ`; a time in the future, allowing 5 minutes, is rejected. The `evidence` field is required only when `status: "measured"`.

| `scenario` | `phase` | Closes condition | `evidence` |
| --- | --- | --- | --- |
| `leak_channels` | `connected` | `egress_ip` (IPv4, IPv6, WebRTC), `dns` | A v1 document from [vpn-leaks.md](../vpn/vpn-leaks.md) |
| `physical_capture` | `connected` | `physical_capture` | `interface: "physical"`, `duration_seconds`, `packets_total`, `packets_outside_exit` |
| `datagrams` | `connected` | `datagrams` (IPv6, QUIC, other UDP) | `duration_seconds`, `packets_total`, `ipv6_outside`, `quic_outside`, `udp_other_outside`, `ipv6_probe`: `rejected`/`connected`/`unknown` |
| `kill_switch` | `core_failure` | `kill_switch` | `core_terminated`: `observed`/`unknown`, `duration_seconds`, `requests_attempted`, `requests_succeeded`, `packets_total`, `packets_outside_exit` |
| `route_conflicts` | `preflight` | `route_conflicts` | A v1 envelope from [vpn-conflicts.md](../vpn/vpn-conflicts.md), its `os` matches the run |
| `sleep_wake`, `network_change` | `transition` | the same-named one | `transitions`, `recovered`, `duration_seconds`, `packets_total`, `packets_outside_exit` |

Baseline conditions: `egress_ip`, `dns`, `physical_capture`, `datagrams`, `kill_switch`. The stage conditions `route_conflicts`, `sleep_wake`, and `network_change` are shown in the same table with the `stage` group. Gaps in them do not affect the `baseline_closed` result, and signs of failure in them are not counted.

## How runs are interpreted

- **Errors, absence, and training data.** `status: "error"` gives `run_error`, `"not_run"` gives `not_run`, a run that is not in the document gives `missing`. `source: "synthetic"`, and also leak observations only from documentation address ranges, do not close conditions. A format violation leads to `invalid_input` with a code, reason, and run number.
- **Binding.** A run of a different revision or core version gives `other_revision`, a run older than `--max-age-days` gives `stale`. The phase must match the scenario.
- **Replacement.** In `supersedes`, only earlier runs of the same OS and scenario that this run replaces are listed. Replaced runs are not counted. A reference to an unknown, newer, or someone else's run is invalid.
- **Contradiction.** If active runs of one condition show different outcomes, the condition gets `conflicting_runs`. One and the same leak snapshot or routes in several runs or on different OSes gives `reused_evidence`. Closed OS conditions, in evidence mixed between different `os_release` values, get `mixed_os_release`.
- **Incomplete coverage.** An empty capture, an unknown IPv6 probe outcome, unconfirmed core termination, an incomplete leak channel, and unfinished route analysis leave the condition open (`gap`).

## Report

| Exit code | `verdict` | Meaning |
| --- | --- | --- |
| 0 | `baseline_closed` | All baseline conditions are closed on the three OSes. |
| 1 | `failure_signal` | At least one counted run showed a leak or failure, including on contradiction. |
| 2 | `gaps` | Unclosed conditions remain; their list is in `gaps`. |
| 3 | `invalid_input` | An error in the format, file, or arguments; the code is in `reason`. |

`platforms[os][condition]` contains `state` (`closed`, `failed`, `conflicting`, `gap`, `missing`), `reason`, `group`, and the counters `eligible_runs`, `excluded_runs`, `failed_runs`. The `baseline` section shows the number of closed baseline conditions for each OS. `gaps` lists all unclosed cells, first the baseline ones, and `expectation` takes the values `not_supplied`, `matched`, or `mismatched`. The report contains only fixed codes, counters, and run numbers. It contains no addresses, identifiers, revisions, interface names, paths, or the contents of the document.
