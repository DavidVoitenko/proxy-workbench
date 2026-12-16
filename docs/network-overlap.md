# Network overlap in the private list

This report compares the network prefixes and autonomous systems represented in your loaded private proxy list. It can help identify shared infrastructure when planning redundancy. It uses saved checks and the optional local ASN database. Opening the report makes no connections, downloads or DNS requests.

## Outcome summary API

To inspect exact confirmed check outcomes instead of the legacy "at least one pass per prefix" weekly indicator, call:

- `proxy_workbench.network_overlap.outcome_summary(items, asn_db=None, *, facts=None, now=None) -> dict`
- `proxy_workbench.network_overlap.report(items, asn_db=None, *, facts=None, outcomes=False, now=None) -> dict`

When `outcomes=False` (the default), `report()` returns the existing payload with no behavior changes. When `outcomes=True`, `report()` performs one bounded pass over `items` (reusing the IP/ASN/local-facts cache) and attaches the `outcome_summary` dictionary under the top-level `"outcomes"` key.

In `/api/personal/networks`, a central route can opt in by accepting `{"outcomes": true}` and calling `network_overlap.report(items, self.app.asn(), outcomes=True)` or by calling `network_overlap.outcome_summary(items, self.app.asn())`.

### Example result

```json
{
  "schema": "network-outcomes/1",
  "total": 4,
  "processed": 4,
  "active_items": 4,
  "limit": 10000,
  "provider_limit": 64,
  "seconds_limit": 1.0,
  "stop_reason": null,
  "truncated": false,
  "incomplete": true,
  "asn_available": true,
  "network_facts": {"state": "disabled", "rows": 0, "error": null, "conflicts": 0, "asn_conflicts": 0},
  "overall": {
    "items": 4,
    "measured_items": 3,
    "unmeasured_items": 1,
    "neutral_only_items": 0,
    "unique_addresses": 4,
    "measured_addresses": 3,
    "ipv4_24": 2,
    "ipv6_64": 1,
    "networks": 3,
    "measured_networks": 2,
    "unmeasured_networks": 1,
    "neutral_only_networks": 0,
    "all_passed_networks": 0,
    "mixed_networks": 1,
    "all_failed_networks": 1,
    "passed": 10,
    "failed": 5,
    "checks": 15,
    "success_rate": 0.6666666666666666,
    "error_rate": 0.3333333333333333,
    "excluded_neutral": 2,
    "site_failures": 1,
    "inconclusive": 1,
    "unclassified_neutral": 0,
    "history_truncated": 0
  },
  "families": {
    "ipv4_24": {
      "items": 3, "measured_items": 2, "unmeasured_items": 1, "neutral_only_items": 0,
      "unique_addresses": 3, "measured_addresses": 2,
      "ipv4_24": 2, "ipv6_64": 0, "networks": 2,
      "measured_networks": 1, "unmeasured_networks": 1, "neutral_only_networks": 0,
      "all_passed_networks": 0, "mixed_networks": 1, "all_failed_networks": 0,
      "passed": 10, "failed": 2, "checks": 12,
      "success_rate": 0.8333333333333334, "error_rate": 0.16666666666666666,
      "excluded_neutral": 2, "site_failures": 1, "inconclusive": 1, "unclassified_neutral": 0,
      "history_truncated": 0
    },
    "ipv6_64": {
      "items": 1, "measured_items": 1, "unmeasured_items": 0, "neutral_only_items": 0,
      "unique_addresses": 1, "measured_addresses": 1,
      "ipv4_24": 0, "ipv6_64": 1, "networks": 1,
      "measured_networks": 1, "unmeasured_networks": 0, "neutral_only_networks": 0,
      "all_passed_networks": 0, "mixed_networks": 0, "all_failed_networks": 1,
      "passed": 0, "failed": 3, "checks": 3,
      "success_rate": 0.0, "error_rate": 1.0,
      "excluded_neutral": 0, "site_failures": 0, "inconclusive": 0, "unclassified_neutral": 0,
      "history_truncated": 0
    }
  },
  "unknown_family": {
    "items": 0, "measured_items": 0, "unmeasured_items": 0, "neutral_only_items": 0,
    "passed": 0, "failed": 0, "checks": 0, "success_rate": null, "error_rate": null,
    "excluded_neutral": 0, "site_failures": 0, "inconclusive": 0, "unclassified_neutral": 0,
    "history_truncated": 0
  },
  "asn_count": 1,
  "asns_truncated": false,
  "asns": [
    {
      "asn": 64496,
      "org": "One",
      "provider_count": 2,
      "items": 3, "measured_items": 2, "unmeasured_items": 1, "neutral_only_items": 0,
      "unique_addresses": 3, "measured_addresses": 2,
      "ipv4_24": 2, "ipv6_64": 0, "networks": 2,
      "measured_networks": 1, "unmeasured_networks": 1, "neutral_only_networks": 0,
      "all_passed_networks": 0, "mixed_networks": 1, "all_failed_networks": 0,
      "passed": 10, "failed": 2, "checks": 12,
      "success_rate": 0.8333333333333334, "error_rate": 0.16666666666666666,
      "excluded_neutral": 2, "site_failures": 1, "inconclusive": 1, "unclassified_neutral": 0,
      "history_truncated": 0
    }
  ],
  "missing_asn": {
    "asn_conflicts": 0,
    "items": 1, "measured_items": 1, "unmeasured_items": 0, "neutral_only_items": 0,
    "unique_addresses": 1, "measured_addresses": 1,
    "ipv4_24": 0, "ipv6_64": 1, "networks": 1,
    "measured_networks": 1, "unmeasured_networks": 0, "neutral_only_networks": 0,
    "all_passed_networks": 0, "mixed_networks": 0, "all_failed_networks": 1,
    "passed": 0, "failed": 3, "checks": 3,
    "success_rate": 0.0, "error_rate": 1.0,
    "excluded_neutral": 0, "site_failures": 0, "inconclusive": 0, "unclassified_neutral": 0,
    "history_truncated": 0
  },
  "providers": [
    {
      "provider": "Alpha",
      "items": 2, "measured_items": 2, "unmeasured_items": 0, "neutral_only_items": 0,
      "unique_addresses": 2, "measured_addresses": 2,
      "ipv4_24": 1, "ipv6_64": 1, "networks": 2,
      "measured_networks": 2, "unmeasured_networks": 0, "neutral_only_networks": 0,
      "all_passed_networks": 1, "mixed_networks": 0, "all_failed_networks": 1,
      "passed": 8, "failed": 3, "checks": 11,
      "success_rate": 0.7272727272727273, "error_rate": 0.2727272727272727,
      "excluded_neutral": 2, "site_failures": 1, "inconclusive": 1, "unclassified_neutral": 0,
      "history_truncated": 0,
      "unknown_family": {
        "items": 0, "measured_items": 0, "unmeasured_items": 0, "neutral_only_items": 0,
        "passed": 0, "failed": 0, "checks": 0, "success_rate": null, "error_rate": null,
        "excluded_neutral": 0, "site_failures": 0, "inconclusive": 0, "unclassified_neutral": 0,
        "history_truncated": 0
      },
      "missing_asn": {
        "asn_conflicts": 0,
        "items": 1, "measured_items": 1, "unmeasured_items": 0, "neutral_only_items": 0,
        "unique_addresses": 1, "measured_addresses": 1,
        "ipv4_24": 0, "ipv6_64": 1, "networks": 1,
        "measured_networks": 1, "unmeasured_networks": 0, "neutral_only_networks": 0,
        "all_passed_networks": 0, "mixed_networks": 0, "all_failed_networks": 1,
        "passed": 0, "failed": 3, "checks": 3,
        "success_rate": 0.0, "error_rate": 1.0,
        "excluded_neutral": 0, "site_failures": 0, "inconclusive": 0, "unclassified_neutral": 0,
        "history_truncated": 0
      },
      "asn_count": 1,
      "asns_truncated": false,
      "asns": [
        {
          "asn": 64496, "org": "One",
          "items": 1, "measured_items": 1, "unmeasured_items": 0, "neutral_only_items": 0,
          "unique_addresses": 1, "measured_addresses": 1,
          "ipv4_24": 1, "ipv6_64": 0, "networks": 1,
          "measured_networks": 1, "unmeasured_networks": 0, "neutral_only_networks": 0,
          "all_passed_networks": 1, "mixed_networks": 0, "all_failed_networks": 0,
          "passed": 8, "failed": 0, "checks": 8,
          "success_rate": 1.0, "error_rate": 0.0,
          "excluded_neutral": 2, "site_failures": 1, "inconclusive": 1, "unclassified_neutral": 0,
          "history_truncated": 0
        }
      ]
    }
  ],
  "provider_comparison_count": 1,
  "provider_comparisons_truncated": false,
  "provider_comparisons": [
    {
      "left": "Alpha",
      "right": "Beta",
      "comparable": true,
      "partial": false,
      "success_rate_diff": -0.2272727272727273,
      "error_rate_diff": 0.2727272727272727,
      "shared_addresses": 0,
      "shared_networks": 1,
      "left_only_networks": 1,
      "right_only_networks": 1,
      "shared_asns": 1,
      "left_only_asns": 0,
      "right_only_asns": 0,
      "left_summary": {
        "items": 2, "measured_items": 2, "unique_addresses": 2, "measured_addresses": 2,
        "networks": 2, "measured_networks": 2,
        "passed": 8, "failed": 3, "checks": 11,
        "success_rate": 0.7272727272727273, "error_rate": 0.2727272727272727,
        "excluded_neutral": 2, "unknown_asn_items": 1, "history_truncated": 0
      },
      "right_summary": {
        "items": 2, "measured_items": 1, "unique_addresses": 2, "measured_addresses": 1,
        "networks": 2, "measured_networks": 1,
        "passed": 2, "failed": 2, "checks": 4,
        "success_rate": 0.5, "error_rate": 0.5,
        "excluded_neutral": 0, "unknown_asn_items": 0, "history_truncated": 0
      },
      "on_shared_networks": {
        "networks": 1,
        "measured_networks": 1,
        "comparable": true,
        "left": {"items": 1, "measured_items": 1, "unique_addresses": 1, "measured_addresses": 1, "networks": 1, "measured_networks": 1, "passed": 8, "failed": 0, "checks": 8, "success_rate": 1.0, "error_rate": 0.0, "excluded_neutral": 2, "history_truncated": 0},
        "right": {"items": 1, "measured_items": 1, "unique_addresses": 1, "measured_addresses": 1, "networks": 1, "measured_networks": 1, "passed": 2, "failed": 2, "checks": 4, "success_rate": 0.5, "error_rate": 0.5, "excluded_neutral": 0, "history_truncated": 0},
        "success_rate_diff": 0.5,
        "error_rate_diff": -0.5
      },
      "on_shared_asns": {
        "asns": 1,
        "comparable": true,
        "left": {"items": 1, "measured_items": 1, "unique_addresses": 1, "measured_addresses": 1, "networks": 1, "measured_networks": 1, "passed": 8, "failed": 0, "checks": 8, "success_rate": 1.0, "error_rate": 0.0, "excluded_neutral": 2, "history_truncated": 0},
        "right": {"items": 2, "measured_items": 1, "unique_addresses": 2, "measured_addresses": 1, "networks": 2, "measured_networks": 1, "passed": 2, "failed": 2, "checks": 4, "success_rate": 0.5, "error_rate": 0.5, "excluded_neutral": 0, "history_truncated": 0},
        "success_rate_diff": 0.5,
        "error_rate_diff": -0.5
      }
    }
  ],
  "excluded": {
    "stale_items": 0,
    "stale_history": 0,
    "revision_mismatch": 0,
    "invalid_history": 0,
    "duplicate_histories": 0,
    "conflicting_histories": 0
  }
}
```

### Exact observations, neutral exclusions and input addresses

- **Confirmed numerator and denominator:** Every bucket pools confirmed observations over active entries. `passed` is the numerator (`checks_7d` passes), `failed` is confirmed proxy/access errors (`checks_7d - passed_7d`), and `checks = passed + failed` is the denominator. `success_rate = passed / checks` and `error_rate = failed / checks` (`null` when `checks == 0`).
- **Excluded neutral observations:** `excluded_neutral` counts non-definite observations in the 7-day window (`site_failures + inconclusive + unclassified_neutral`), taken from `history.unknown_7d` and `history.stability_7d`. Site refusals, rate limits, DNS/device errors and inconclusive timeouts are excluded from `checks` and never inflate `failed`.
- **Unique input addresses:** `unique_addresses` and `measured_addresses` count distinct canonical literal endpoint IP addresses (IPv4-mapped IPv6 normalized to IPv4, IPv6 canonicalized; repeated ports, schemes and logins count once). These reflect saved proxy endpoints, not exit IPs.

### Subnets, ASNs and gaps

- **Subnet classification without exposing prefixes:** Each IPv4 `/24` and IPv6 `/64` prefix is aggregated internally without emitting prefix strings. Unlike the legacy `measured_7d`/`successful_7d` counts (which only report how many prefixes had at least one success), `outcome_summary` splits `networks` into `measured_networks` (`all_passed_networks`, `mixed_networks`, `all_failed_networks`) and `unmeasured_networks` (including `neutral_only_networks`).
- **ASN breakdown and gaps:** Literal endpoints without an ASN or with an ASN conflict between `asn_db` and `NetworkFacts` are counted in `missing_asn` (with `asn_conflicts` reported explicitly). Non-literal endpoints (such as hostnames) go to `unknown_family`. Across `asns + missing_asn + unknown_family`, the totals for `items`, `checks`, `passed`, `failed` and `excluded_neutral` (and across `asns + missing_asn` for `unique_addresses`) partition `overall` without overlap, even though a single prefix can span multiple ASNs.

### Comparing two providers

`provider_comparisons` pairs every two named providers (unlabelled entries with `provider == ""` are excluded from pairwise comparisons) and reports:

- Overall rate differences (`success_rate_diff = left.success_rate - right.success_rate`, `error_rate_diff = left.error_rate - right.error_rate`, `null` unless `comparable` is true).
- Shared vs unique infrastructure counts: `shared_addresses`, `shared_networks`, `left_only_networks`, `right_only_networks`, `shared_asns`, `left_only_asns`, `right_only_asns`.
- Apples-to-apples subsets restricted to shared infrastructure: `on_shared_networks` and `on_shared_asns`, each pooling only the entries belonging to prefixes or ASNs present in both providers.

### Deduplication, revisions and staleness

- **Single summary per access:** Only the 7-day summary (`checks_7d`, `passed_7d`, `unknown_7d`, `stability_7d`) is read per access; 24-hour, recent-10 and per-site tables are never added on top.
- **Deduplication by access ID:** Entries sharing an `id` (or `history.access_id`/`history.id`) are deduplicated in an order-independent way. Identical copies count once (`duplicate_histories`). When multiple positive integer revisions exist for the same `id`, lower revisions are excluded as `stale_items` and only the highest revision is retained. Conflicting records at the same `(id, revision)` (or mixed versioned/unversioned records with the same `id`) are excluded completely under `conflicting_histories` and mark `incomplete: true`.
- **Revisions and staleness:** When `revision`, `access_revision` or `history.revision` is present, all present revision fields must be matching positive integers (`int`, not `bool`/`float`/`str`); mismatches are excluded under `revision_mismatch`. Entries with status `delete_pending`, `unavailable` or `expired`, or an `expires` date before `now`'s UTC date (or local date when `now` is omitted), are excluded as `stale_items`. History with timestamps older than 7 days (`now - 604800`) or in the future (`> now`) is excluded as `stale_history`, and malformed or internally inconsistent history counts are excluded as `invalid_history`.

### Privacy and scope

Opening or generating `outcome_summary` makes no network or DNS requests, omits endpoint IPs, prefix values, login groups, access IDs, notes, site origins and profile IDs, and strictly measures quality on saved local data without recommending rotation or circumvention.

## How to read the counts

Each distinct IPv4 /24 and IPv6 /64 counts once per provider. The overall counts combine the prefixes across all providers, so the column totals can exceed the overall count. Repeated ports, protocols and logins on the same address do not add prefixes. IPv4-mapped IPv6 addresses count with IPv4.

A **shared network** appears under two or more different provider labels. Three providers using the same prefix produce three pair comparisons and one shared network in the overall total. A pair with a shared ASN and zero shared prefixes has addresses in the same autonomous system. Neither count establishes that two providers have the same owner or will experience the same outages.

The organization list uses the local database's AS numbers. Each number is accompanied by its organization name where available and the number of prefixes where that ASN occurred. One prefix can include addresses mapped to different ASNs.

## Weekly success

The denominator is the number of **distinct prefixes with at least one definite access check** in the [seven-day private history](personal-history.md). The numerator counts those prefixes where any access had at least one successful check. If two of three measured prefixes have a success, the rate is 2/3, even if a fourth prefix has never been measured. With no measured prefixes, the rate is unavailable.

An isolated success does not establish that every address in that network works today. A current status alone cannot supply historical evidence. Site-specific refusals, rate limits and inconclusive checks cannot by themselves turn a prefix into a measured failure.

When an entry or its history specifies a `revision`, both must have the same positive integer revision. Missing, invalid or mismatched revisions leave that entry unmeasured. An unversioned entry and history are still accepted together. Other logins on the same host can independently supply evidence for that prefix.

## Coverage and privacy

Only the endpoint IP in the saved address identifies its prefix. A rotating service may use different exit addresses. Hostnames and malformed addresses count as unknown family. Missing ASN mappings count separately among numeric endpoints. Missing or unsafe provider labels still contribute to inventory totals but never establish an overlap between named providers. The report returns aggregate counts, provider labels and ASN information. It omits endpoints, prefix values, logins, site names and raw checks.

The report flags missing information and partial history. Counts of unknown family, missing ASN, missing organization and incomplete history refer to individual list entries. The count of unmeasured networks refers to distinct prefixes.

One analysis processes up to 10,000 rows and 64 named providers in input order. It checks a one-second time budget between rows. A local lookup already in progress and the bounded final aggregation can finish after that point. On reaching an input limit, the result covers only the processed rows. The display includes up to 20 ASNs per provider and 200 overlapping pairs, ordered by largest overlap. These display limits preserve the aggregate counts for all processed rows.
