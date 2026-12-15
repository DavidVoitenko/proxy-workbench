# Interpret saved service attempts

Service diagnostics read the attempts already recorded for a profile. No diagnostic described here contacts a target, starts a control check, changes a request limit or affects admission.

## Results view

The service summary, issue pages and attempt details use the same failure categories. A CONNECT refusal recorded in `proxy_status` contributes to `connect` or, for 407, `proxy_auth`. A 429 or 503 at that stage provides no evidence of an HTTP reply from the service. An older record containing `HTTP_401` and `AUTH_FAILED` counts as a service 4xx. Conflicting HTTP codes count as `other`. An accepted status can still be followed by a failed body check or a timeout. A recorded success keeps its original verdict.

The existing repeated-failure warning compares distinct addresses where another service succeeded in the same measurement. It needs at least five comparable addresses and at least 80% without a success for this service. This pattern alone cannot locate a fault.

## Review a local file

Run the command from the repository root with an existing diagnostic bundle or an evidence file containing one original profile and measurement.

```sh
python -m proxy_workbench service-evidence --file ./data/diagnostics/bundle.json
python -m proxy_workbench service-evidence --file ./evidence.json
```

The JSON output gives the total row count, the number sampled and a `measurements` array. Each entry is an array of service reports for that row, in target index order. Two measurements of the same address stay separate. No input text, addresses, service names or timestamps are copied to the report.

**Diagnostic bundle.** The command reads the sampled `rows.items` from a version 1 Workbench bundle, including older attempts identified only by service number. A measurement without attempts or identifiable services produces an empty array. The bundle records work performed. It lacks the original attempt budget and an independent timestamp for a direct control. Counts are available, `planned` is null, `complete` is false and attribution stays unknown. The file creation time cannot establish when a control ran.

**Paired evidence.** Use this version 1 envelope when you have the original profile and one result. These synthetic failures show the shape without including credentials.

```json
{
  "version": 1,
  "config": {"attempts": 2, "targets": [{"url": "https://service.invalid/health"}]},
  "row": {
    "checked_at": 1765800000,
    "samples": [
      {"target": 0, "attempt": 1, "ok": false, "status": 503},
      {"target": 0, "attempt": 2, "ok": false, "status": 503}
    ]
  }
}
```

This example reports `http_503` twice with unknown attribution. Use the actual profile configuration as `config` and the saved result payload with its original `samples` as `row`. When present, `row.probe_targets` must match the profile URLs in order and its attempt counts must agree with the samples. A summary containing only final statuses cannot replace the samples.

If an independent control was already saved, include two additional top-level fields together. Set `control` to the JSON object from the existing control diagnostic (`ControlVerdict.to_dict()`) and `control_at` to its original Unix timestamp in seconds. Omit both when the time or origin is uncertain. Only an exact URL match can corroborate a response. The command evaluates freshness against the current clock. An input file cannot set the review time. It cannot prove the authenticity of supplied evidence.

Use one local UTF-8 JSON file up to 2 MiB. The command rejects final symlinks, duplicate keys, nonfinite numbers and invalid record shapes. It accepts up to 25 sampled measurements, 20 services per measurement and 100 planned attempts per service. The extra confirmation round can appear in the saved data. Exit 0 means analysis completed, including an inconclusive finding. Exit 2 reports a fixed argument, file or evidence error on standard error.

## Review a single series in Python

`assess_series` is an additional offline analysis for one target within one saved measurement. It leaves the Results response format unchanged. Pass the original profile, the zero-based target index and the Unix timestamp of the assessment. If an independent control was already recorded, supply its `diagnostics.ControlVerdict` or `to_dict()` value and its original Unix timestamp.

```python
from proxy_workbench.target_health import assess_series

report = assess_series(saved_row, saved_profile, 0, now=review_time,
                       control=saved_control, control_at=control_time)
```

Omit both control arguments when unavailable. The caller must pair the original measurement and profile and establish the source and time of the control. The report contains a target number, counts and fixed codes. It omits URLs, proxy identifiers, control text and raw errors.

| Field | Interpretation |
| --- | --- |
| `planned`, `observed`, `counts` | Expected attempts, valid numbered attempts within that plan, and outcomes for those attempts. Exact 503 rejections are separate from other 5xx responses. |
| `complete` | Every planned slot for this target has one valid transfer attempt. Duplicate, malformed, excess or unnumbered attempts for this target prevent a complete series. A preserved older result cannot supply a new measurement. |
| `finding` | `incomplete` for gaps, `mixed` for conflicting outcomes, `connection` for connection-stage failures, otherwise the shared outcome such as `passed`, `rate_limit` or `http_503`. |
| `control` | The matching probe's result, or a reason such as `missing`, `stale`, `invalid`, `incomplete` or `inconclusive`. A device control failure is reported separately as `device_network`. |
| `attribution` | `target` for a corroborated service response, `connection` for a complete series of path failures, otherwise `unknown`. A path failure alone does not identify a faulty proxy. |

A corroborated response requires at least two attempts in a complete series, all rejected with the same 429 or 503, and exactly one matching direct HTTP probe of the same URL with the same refusal. Both device probes must have passed. The measurement and control must each fall within the existing 60-second outage window at review time. Future observations and measurements at or beyond their recorded expiry cannot corroborate a response.

A 429 indicates a rate limit and a 503 indicates temporary unavailability in the observed requests. Neither establishes a global outage. A successful direct probe alongside repeated failures leaves the cause open.
