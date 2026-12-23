# First read of a published snapshot

The desktop reads a named generation and evaluates its rows at the current time. The country table can then use the admitted addresses. The cost of this first evaluation is separate from loading JSON, reading measurements from SQLite, selecting a country and rendering the page.

## What the summary checks

`core.current_publication` reads each record once and returns a status and the individual expiry times in input order. It retains duplicates. The latest deadline sets the overall expiry, while the first individual expiry can already change the visible count. The publication timestamp never extends a measurement's lifetime.

Each record must have matching collection, profile, network and access identities, exact integer revisions and explicit finite measurement and expiry times. At the exact expiry instant the record no longer qualifies. The summary checks the policy once to see whether reliability alone can prove quality for rows with no reputation verdict. Additional filters, reputation data, legacy scores and values near the threshold use the full quality rule.

If a complete result cannot be proved, the caller evaluates the entire set through ordinary admission. A single expired address can therefore be rejected without hiding valid neighbours. Policies with injected callbacks go directly to ordinary admission so each callback runs only there. The summary stores no cache and does not retain rows, samples or per-address explanations.

## Local measurement

A synthetic 20,000-row snapshot used the published fields from [the country benchmark](../../packaging/benchmark_country.py), with one pinned identity, reliability 1.0, measurements 20 seconds old and 100 distinct future expiry times. The dictionaries were decoded from JSON before measurement. Each comparison alternated the original function at revision `e01f7da` and the revised function on the same input. Two warm-up pairs preceded 21 measured pairs. Both functions returned identical statuses and ordered deadlines.

| Policy | Original median | Revised median |
| --- | ---: | ---: |
| All protocols, no extra filters | 21.26 ms | 11.38 ms |
| HTTP, Germany, clean reputation and elite anonymity required | 43.32 ms | 38.48 ms |

These are function timings on one machine. They do not predict the full page latency. The [compact summary tests](../../tests/proxies/checks/geography/test_publication_fast.py) compare admission results and check expiration, identity, quality and callback handling without environment-dependent timing assertions.
