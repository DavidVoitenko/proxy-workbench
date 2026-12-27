# Pool snapshot report

Save the current pool as one HTML file with summary charts. The file opens in any browser without Workbench or a connection. It has no addresses, ports, credentials, exit IPs, providers, tags or sources. The command runs no checks, opens no database and publishes nothing.

For saved check history by month, use the [research report](../development/research-report.md). For provider comparisons, use the [provider report](../proxies/provider-report.md).

## Create the report

Point `--data` at the Workbench data directory, one level above `exports/`. Name a new `.html` file outside that directory.

```sh
python -m proxy_workbench pool-report --data ./data --output ./pool-snapshot.html
```

On success the command prints the number of available rows and exits with 0. On any error it prints a fixed message without paths and exits with 2. Then no file is created.

| Error | Cause |
| --- | --- |
| `Select an existing Workbench data directory.` | `--data` is missing or isn't a directory. |
| `No active publication was found in the data directory.` | Nothing has been published yet. |
| `The active publication failed verification.` | The pointer, status, manifest or a file doesn't match. |
| `Choose a new file inside an existing local directory.` | The output already exists or its folder doesn't. |
| `Save the report outside the data directory.` | The output would be inside `--data`. |
| `Symbolic links are not supported.` | A path or one of its parents is a symbolic link. |

The command never replaces a file. It creates the output exclusively with owner-only permissions after the whole page is built. If writing fails, it removes only the file it just created.

## Contents

The report reads the active publication with the same verification as [pool alerts](pool-alerts.md) and [home metrics](../automation/home-metrics.md). It checks that the pointer and status agree and that every listed file matches its size and SHA-256. The rows it counts are the bytes that were checked.

| Section | Meaning |
| --- | --- |
| Summary | Publication state, time published and its age, publication expiry, and the counts of candidates, checked, passed and exported rows saved with the publication. |
| Availability now | **Available** rows were measured no later than the report time and are still within their lifetime. **Expired** rows have passed it, or the whole publication has expired. **No lifetime** rows lack valid times. The available count matches pool alerts and home metrics. |
| Protocol | `http`, `https`, `socks4` and `socks5`. SOCKS5h counts as `socks5`. |
| Country | Two-letter codes of the 12 largest countries. Other countries are grouped as `other`, and missing or invalid codes as `unknown`. |
| Latency at check time | The fixed buckets of the research report: under 100, 100–250, 250–500, 500–1,000, 1,000–2,000, 2,000–5,000 and 5,000 ms or more, plus not measured. |
| Anonymity level | `elite`, `anonymous`, `transparent` or `unknown`. |

Each chart is inline SVG with the count and share of all published rows. Shares are rounded half to even to 0.1%. A table under each chart repeats the figures for screen readers and printing.

## Privacy

The page contains only counts, dates and fixed labels. Country codes come from the saved check. The page has a Content Security Policy that blocks every external resource. It has no scripts, links, images or forms. Small pools can still be recognizable from country and latency counts combined with other information. Review the file before sharing it.

## Python interface

`pool_report.write(data, output, now=None)` writes the file and returns the summary dict. `pool_report.summarize(status, rows, now)` and `pool_report.render(summary)` build it from an already verified publication. Errors raise `pool_report.ReportError`, a `ValueError` subclass. `pool_report._parser()` and `pool_report.main(argv)` provide the command line.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
