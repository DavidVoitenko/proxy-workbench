# Redirect report from a HAR file

`proxy_workbench.redirect_report` checks redirect chains of **your own site** in HAR 1.2 files that you already recorded, for example with the browser developer tools ("Save all as HAR"). It works fully offline: it reads local files and prints a JSON report.

It never sends, repeats or replays a request, never records traffic, never connects to a browser, never creates certificates and never decrypts or intercepts anything. It has no options for hiding who you are or getting around blocks. Use it only for sites you own or are explicitly allowed to test.

## Usage

```sh
python -m proxy_workbench.redirect_report --domain example.test \
    --run de exports/de.har --run fr exports/fr.har
```

| Option | Meaning |
| --- | --- |
| `--domain HOST` | Required. Allowed domain; its subdomains are included (`www.example.test`), look-alikes are not (`badexample.test`). A bare host name: no scheme, port, path, wildcard or IP address. Repeatable, up to 16. |
| `--run REGION HAR` | A local HAR file and your region label for it. Repeatable, up to 64 files. |
| `--input HAR` | A HAR file without a label. It is grouped as `unlabeled`. |
| `--max-steps N` | Redirects followed per chain, 1–50, default 10. |
| `--max-bytes N` | Largest accepted file, default 64 MiB. |
| `--output FILE` | Write the report to a new file. An existing file is never overwritten. |

At least one `--run` or `--input` is required. Region labels are your own text: 1–40 letters, digits, `_`, `.`, `:` or `-`. They are copied to the report as they are, so do not put private names into them. The tool does not check that a recording really comes from that region; record it through your region setup first (see [regional-qa.md](regional-qa.md)).

Exit codes: `0` — report written, nothing to look at; `1` — report written, with problem chains, issues or regional differences; `2` — input error, no report. Input errors are printed as `error: run r2 (fr): ...` and never contain file contents or paths.

## How chains are built

1. Entries are taken in the file order. When every entry has a valid `startedDateTime`, they are sorted by it.
2. Only recorded responses with status **301, 302, 303, 307 or 308** count as redirects. `300`, `304` and other codes are ordinary responses.
3. The target comes from the `Location` response header, or from the HAR `redirectURL` field when the header is absent. Relative (`/de/`, `de`) and scheme-relative (`//www.example.test/`) values are resolved against the request URL. Host case, the default port and the `#fragment` are ignored when comparing URLs; path and query must match exactly.
4. The next hop is the first **later** recorded request to exactly that URL that is not already part of another chain. A redirect that is not itself such a hop starts a chain.
5. Requests to hosts outside `--domain` and non-HTTP entries (`data:`, `blob:`, extensions) are only counted. A chain that redirects outside the domain ends there as `left_domain`.

### Outcomes

| Outcome | Meaning | Problem |
| --- | --- | --- |
| `final` | Ended on a non-redirect response; `final_status` holds it. | no |
| `left_domain` | Redirected to a host outside the allowed domains. | no |
| `loop` | Redirected to a URL already visited in this chain. | yes |
| `step_limit` | More redirects than `--max-steps`. | yes |
| `missing_location` | A redirect without `Location` or `redirectURL`. | yes |
| `invalid_location` | The target is not an `http`/`https` URL. | yes |
| `target_not_observed` | The target was never requested later in the file (gap). | yes |
| `no_response` | The target was requested but has no response (status `0`, broken chain). | yes |

### Issues

| Issue | Meaning |
| --- | --- |
| `https_downgrade` | A hop goes from `https` to `http`. |
| `method_not_preserved` | After `307`/`308` the method changed, or after `303` the next request is not `GET`/`HEAD`. |
| `final_error_status` | The chain ended on a `4xx`/`5xx` status. |

## Report

The report contains only status codes, categories, counters, your region labels and identifiers numbered inside this one report. It contains **no** URL, host name, path, query, header, cookie, body, IP address, timing, HAR creator or file name.

```json
{
  "schema": 1, "kind": "redirect_report", "max_steps": 10, "allowed_domains": 1,
  "totals": {"runs": 2, "chains": 2, "problem_chains": 0, "chains_with_issues": 0,
             "issue_count": 0, "inconsistent_patterns": 1},
  "regions": {"de": {"runs": 1, "chains": 1, "problem_chains": 0, "unrelated": 13,
                     "out_of_scope": 3, "outcomes": {"final": 1}, "issues": {}}},
  "patterns": [{"id": "p1", "regions": {"de": ["302>200"], "fr": ["302>302>200"]},
                "consistent": false, "not_seen_in": []}],
  "runs": [{"run": "r1", "region": "de",
            "summary": {"entries": 18, "in_scope": 15, "out_of_scope": 3, "not_http": 0, "malformed": 0,
                        "unrelated": 13, "chains": 1, "problem_chains": 0, "max_steps_observed": 1,
                        "outcomes": {"final": 1}, "issues": {}},
            "chains": [{"id": "r1c1", "pattern": "p1", "signature": "302>200", "steps": 1,
                        "outcome": "final", "final_status": 200, "issues": [],
                        "hops": [{"status": 302, "location": "relative", "host": "same", "scheme": "same"}]}]}]
}
```

- `signature` — redirect statuses joined by `>`, ending with the final status or the outcome.
- `hops[].location` — `relative`, `scheme_relative` or `absolute`; `host` — `same`, `allowed_other` or `outside`; `scheme` — `same`, `upgrade` or `downgrade`.
- `patterns` — chains that start at the same URL get the same `pN` across all runs of this report, so regions can be compared without showing the URL. `consistent` is `false` when the signatures differ; `not_seen_in` lists regions whose recordings do not contain that start. The numbers are assigned per report and mean nothing in another report.
- `unrelated` — in-scope requests that are part of no chain (pages without redirects, assets).
- `malformed` — entries without a text `request.url` or an integer `response.status`; they are skipped.

## Limits

- HAR `1.2` (and `1.1`) only; up to 200,000 entries per file.
- Redirects served from the browser cache appear only if the browser wrote them to the HAR file.
- If the same URL is requested again, each redirect is linked to the first unused later request, so a reloaded page forms a second chain.
