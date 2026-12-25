# Compare your site's browser results by country

Use `proxy-workbench region-run` for the
built-in single-command check of your own HTTPS site across 2–20 explicitly
named countries, or `proxy-workbench region-report` to compare already-saved
local artifacts offline.

## Built-in regional run (`region-run`)

For a live run use the Python installation with [Playwright and Chrome or Chromium](browser-check.md). The desktop viewer and the offline command
preview do not require Playwright. Confirm only a domain you control and
supply your own echo service. Ownership confirmation alone is a declaration.
Use an owner meta marker to check for a specific deployment.

Declare your own HTTPS URL, bare domain, echo URL, post-JS readiness selector,
optional limits, and fixed `127.0.0.1` group-port profile (2–20 unique country
codes, up to 50 ports) in one local JSON file (`region-run-plan/1`) without
secrets, file paths, or `confirm_owner`:

~~~json
{
  "schema": "region-run-plan/1",
  "url": "https://app.your-site.example/checkout",
  "domain": "app.your-site.example",
  "echo_url": "https://echo.your-site.example/ip",
  "ready_selector": "#checkout-ready",
  "ready_text": "Checkout Ready",
  "ready_state": "visible",
  "owner_meta": "site-owner-check-1",
  "profile": {
    "schema": 1,
    "host": "127.0.0.1",
    "ports": [
      {"name": "de-edge", "port": 8901, "country": "DE"},
      {"name": "us-edge", "port": 8902, "country": "US"}
    ]
  },
  "limits": {
    "samples": 1,
    "echo_timeout_s": 10.0,
    "timeout_s": 15.0,
    "total_timeout_s": 180.0,
    "max_requests": 40,
    "delay_ms": 250,
    "channel": "chrome",
    "batch_size": 50,
    "slow_ms": 3000,
    "max_age_seconds": 3600,
    "max_gap_seconds": 1800
  }
}
~~~

Without `--confirm-owner`, `region-run` performs an **offline preview** with
zero network requests (`network_requests_made: 0`, `ready: false`), validating
the plan, optional `--country-db`, `--data` (`group-ports.json`), and `--cafile`,
and reporting fixed slots, limits, and worst-case request cost:

~~~sh
proxy-workbench region-run --plan plan.json \
  --country-db "<data folder>/geoip/dbip-country-lite.csv.gz" \
  --data "<data folder>"
~~~

Pass `--confirm-owner DOMAIN` (matching the plan's `domain` exactly) and
`--country-db FILE` to run the live check. It verifies each fixed port via
`region_qa.RegionVerifier`, opens the browser (`browser_check`) **only** for
verified ports sequentially in a fresh isolated context per port, binds every
batch in memory through `region_report.RunAdapter`, and returns the
`region-report/1` summary. Nothing is written to disk unless you pass `--output`
(which writes a new `0600` file):

~~~sh
proxy-workbench region-run --plan plan.json \
  --country-db "<data folder>/geoip/dbip-country-lite.csv.gz" \
  --confirm-owner app.your-site.example \
  --data "<data folder>" --format json --output region-report.json
~~~

No automatic port/country substitution, refusal bypass, or user simulation is
performed; errors, early stops, or zero verified countries never succeed.

The [browser origin restriction](browser-check.md) also covers browser
connectivity checks that can be triggered by an untrusted TLS certificate.
Each browser context can reach only its confirmed HTTPS host and port.
The preceding echo check uses the explicitly named echo URL.

## Follow redirects between your own sites

The default plan stays on one origin. For a link that leads through several
sites you operate, add the following field to the plan above. Use your own
servers and manually selected personal exits. Replace the four placeholders
with the actual public IPv4 addresses of the servers you operate. Get those
addresses from your deployment configuration. They are required even if
two sites share an address.

~~~json
{
  "owned_chain": {
    "targets": [
      "https://links.your-site.example/checkout",
      "https://store.your-site.example/cart",
      "https://store.your-site.example/cart-de"
    ],
    "pins": {
      "app.your-site.example": "START_IPV4",
      "links.your-site.example": "LINKS_IPV4",
      "store.your-site.example": "STORE_IPV4",
      "echo.your-site.example": "ECHO_IPV4"
    }
  }
}
~~~

The plan's original `url` is the starting page. List 1–20 additional exact
destinations across 2–6 page hosts including the start. Include any allowed
same-site redirect destinations. The server chooses among these pages.
The check never walks the list itself. Use lowercase ASCII hostnames,
HTTPS on the implicit port 443, and an explicit path starting with `/`.
Use letters, digits, dot, underscore, tilde, hyphen and slash in paths.
Simple queries can also use `=`, `&` and `+`. Avoid secrets. No fragments,
encoded characters, dot segments, credentials, wildcards or duplicate pages.
The same URL rules apply to the start and echo. List each host in `pins`
exactly once including echo. The local group must permit the pinned IPs.
An IP pin prevents a DNS change at the exit from changing the destination.
TLS still checks the hostname. This measures a particular server and can
give different results from a site using location-dependent DNS.

Use the [group setup below](#monitor-redirects-continuously). Preview
offline first. Replace the four IPv4 placeholders in the live command with
the addresses from your plan.

~~~sh
proxy-workbench region-run --plan plan.json --data DATA --viewport mobile

proxy-workbench region-run --plan plan.json --data DATA --viewport mobile \
  --country-db DATA/geoip/dbip-country-lite.csv.gz \
  --confirm-owner app.your-site.example --confirm-own-exits \
  --confirm-echo-owner echo.your-site.example \
  --confirm-chain app.your-site.example=START_IPV4 \
  --confirm-chain links.your-site.example=LINKS_IPV4 \
  --confirm-chain store.your-site.example=STORE_IPV4 \
  --confirm-chain echo.your-site.example=ECHO_IPV4 \
  --watch checkout-mobile --interval-minutes 30 --runs 3
~~~

Use `--viewport desktop` and a new folder for the desktop run. For a single
measurement, replace the last line with `--output site.json`. To get two saved
runs without the watch directory, use `--output site.json --runs 2 --interval-minutes 30`.
All three modes use JSON and automatically include a private trace.
Review the whole plan before confirming ownership. These flags declare
control, and the optional owner meta marker checks the final page.

Only main-document HTTP 301, 302, 303, 307 and 308 can advance the chain.
Every hop opens a fresh [isolated context](browser-check.md) without
cookies or a referrer from the preceding page. This also applies to same-site
hops. Flows that depend on session continuity may fail. Redirects of page
resources are blocked. The five-redirect limit, request cap and time
budget are shared across the entire visit. An unlisted target produces
`unapproved_redirect` and ends repetition. A redirect instruction never
authorizes clicks, forms, script navigation or third-party offers.

In the report viewer, `h1.p1` identifies the starting page. Number the
remaining pages from 2 in target order and the hosts in order of first
appearance. Here `h3.p4` means the store's `/cart-de` page. Read the status
between successive pages. Each slot's `browser.chain_final` gives the last
page attempted, its filtered path, HTTP status, outcome code and
`break_step`. A blocked redirect stops at the issuing step. A connection
failure on the next visit has its own step and may have no HTTP status.
Skipped visits have no final page. Hostnames, IPs and query values stay
out of the report. Different declared pages keep separate IDs even when
their paths are identical. Compare only reports from the same schedule.
`--confirm-same-page` cannot override the binding of this list.

### Reproduce a two-cycle watch on loopback

From a source checkout with the test dependencies, Playwright and Chrome,
run the following command on macOS or Linux.

~~~sh
PROXY_WORKBENCH_TEST_CHROME=1 python3 -m unittest -v tests.sites.regions.test_region_watch151
~~~

The test runs the CLI against two temporary group listeners on
`127.0.0.1`. Both serve HTTPS locally and never forward traffic. A synthetic
country database and echo service provide DE and FR observations. The
test passes a temporary CA to the echo client and trusts the temporary
server key only in the Chrome processes it starts. System trust and host
settings stay unchanged. The interval is simulated.

Both countries first reach the approved store page after HTTP 302. In
cycle 2, DE receives another approved URL with the same path and a different
query. The comparison marks the change at step 1 using the page ID. In FR
the store returns HTTP 307 to an unlisted site. The watch records
`unapproved_redirect` at step 2 and `stop: policy` without contacting that
site or starting cycle 3. Exit 1 from the watch is expected. The test
replays the comparison offline and checks that hostnames, addresses and
query values are absent from the saved reports and progress events.
A successful test prints `OK`.

## Inspect redirects and repeat a run

To check a responsive layout, inspect the same-origin redirects and estimate
traffic for two runs without sending requests, use the local preview.

~~~sh
proxy-workbench region-run --plan plan.json --viewport phone \
  --trace-redirects --runs 2 --interval-minutes 30
~~~

For a live comparison of your own site, add `--confirm-owner` with its exact
domain, `--country-db` with the local database and `--output site.json`.
Each run verifies country evidence again. The CLI writes `site.json`, then
waits 30 minutes after completion before saving `site-02.json`. The process
must remain running. It creates no background service. Stop with Ctrl+C.
Completed reports remain on disk. Existing files are never replaced.

The limits are 2–24 runs and 15–1440 minutes between runs. Repeats require
JSON. A changed declaration or file collision stops the sequence. A refusal,
unconfirmed country, untrusted certificate or rejected cross-origin redirect
also stops repetition. Each report has a separate run ID. The viewport is
part of the binding, so a phone layout cannot silently join a desktop run.

A [redirect trace](browser-check.md) contains selected relative paths. Do
not publish the report before reviewing them. The viewer shows the chain
and HTTP status for each region. It does not navigate to the paths.

## Choose the input device

For a narrow desktop window, keep `--viewport phone`. For a page that
changes its layout or navigation based on touch support, pass
`--viewport mobile` in the preview and the approved command. The latter
sets a 390 × 844 screen, 3× pixel density and mobile viewport handling in
Chromium. Neither option changes the User-Agent or simulates a cellular
network. To compare mobile runs, choose the same mode for every country
and use a new watch directory. Mixing modes invalidates the comparison.

## Monitor redirects continuously

Use `region-run --watch NEW_DIR` to capture a trace on every run and compare
it automatically with the preceding run. This mode runs in the foreground
and can be supervised as a single process. Leave automatic restart disabled
so that a refusal or a changed configuration ends the schedule.

1. Copy [region-watch.json](../../examples/region-watch.json) to `plan.json`.
   Set your own exact HTTPS site, link, readiness selector, echo URL and
   country ports. Use the lowercase ASCII hostname in the echo URL. Your
   echo should return the client IP. Keep secrets out of both URLs.
2. In [Group ports](../gateway/group-ports.md), use a manual selection of your own
   exits for each country and start the selected ports. The data folder
   must contain the matching `group-ports.json`. A country filter alone
   is insufficient. The command checks saved member IDs and destination
   policy before each cycle and browser batch. Ownership is your declaration.
   The country check samples the exit via echo. A rotating endpoint can
   still change IP between the echo and the browser visit.
3. Choose `--viewport desktop`, `--viewport phone` or `--viewport mobile`.
   The phone setting changes the layout size only. The browser keeps its
   user agent. The default plan follows HTTP redirects only within the
   confirmed HTTPS origin. It never clicks links, submits forms or follows third-party offers.

Preview the per-cycle request budget offline. Use a new directory name in
an existing private folder. Preview leaves the directory absent.

~~~sh
proxy-workbench region-run --watch offer-phone --interval-minutes 30 \
  --plan plan.json --data DATA --country-db DATA/geoip/dbip-country-lite.csv.gz \
  --viewport phone
~~~

For live monitoring, repeat both real hostnames and explicitly confirm
control of the selected exits. Keep the command running.

~~~sh
proxy-workbench region-run --watch offer-phone --interval-minutes 30 \
  --plan plan.json --data DATA --country-db DATA/geoip/dbip-country-lite.csv.gz \
  --viewport phone --confirm-owner app.your-site.example \
  --confirm-echo-owner echo.your-site.example --confirm-own-exits
~~~

The first cycle starts immediately. The next starts 15–1440 minutes after
the previous one finishes. Missed intervals never queue up. By default
there is no end date or total request cap. Add `--runs 3` for exactly three
cycles at most (1–24). Each cycle reloads the country database, verifies
the countries and checks the plan against the original. The same stop
conditions apply as for bounded repeats. The process leaves existing files
intact and never prunes history. Monitor free space.

- Open `offer-phone/run-000001.json` in the desktop viewer. Every run gets
  its own numbered report. The last allowed redirect destination identifies
  the expected landing path. Check the HTTP result to see if it responded.
- `offer-phone/changes-000002.json` compares cycles 1 and 2, then
  `changes-000003.json` compares 2 and 3. Each pair uses local run numbers
  1 and 2 and its own path aliases. Compare the `change` field across
  progress events instead of matching aliases from different pairs.
- Standard output emits one JSON line (`region-watch/1`) per completed
  cycle. It includes the cycle number, viewport, country observations,
  redirection steps, final resource alias, status, failure step, changes
  and `review_required`. An unverified or conflicting observation carries
  an issue instead of a guessed chain. The first cycle has no comparison.

For a graceful stop, create an empty file named `STOP` in the output
directory, for example `touch offer-phone/STOP` in another terminal. An
active cycle finishes first. While waiting, the process checks every five
seconds. Exit 0 means no review was needed, 1 means at least one cycle or
comparison needs review, and 2 means invalid input or a processing error.
Ctrl+C interrupts immediately (130). To change the interval, layout or plan,
stop the process and start a fresh watch in a new directory. Each watch
uses an independent page binding.

## Compare redirects across saved runs

Supply 2–24 trusted `region-report/1` files in chronological order. This
command works offline. It sends no requests and opens no browser.

~~~sh
proxy-workbench region-report --compare site.json site-02.json --format text
proxy-workbench region-report --compare site.json site-02.json site-03.json --output changes.json
~~~

Use `--trace-redirects` when capturing the runs. In a single traced schedule
the page identifier now uses one random key held in memory. Each run keeps
a separate run ID. Independent schedules and older files can have different
page IDs. Only add `--confirm-same-page` after independently checking that
the reports used the same target and readiness checks. This declaration
appears as `page_binding: operator_confirmed`. The viewport and slow threshold
must match even with this flag. Reports must be linked, with distinct run IDs.

Read `countries[].history` in input order. Each redirect records its HTTP
status and two path aliases, such as `p1` and `p2`. The same path uses the
same alias across countries within this comparison. The final row records
the observed HTTP status, browser outcome, country verdict and the step
where a failure occurred. The resource is the last redirect destination
or `start` for a direct response. The comparison never prints paths,
operator labels, file names or run IDs. Paths are compared as saved.
Query strings and fragments are absent from the source trace. Ordinary traces
cannot distinguish query-only changes. Owned chains also compare the approved
page IDs and therefore distinguish separate entries with identical paths.

`countries[].changes` compares each adjacent pair of runs. A change followed
by a recovery remains visible. Check `first_different_step` and `steps`
for added or removed hops, changed HTTP codes, changed routes and the
final result. Conflicting traces within one country are `ambiguous`.
Missing, unverified or stale observations are `incomplete`. Redacted paths
cannot establish equality, but a visible status change still counts.
The saved freshness flag describes conditions at capture time.

Exit 0 means every observed chain remained the same and all countries
were open throughout. Exit 1 indicates changes, missing evidence or a
run that needs review. Exit 2 indicates invalid or incompatible inputs.
Use `--output` to create a new private file. Existing files are preserved.

## Review the report in the desktop app

In **Results → Site availability by country**, open the JSON report
saved by `region-run` or `region-report`. This viewer reads the file in
the tab without uploading it or launching another test. It accepts a
single `region-report/1` file of up to 256 KiB. It shows the report time,
slow threshold, outcome, number of verified ports, HTTP statuses and
latency for each country. The displayed times describe the saved run.
For a country with several successful ports, latency is the slowest
measured slot. Inconsistent totals and unlinked success claims are
rejected. Only load reports you trust. Consistency does not prove origin.

The plan file is limited to 64 KiB. The country database must be a regular
CSV or CSV.GZ file up to 64 MiB with at most 256 MiB of decoded data,
1 MiB per physical line and 2 million ranges. A preview sends no requests.
A live run contacts the echo service and your site. The preview's time
estimate excludes connection setup, local processing and browser startup.

## Manual / multi-artifact workflow (`region-report`)

Use `proxy-workbench region-report` to compare 2–20 countries from already-saved
local runs of [regional verification](../development/regional-qa.md) and a
[browser readiness check](browser-check.md). The `region-report` command reads
local files. It does not open a browser, make a request or switch ports.

### Save a linked run in Python

Capture geography first. Keep the same local group ports and the same browser
configuration for the entire run. The profile, country database and echo service
are described in [Regional QA](../development/regional-qa.md). Use only your own HTTPS site,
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

### Read the result (`region-report`)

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

Для переходов между своими сайтами добавьте в план
[`owned_chain` по примеру выше](#follow-redirects-between-your-own-sites).
В `targets` укажите от 1 до 20 точных HTTPS-адресов назначения, включая
разрешённые переходы внутри сайта. Всего допустимо 2–6 доменов страниц
вместе со стартовым. В `pins` укажите публичный IPv4 каждого сервера,
включая начальный и эхо-сервис. Нужны имена в нижнем регистре ASCII,
явный путь и стандартный HTTPS без указания порта. Используйте только свои
серверы и вручную выбранные личные выходы.

Сначала откройте предпросмотр без подтверждений. Для запуска укажите
`--data`, базу стран, `--confirm-owner`, `--confirm-echo-owner`,
`--confirm-own-exits` и отдельный `--confirm-chain ДОМЕН=IPv4` для каждого
имени. Пример выше выполняет до трёх проверок на мобильной вёрстке.
Для компьютера выберите `--viewport desktop` и новую папку. Для разовой
проверки замените строку с `--watch` на `--output site.json`.

В этом режиме JSON автоматически включает цепочку. Метка `h1.p1`
обозначает старт. Номера доменов идут по первому появлению в плане,
номера страниц — по списку после старта. В `browser.chain_final` видны
последняя страница, путь, статус HTTP, код результата и шаг обрыва.
Неразрешённый адрес останавливает переход и расписание. На каждый шаг
создаётся новый контекст без переноса cookies. Приложения с общей сессией
могут работать иначе. Лимит в пять переходов, время и число запросов общие
для всего визита. Сравнивайте отчёты только из одной серии.

[Локальный тест двух циклов](#reproduce-a-two-cycle-watch-on-loopback)
запускает Chrome и два временных HTTPS-сервера на `127.0.0.1`. В нём
проверяются изменение только параметра запроса для DE и остановка перед
неподтверждённым сайтом на втором шаге для FR. В этом примере код возврата
наблюдения 1 ожидаем. Успешная проверка выводит `OK`.

Для узкого окна выберите `--viewport phone`. Чтобы учесть сенсорный ввод,
плотность экрана 3× и мобильную разметку страницы, укажите `--viewport mobile`
и при предварительном просмотре, и при запуске. Для каждого режима нужна
своя папка наблюдения. Браузер сохраняет свой User-Agent. Отчёт не
подтверждает поведение приложения на физическом телефоне.


Штатная команда `proxy-workbench region-run` запускает проверку своего HTTPS-сайта
по одному локальному JSON-плану (`--plan FILE`) для 2–20 явно заданных стран и
фиксированных локальных портов групп (`127.0.0.1`). Без `--confirm-owner`
выполняется только офлайн-предпросмотр без сетевых запросов (показывает
готовность, слоты, ограничители и оценку числа запросов). С флагом
`--confirm-owner DOMAIN` и базой стран `--country-db FILE` команда проверяет
страну каждого порта, открывает страницу в браузере только по подтверждённым
слотам, связывает батчи в памяти через `RunAdapter` и возвращает анонимную
сводку `region-report/1` (на диск ничего не пишет, кроме явно указанного
`--output`).

Команда `proxy-workbench region-report` читает уже сохранённые артефакты
офлайн. Обычные выгрузки браузера не содержат сведений о соответствии портов
странам — связывайте их в памяти до сохранения.

В разделе **Результаты → Доступность сайта по странам** выберите отчёт JSON
из `region-run` или `region-report` размером до 256 КиБ. Вкладка разбирает его
локально. На экране видны время отчёта, порог задержки, подтверждённые порты,
HTTP-статусы и результат проверки страницы по каждой стране. Отсутствие метки
указывает на отличие страницы от заданного условия. Причиной может быть
и задержка при загрузке. Закрытие панели убирает результаты с экрана.

Для проверки мобильной вёрстки укажите `--viewport phone`. Размер области
содержимого составит 390 × 844. Флаг `--trace-redirects` добавляет к JSON
цепочку переходов главной страницы в пределах подтверждённого сайта. Пути
могут содержать личные данные. При `--runs 2 --interval-minutes 30` второй
запуск начнётся через полчаса после завершения первого. Для запуска с сетью
нужны подтверждение домена, база стран и новый файл результата.

Для непрерывной проверки используйте [пример плана](../../examples/region-watch.json)
и команды из раздела [Monitor redirects continuously](#monitor-redirects-continuously).
В каждой группе вручную выберите свои выходы и запустите порт. Укажите
`--data`, точные имена своего сайта и эхо-сервиса и `--confirm-own-exits`.
Сочетание `--watch offer-phone --interval-minutes 30` включает сбор цепочек
и автоматическое сравнение соседних запусков. Вариант `phone` меняет
размер окна, сохраняя User-Agent браузера.

Пока команда работает, она сохраняет в новой папке файлы `run-000001.json`,
`run-000002.json` и сравнение `changes-000002.json`, затем продолжает нумерацию.
Параметр `--runs 3` ограничит серию тремя циклами. Без него расписание
действует до остановки или ошибки, старые файлы остаются на диске.
Чтобы завершить текущую проверку и остановиться, создайте пустой файл
`offer-phone/STOP`. Для немедленного прерывания нажмите Ctrl+C.

Сравните сохранённые повторы без сетевых запросов командой
`proxy-workbench region-report --compare site.json site-02.json --format text`.
В каждой стране видны изменения маршрута и кодов по шагам, итог и место
обрыва. Вместо путей выводятся метки. Для старых отчётов с разными
идентификаторами страниц используйте `--confirm-same-page` только после
сверки исходного адреса и условий проверки.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
