# Compare your site's browser results by country

Use `proxy-workbench region-report` to compare 2–20 countries from one run of
[regional verification](regional-qa.md) and a [browser readiness check](browser-check.md).
The report reads local files. It does not open a browser, make a request or switch ports.

## Save a linked run

Capture geography first. Keep the same local group ports and the same browser
configuration for the entire run. The profile, country database and echo service
are described in [Regional QA](regional-qa.md). Use only your own HTTPS site,
your own echo URL and explicitly selected ports. The Python example below
**does make requests** when you call the function. It uses your installed
Chrome and Playwright. Check the planned traffic before running it.

~~~python
import json
from pathlib import Path
from proxy_workbench import browser_check, geoip, region_qa, region_report
from proxy_workbench.redirect_compare import write_new_file


def save_run(folder, entries, country_db, echo_url, url, domain, selector):
    folder = Path(folder)
    folder.mkdir(mode=0o700, exist_ok=False)
    adapter = region_report.RunAdapter()
    results = region_qa.RegionVerifier(
        entries, echo_url=echo_url, country_db=country_db
    ).run()
    geography, _ = adapter.bind_region_qa_results(results)
    write_new_file(folder / 'geography.json', json.dumps(geography))
    ports = [r.entry.port for r in results if r.verified]
    if not ports:
        return  # Read geography.json by itself to see what failed.
    options = dict(url=url, domain=domain, confirm_owner=domain,
                   ready_selector=selector, ports=ports)
    config = browser_check.validate_config(**options)
    measured = browser_check.run(**options)
    adapter.bind_browser_config(measured, config)
    write_new_file(folder / 'browser.json', json.dumps(measured))
    region_report.write_link(folder / 'link.json', adapter.link_manifest())
~~~

For `entries`, use `region_qa.load_profile('qa-ports.json')`. For `country_db`,
use `geoip.CountryDB.from_file('dbip-country-lite.csv.gz')` with your own local file.
Choose a selector that becomes visible only after the page runs its JavaScript.
The browser accepts up to 50 ports. A refusal can stop the run early.

Bind the original browser result in memory before saving it. The adapter checks
the actual configuration and report, including the port order. An ordinary
browser JSON export has no trustworthy association between slot and country.
You cannot reconstruct that association by assuming the same order later.

Keep all three input files private. The geography file and link manifest contain
local port information. The link binds the ordered slots to a specific page, run
and set of measurements. This checks consistency, not the authorship of the files.
A complete set supplied by another party is not independent proof of location.

## Read the result

~~~sh
proxy-workbench region-report --region-qa run/geography.json \
  --browser-check run/browser.json --link run/link.json --format text
~~~

By default the command prints JSON. Use `--output` to create a new file.
The output uses generated labels in place of input names and port numbers.
Keep reports private if the list of countries or associated timings is sensitive.

| Result | What it means |
| --- | --- |
| `open` | Geography verified, HTTPS response received, marker ready before the slow threshold. |
| `slow` | The marker became ready at or past `--slow-ms`, which defaults to 3000. |
| `marker_failed` | The page was reached, but its readiness marker or ownership check failed. |
| `unavailable` | The port, transport, TLS or HTTP request failed, or the service refused the request. |
| `country_unverified` | There is no reliable confirmation of the expected country. |
| `indeterminate` | Signals are incomplete, unlinked, stale, inconsistent or too far apart in time. |

Use `--max-age` and `--max-gap` to set the freshness and time-gap limits
in seconds. The command also accepts a saved `--regional-projects` report.
Exit code 0 requires all countries to be open, with fresh results and no early
stop. Code 1 means at least one result needs review. Code 2 means the input
was rejected, for example because the artifacts belong to different runs.

## Кратко по-русски

Сводка сравнивает доступность своей страницы в 2–20 странах. Для подтверждённого
результата нужны проверка страны и проверка страницы из одного запуска Python.
Свяжите их в памяти перед сохранением. Обычные выгрузки браузера не содержат
сведений о соответствии портов странам. Команда чтения отчёта работает офлайн.
