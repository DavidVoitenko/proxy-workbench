# Checking VPN evidence by OS

[Русский](vpn-platform-evidence.ru.md)

This command compares raw measurements from your own tests against the baseline conditions in “How to check for leaks”. It shows which conditions are met and where gaps remain for Windows, macOS and Linux separately. It works offline and reads a single local JSON file. It makes no network connections, runs no commands, does not start the VPN core and leaves system settings unchanged.

```sh
python -m proxy_workbench.vpn_platform_evidence --file evidence.json [--json] \
    [--max-age-days N] [--expect-revision REV] [--expect-core VER]
```

| Flag | Meaning |
| --- | --- |
| `--file PATH` | Required. A local regular `.json` file no larger than 1 MiB. Symbolic links, URLs, and network paths (`//`, `\\`) are rejected. |
| `--json` | Print the report as JSON instead of text. |
| `--max-age-days N` | Runs older than N days are marked `stale`. Use a value from 1 to 365. The default is 30. |
| `--expect-revision REV`, `--expect-core VER` | The expected app revision and VPN core version. A mismatch leaves all conditions open. |

The Python API includes `evaluate(document, *, now=None, max_age_days=30, expect_revision=None, expect_core=None)`, `evaluate_json(raw, **options)`, `read_document(path)`, `render(report)`, the `_parser()` factory and `main(argv=None)`.

## What the report can tell you

The report always contains `can_enable_tunnel: false` and `protection_confirmed: false`. Even `baseline_closed` means only that the supplied numbers and addresses meet the test conditions. The command cannot enable the VPN, confirm protection or verify the authenticity of the snapshots. Use raw data from a trusted source.

## Format v1

Include all data in the document. The format does not support references to other files. Extra fields, duplicate keys and self-assessments such as `"passed": true` or `"status": "passed"` make the document invalid.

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

A document can contain up to 96 runs. The `id` field must contain 1–32 characters from `[a-z0-9-]`. The `os` field accepts `windows`, `macos` or `linux`. Use 7–40 hexadecimal digits for the app revision and `X.Y.Z` for the core version, with an optional `v` prefix and an optional suffix. Give timestamps in UTC as `YYYY-MM-DDTHH:MM:SSZ`. The command rejects timestamps more than five minutes in the future. The `evidence` field is required only for `status: "measured"`.

| `scenario` | `phase` | Condition covered | `evidence` |
| --- | --- | --- | --- |
| `leak_channels` | `connected` | `egress_ip` (IPv4, IPv6, WebRTC), `dns` | A v1 document from [vpn-leaks.md](../vpn/vpn-leaks.md) |
| `physical_capture` | `connected` | `physical_capture` | `interface: "physical"`, `duration_seconds`, `packets_total`, `packets_outside_exit` |
| `datagrams` | `connected` | `datagrams` (IPv6, QUIC, other UDP) | `duration_seconds`, `packets_total`, `ipv6_outside`, `quic_outside`, `udp_other_outside`, `ipv6_probe`: `rejected`/`connected`/`unknown` |
| `kill_switch` | `core_failure` | `kill_switch` | `core_terminated`: `observed`/`unknown`, `duration_seconds`, `requests_attempted`, `requests_succeeded`, `packets_total`, `packets_outside_exit` |
| `route_conflicts` | `preflight` | `route_conflicts` | A v1 envelope from [vpn-conflicts.md](../vpn/vpn-conflicts.md) whose `os` matches the run |
| `sleep_wake`, `network_change` | `transition` | Same as `scenario` | `transitions`, `recovered`, `duration_seconds`, `packets_total`, `packets_outside_exit` |

The baseline conditions are `egress_ip`, `dns`, `physical_capture`, `datagrams` and `kill_switch`. The same table lists `route_conflicts`, `sleep_wake` and `network_change` in the `stage` group. Gaps in these additional checks do not prevent a `baseline_closed` verdict. Failure signals from these checks still count.

## How runs are interpreted

- **Errors, missing runs and synthetic data.** A run with `status: "error"` gives `run_error`. A status of `"not_run"` gives `not_run`. An absent run gives `missing`. Runs with `source: "synthetic"` and leak observations containing only addresses reserved for documentation give `synthetic_only`. A format error produces `invalid_input` with a reason code and the run number.
- **Version and age.** A run for another app revision or core version gives `other_revision`. A run older than `--max-age-days` gives `stale`. The phase must match the scenario.
- **Replacement.** Use `supersedes` to list earlier runs for the same OS and scenario that this run replaces. Replaced runs no longer count. References to unknown runs, runs that are not older or runs for another OS or scenario are invalid.
- **Conflicts.** If eligible runs disagree on a condition, it gets `conflicting_runs`. Reusing the same leak or route snapshot across runs or operating systems gives `reused_evidence`. If the evidence for one OS mixes different `os_release` values, its closed conditions get `mixed_os_release`.
- **Incomplete coverage.** An empty capture, an unknown IPv6 probe outcome, unconfirmed core termination, incomplete data for a leak channel or unfinished route analysis leaves the condition open (`gap`).

## Report

| Exit code | `verdict` | Meaning |
| --- | --- | --- |
| 0 | `baseline_closed` | All baseline conditions are met on all three operating systems. |
| 1 | `failure_signal` | At least one eligible run showed a leak or failure, even if other runs contradicted it. |
| 2 | `gaps` | The `gaps` list shows which conditions remain open. |
| 3 | `invalid_input` | The `reason` field gives the code for a format, file or argument error. |

`platforms[os][condition]` contains `state` (`closed`, `failed`, `conflicting`, `gap`, `missing`), `reason`, `group` and the counters `eligible_runs`, `excluded_runs` and `failed_runs`. The `baseline` section shows how many baseline conditions are closed for each OS. `gaps` lists all open cells, starting with the baseline conditions. `runs` contains the run counts. The value of `expectation` is `not_supplied`, `matched` or `mismatched`. The report contains only fixed codes, counts and run numbers. It omits addresses, identifiers, revisions, interface names, paths and document contents.
