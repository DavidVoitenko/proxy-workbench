# Interpret saved service attempts

Service diagnostics read the attempts already recorded for a profile. No diagnostic described here contacts a target, starts a control check, changes a request limit or affects admission.

## Results view

The service summary, issue pages and attempt details use the same failure categories. A CONNECT refusal recorded in `proxy_status` contributes to `connect` or, for 407, `proxy_auth`. A 429 or 503 at that stage provides no evidence of an HTTP reply from the service. An older record containing `HTTP_401` and `AUTH_FAILED` counts as a service 4xx. Conflicting HTTP codes count as `other`. An accepted status can still be followed by a failed body check or a timeout. A recorded success keeps its original verdict.

The existing repeated-failure warning compares distinct addresses where another service succeeded in the same measurement. It needs at least five comparable addresses and at least 80% without a success for this service. This pattern alone cannot locate a fault.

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
