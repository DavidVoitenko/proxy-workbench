# Regional QA of your own site

`proxy_workbench.sites.regions.qa` checks your own site's localization through the group ports you already configured (see [group-ports.md](../gateway/group-ports.md)). It covers classic localization QA only: whether the German storefront shows euros, German text and the right legal pages when the request comes from Germany, and the same for each country you serve.

It is not a tool for hiding who you are. It never changes time zones, languages, browser fingerprints or headers, never creates, discovers or scans proxies, and never retries a request that a site or an echo refused. Test only sites you own or are explicitly allowed to test, within their terms.

## What is verified before a test runs

A regional test receives a port only after **all** of these checks pass. Otherwise the port is `unverified`, its tests are skipped with the reason, and the report lists it.

1. **Profile.** The JSON profile is validated strictly: `host` must be exactly `127.0.0.1`, every port is an integer `1..65535`, names and ports are unique, and every country is an upper-case two-letter ISO code.
2. **Group ports (optional, recommended).** With `--region-qa-data`, each port must exist in that data folder's `group-ports.json`, and the group's country filter must equal the expected country.
3. **Availability.** A TCP connection to `127.0.0.1:<port>` must succeed. Nothing is sent on this connection.
4. **Exit country.** One HTTPS `GET` to **your own** echo URL goes through the group port. The echo returns the client address as plain text (`203.0.113.7`) or JSON (`{"ip": "203.0.113.7"}`). The address must be public. Its country is looked up in the **local** DB-IP country file. No online geolocation service is used.

With `--region-qa-samples N` (1–10) the echo is asked N times in a row, because a group port rotates among its members. Every answer must resolve to the expected country. The first failure ends the check for that port.

You must name the echo URL explicitly. There is no default. It must use `https://` and contain no credentials. A minimal echo on your own server only needs to return the remote address, for example `return $remote_addr;` in an nginx `location`.

## Reason codes

| Reason | Meaning |
| --- | --- |
| `ok` | Verified. |
| `echo_required`, `echo_not_https`, `echo_invalid` | The echo URL is missing or not a plain HTTPS URL. |
| `geoip_missing` | The local country file was not given, does not exist or is empty. Download it in the app first. |
| `port_not_in_group_ports`, `group_country_differs` | The profile does not match `group-ports.json`. |
| `port_closed` | Nothing listens on the port. Start the group port in the app. |
| `group_unavailable` | The group port answered 502: the group has no usable address. |
| `budget_exhausted` | The group port answered 429: its traffic limit is spent. |
| `tunnel_<code>` | The group port refused the tunnel with another status. |
| `echo_blocked` | The echo answered 401, 403, 407, 429 or 451. Not retried. |
| `echo_status_<code>`, `echo_timeout`, `echo_tls_failed`, `echo_failed` | The echo request failed. Not retried. |
| `echo_body_invalid`, `echo_ip_not_public` | The echo did not return a usable public address. |
| `country_unknown` | The address is not in the local country file. |
| `country_mismatch` | The address belongs to another country. The report shows which. |

## Profile

```json
{
  "schema": 1,
  "host": "127.0.0.1",
  "ports": [
    {"name": "de", "port": 8901, "country": "DE"},
    {"name": "us", "port": 8902, "country": "US"}
  ]
}
```

The profile stores no credentials, no echo URL and no exit addresses.

## pytest (optional)

pytest is not a dependency of Proxy Workbench. Install it in your own test environment. The plugin is loaded only when you ask for it with `-p`:

```sh
pytest -p proxy_workbench.region_qa \
  --region-qa-profile qa-ports.json \
  --region-qa-echo https://echo.your-site.example/ip \
  --region-qa-geoip "<data folder>/geoip/dbip-country-lite.csv.gz" \
  --region-qa-data "<data folder>" \
  --region-qa-report region-qa.json
```

A test asks for the `region_endpoint` argument. It runs once per **verified** port and is skipped for the others:

```python
import httpx

def test_storefront_currency(region_endpoint):
    with httpx.Client(proxy=region_endpoint.proxy_url, timeout=20) as client:
        page = client.get('https://shop.your-site.example/')
    expected = {'DE': 'EUR', 'US': 'USD'}[region_endpoint.country]
    assert expected in page.text
```

`region_endpoint` has `name`, `country`, `port` and `proxy_url` (`http://127.0.0.1:<port>`). Send your normal client headers. If your site uses `Accept-Language` for localization, test that separately and say so in the test name. Do not combine it with the exit country to imitate a local visitor.

Without `--region-qa-profile`, a test requesting `region_endpoint` is skipped with `not_configured` and no connection is made.

Other options: `--region-qa-timeout` (seconds, default 10), `--region-qa-cafile` (CA file for an echo with a private certificate) and `--region-qa-strict`.

## Honest country report for CI

`--region-qa-report path.json` writes:

```json
{
  "schema": 1,
  "generated_at": 1800000000,
  "attribution": "IP geolocation by DB-IP (https://db-ip.com), CC BY 4.0",
  "totals": {"ports": 2, "verified": 1, "unverified": 1},
  "countries": [
    {"name": "de", "port": 8901, "expected_country": "DE", "observed_country": "DE",
     "status": "verified", "reason": "ok", "samples": 1},
    {"name": "us", "port": 8902, "expected_country": "US", "observed_country": null,
     "status": "unverified", "reason": "echo_blocked", "samples": 0}
  ]
}
```

The exit addresses and the echo URL are left out. The terminal summary repeats the same rows. A skipped country is **not** a passed country. Publish the `unverified` count next to the test results, and use `--region-qa-strict` when the job must fail if any country could not be verified. A profile error, such as a non-loopback host, also fails a strict run and appears as `error` in the report.

A verified port means the sampled exit addresses matched at the time of the check. A rotating group can later serve an address from another country if its members change. Keep the group's country filter set and the sample count above 1 for long runs.

## Without pytest

```python
from proxy_workbench import geoip, region_qa

entries = region_qa.load_profile('qa-ports.json')
db = geoip.CountryDB.load_optional('<data folder>/geoip/dbip-country-lite.csv.gz')
results = region_qa.RegionVerifier(entries, echo_url='https://echo.your-site.example/ip',
                                   country_db=db, samples=2).run()
for line in region_qa.summary_lines(region_qa.report(results)):
    print(line)
endpoints = [region_qa.endpoint(r) for r in results if r.verified]
```

`region_qa.endpoint()` raises `RegionQAError('unverified')` for an unverified result.

## Playwright Test projects

Playwright Test is not a dependency of Proxy Workbench. The integration has two steps that run in your CI one after the other.

**1. Verify and write the artifact (explicit command).** It uses the same `RegionVerifier` and the same checks as above:

```sh
python -m proxy_workbench.regional_projects \
  --profile qa-ports.json \
  --echo https://echo.your-site.example/ip \
  --geoip "<data folder>/geoip/dbip-country-lite.csv.gz" \
  --data "<data folder>" \
  --max-age 1800 --strict \
  --out regional-projects.json
```

The command prints every ready and skipped port with its reason code and the DB-IP attribution. It exits with `0` only when at least one port is verified and, with `--strict`, no port was skipped; otherwise `1`. Invalid arguments exit with `2`. Options `--samples`, `--timeout` and `--cafile` mean the same as for pytest. `--max-age` (60–86400 seconds, default 3600) sets how long the artifact is accepted.

The artifact is written on every run, also after a failure, so an older file that is still fresh cannot be reused by mistake. It contains only:

```json
{
  "schema": 1,
  "kind": "proxy-workbench/regional-projects",
  "generated_at": 1800000000,
  "max_age_seconds": 1800,
  "strict": true,
  "error": null,
  "projects": [{"name": "de", "country": "DE", "port": 8901}],
  "skipped": [{"name": "us", "country": "US", "reason": "echo_blocked"}]
}
```

There is no host, no URL (echo, proxy or attribution), no exit address and no credential in it. `error` holds a profile or configuration code such as `host_not_loopback`, and then both lists are empty.

**2. Turn it into projects.** Copy [`examples/regional-qa.cjs`](../../examples/regional-qa.cjs) next to your `playwright.config` (no npm packages, Node.js 18+):

```js
// playwright.config.js
const { defineConfig } = require('@playwright/test');
const { regionalProjects } = require('./regional-qa.cjs');

module.exports = defineConfig({
  projects: regionalProjects('regional-projects.json', {
    project: { testDir: './regional', use: { baseURL: 'https://shop.your-site.example' } },
  }),
});
```

Each verified port becomes one project named `region-<name>-<country>` with `use.proxy.server` set to `http://127.0.0.1:<port>` and `metadata.regionQa = {name, country, port}`. A test reads the expected country from `testInfo.project.metadata.regionQa.country`. The adapter sets nothing else: no locale, time zone, user agent, headers or retries. `project.use.proxy` in the base object is refused.

`regionalProjects()` throws a `RegionalProjectsError` with a stable `code`, so the Playwright run fails instead of passing with zero tests, when:

| Code | Meaning |
| --- | --- |
| `artifact_missing` | No file, not a regular file, or a symlink. |
| `invalid_schema` | Unknown schema or kind, an extra or missing field (for example a URL), a bad name, country or port, duplicates. |
| `artifact_stale` | Older than `max_age_seconds`, or than the lower `maxAgeSeconds` option. Run step 1 again. |
| `artifact_from_future` | `generated_at` is more than 60 seconds ahead of the CI clock. |
| `no_verified_ports` | Nothing to test. The message lists every skipped port with its reason. |
| `unverified_ports` | The artifact was written with `--strict` (or the `strict: true` option is given) and some port was skipped. |
| any profile code | The check did not complete, for example `host_not_loopback`. |

Options: `now` (milliseconds, for your own tests), `maxAgeSeconds` (can only lower the limit), `strict`, `project` (base project fields), `log` (receives one line per skipped port; default `console.warn`, `null` silences it). `node regional-qa.cjs regional-projects.json [--strict]` runs the same checks as a separate CI step and prints the projects.

## Региональная проверка своего сайта (кратко)

Модуль проверяет локализацию **вашего** сайта через уже настроенные порты групп на `127.0.0.1`. Перед тестом проверяются: строгий профиль портов только на `127.0.0.1`, совпадение с `group-ports.json` (если указана папка данных), доступность порта и страна выхода — по вашему HTTPS echo, явно указанному в параметрах, и по локальной базе DB-IP. Если хоть одна проверка не прошла, порт получает статус `unverified`, региональные тесты для него пропускаются с причиной, а в отчёте он остаётся видимым. Модуль не меняет часовой пояс, язык, отпечаток и заголовки, не создаёт и не сканирует прокси и не повторяет отклонённые запросы. pytest не входит в зависимости проекта; плагин подключается только явно: `-p proxy_workbench.region_qa`. Для CI используйте `--region-qa-report` и `--region-qa-strict`.

Для Playwright Test: команда `python -m proxy_workbench.regional_projects ... --out regional-projects.json [--strict]` проверяет порты тем же `RegionVerifier`, выводит пропуски с причинами и пишет минимальный JSON только с именем, страной и локальным портом прошедших проверку групп (без хостов, URL, адресов выхода и паролей). Адаптер `examples/regional-qa.cjs` превращает его в массив `projects` с прокси `http://127.0.0.1:<port>` и ничего больше не меняет. Он падает с кодом ошибки, если файл устарел, нарушена схема, нет ни одного проверенного порта или в строгом режиме есть пропуски, поэтому CI не может пройти с пустым набором.
