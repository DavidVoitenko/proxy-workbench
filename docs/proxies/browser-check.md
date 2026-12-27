# Optional Browser Check for Your Own HTTPS Page

`proxy_workbench.sites.browser_check` is an optional Playwright CLI that checks one JavaScript-rendered HTTPS page of a site **you own** through 1–50 explicitly selected `127.0.0.1` Workbench group ports.

The operator explicitly declares ownership of one domain. Repeating the domain confirms intent. Independent ownership verification requires a marker such as the optional site meta tag. The checker uses browser TLS verification and never discovers or rotates remote proxies.

## Safety and Isolation Guarantees

- **Explicit ownership and single origin:** You must specify `--url` (`https://`), the single bare `--domain` (exact host match, no subdomains), and repeat the exact domain in `--confirm-owner`. Optionally pass `--owner-meta` to require a matching `<meta name="proxy-workbench-owner" content="...">` element on the page.
- **DOM readiness** — `--ready-selector` (with optional `--ready-text` and `--ready-state visible|attached`) waits for an element inside the document body. Choose a marker that your application creates or updates after rendering. A marker already present in the initial HTML can also match. Header and root elements cannot satisfy the check.
- **1–50 explicit `127.0.0.1` ports only:** Pass 1–50 ports with `--port` (`PORT` or `127.0.0.1:PORT`) or `--profile` (same `127.0.0.1` profile schema as [regional-qa.md](../development/regional-qa.md)), optionally cross-checked against `group-ports.json` via `--data`. Remote proxy URLs and credentials are rejected.
- **Fresh isolated context per port:** Each port uses a new ephemeral Playwright browser context (`ignore_https_errors=False`, `accept_downloads=False`, `service_workers="block"`, empty permissions) — never personal profiles or persistent storage.
- **Strict request & response blocking:** The checker allows bodyless GET and HEAD requests to the confirmed origin. It blocks other HTTP methods, further scripted navigations, third-party requests, subframes, downloads, WebSockets and cross-origin redirects. Every redirect hop counts toward the request budget and at most five are allowed.
- **Minimal sequential load & immediate stop:** Ports run sequentially with bounded timeouts (`--timeout`, `--total-timeout`), a per-port request cap (`--max-requests`), and an inter-port pause (`--delay-ms`). The checker skips remaining ports after `429`, `401`/`403`/`407`/`451` (including a response from a page resource), proxy authentication or tunnel failure, ownership meta mismatch or invalid selector. A refused response cannot trigger further requests. Requests already in flight may have reached the server.
- **Default output.** Reports contain counts, HTTP and DOM status, latencies and fixed reason codes. Paths are omitted unless you request a redirect trace.

## Inspect a redirect chain

The standalone command always stays on the confirmed origin. For a chain
between sites you operate, use the [owned page list in region-run](region-report.md#follow-redirects-between-your-own-sites).
That mode requires a public IPv4 pin per hostname, including echo, and
confirmation of the selected personal exits. Chromium never follows a
cross-origin redirect itself. The check blocks the redirect response,
closes the old context and tunnel, and opens an exact approved page in a
new context. This keeps cookies, storage and request headers separate.
Only the final page is checked for DOM readiness and optional ownership
metadata. The page request budget covers all hops. These extra options are
available only through `region-run`.

Add `--trace-redirects` when testing a page you control. Each result gets
a `redirects` list of main-document responses. An entry records the HTTP
status, the current path and the next path. A null destination means the
target could not be accepted, for example when it left the confirmed
origin. The next path describes the redirect instruction. A timeout or
request limit can stop the run before that page answers. Use the slot's
HTTP status, readiness verdict and failure code to see how the run ended.

The trace excludes subresources, origins, query strings, fragments and
credentials. Long, encoded and some sensitive-looking paths collapse to
`/[redacted]`. Even short paths can contain private information. Keep
these reports private. Capturing a trace adds no requests. The existing
redirect, TLS and request limits still apply.

Use `--viewport phone` for a 390 × 844 CSS pixel viewport, or leave
`--viewport desktop` as the default. The checker uses the installed
browser's identity. This tests responsive layout and cannot reproduce the
network or browser of a physical phone.

Use `--viewport mobile` for a 390 × 844 screen with a pixel ratio of 3,
touch input and mobile handling of the page's viewport metadata. The
[Playwright context](https://playwright.dev/python/docs/api/class-browser#browser-new-context)
keeps the installed browser's User-Agent. This mode exercises touch-aware
layouts without claiming the run came from physical hardware. Keep a
separate report history for each display mode.

## Browser-initiated network checks

Chrome can attempt a connectivity check of its own when a page has a
certificate error. Such requests may occur outside the page's ordinary
request events. Each HTTPS check creates a temporary listener on
`127.0.0.1` for the duration of one browser context. It accepts only a
CONNECT request for the confirmed hostname and HTTPS port, sends a new
CONNECT header to the chosen local group, then relays the encrypted bytes
after a successful tunnel response. Plain HTTP and connections to other
hosts are refused before contacting the group. Browser TLS verification
stays enabled. Closing the check closes the temporary port and its streams.
This restriction is local to the check. It does not configure the system
proxy or isolate other applications on the device.

A page that creates a WebSocket receives a close event without a
connection to the server or a simulated open event. The DOM check keeps
running within the same per-port timeout.

## Optional Playwright Setup (Manual Only)

Playwright is **not** a runtime dependency of Proxy Workbench and is never installed automatically. The installed binding must provide `BrowserContext.route_web_socket`. If missing, the CLI exits with `2` and prints these manual steps:

```sh
python -m pip install playwright
# Either use installed Google Chrome (--channel chrome, default), or install Chromium:
python -m playwright install chromium
```

## Invocation

```sh
python -m proxy_workbench.browser_check \
  --url https://shop.your-site.example/app \
  --domain shop.your-site.example \
  --confirm-owner shop.your-site.example \
  --ready-selector "#app-ready" \
  --ready-text "Ready" \
  --port 8901 --port 8902 \
  --data "<data folder>" \
  --output browser-check.json
```

The main CLI command is `proxy-workbench browser-check ...` (`_parser()` and `main(argv=None)`).

### Options

| Option | Default | Description |
| --- | --- | --- |
| `--url` | required | Exact `https://` page URL to check (no credentials or fragment). |
| `--domain` | required | Single bare allowed domain (exact host match, no subdomains). |
| `--confirm-owner` | required | Must repeat `--domain` to confirm ownership. |
| `--ready-selector` | required | CSS selector awaited after JS renders (header/title selectors refused). |
| `--ready-text` | none | Optional non-empty text required inside `--ready-selector`. |
| `--ready-state` | `visible` | DOM wait state: `visible` or `attached`. |
| `--owner-meta` | none | Optional expected `<meta name="proxy-workbench-owner">` content. |
| `--port` | — | Explicit `127.0.0.1` port (`PORT` or `127.0.0.1:PORT`), 1–50 times. |
| `--profile` | — | JSON profile of 1–50 `127.0.0.1` ports (alternative to `--port`). |
| `--data` | none | Optional Workbench data directory to validate ports against `group-ports.json`. |
| `--timeout` | `15` | Per-port timeout in seconds (`1..60`). |
| `--total-timeout` | `180` | Overall browser startup and check budget in seconds (`5..600`). |
| `--max-requests` | `40` | Max allowed same-origin requests including redirects per port (`1..100`). |
| `--delay-ms` | `250` | Pause between ports in milliseconds (`0..5000`). |
| `--channel` | `chrome` | Browser channel: `chrome` or `chromium`. |
| `--output` | stdout | Write JSON to a new regular file (`0600`, refuses symlinks/existing files). |

## Report Schema (`browser-check/1`)

Exit codes: `0` when all requested ports pass without early stop, `1` when any port fails/refuses/skips, `2` for invalid arguments/configuration or missing Playwright/browser.

Startup and navigation share the overall time budget. Browser process teardown can add time. The `config.tls_verified` flag identifies the HTTPS verification policy. For individual outcomes inspect each slot in `results`.

- `status`: `ok`, `failed`, `refused`, or `skipped`
- `code` / `reason`: static code such as `ok`, `port_closed`, `tls_failed`, `navigation_timeout`, `dom_timeout`, `third_party_redirect`, `download_blocked`, `rate_limited`, `service_refused`, `ownership_unverified`, `stopped_after_rate_limit`, `stopped_after_refusal`, `total_timeout`
- `http`: `{"reached": bool, "ok": bool, "status": int|null, "latency_ms": int|null}`
- `dom`: `{"checked": bool, "ready": bool, "latency_ms": int|null}`
- `latency_ms`, `network_error`, `timed_out`
- `blocked`: counters for `third_party`, `method`, `iframe`, `download`, `redirect`, `websocket`, `request_limit`

## Offline Tests

Unit tests run completely offline:

```sh
pwb_test tests.sites.test_browser_check
```

Opt-in real Chrome loopback tests (synthetic non-forwarding `127.0.0.1` fixtures only, zero external DNS or network requests):

```sh
PROXY_WORKBENCH_TEST_CHROME=1 "$P100/clients-venv/bin/python" -B "$OUT/offline.py" tests.sites.test_browser_check
```

The plaintext fixture rejects every CONNECT locally with HTTP 403. Its
page request log excludes Chrome's own connectivity probe to
`www.google.com:443`. Unexpected tunnel attempts, including preconnects to
the test domains, still appear in the log. The HTTPS test checks that
only the confirmed authority reaches the group.

## Кратко по-русски

Для переходов между своими доменами используйте
[список разрешённых страниц в region-run](region-report.md#follow-redirects-between-your-own-sites).
У отдельной команды `browser-check` сохраняется ограничение одним сайтом.
В режиме списка каждый шаг открывается в новом контексте с проверкой TLS
по имени и подключением через группу к заданному публичному IPv4. Cookies
и заголовки предыдущей страницы не переносятся. Готовность DOM и метатег
проверяются на конечной странице.

`proxy_workbench.sites.browser_check` — самостоятельная опциональная CLI-проверка одной JS-страницы **собственного** HTTPS-сайта через 1–50 явно выбранных локальных портов групп на `127.0.0.1` (через Playwright/Chrome без автоустановки и без новых runtime-зависимостей).

- Требует `https://`, точный единственный домен (`--domain`), явное подтверждение владения (`--confirm-owner`, опционально `--owner-meta`) и признак готовности DOM после выполнения JS (`--ready-selector`, `--ready-text`, `--ready-state`); заголовки страницы (`title`, `head` и т.п.) запрещены.
- Для каждого порта создаётся свежий изолированный контекст без личных профилей; проверка TLS всегда включена; допускаются только GET и HEAD без тела в пределах одного источника. Блокируются сторонние обращения, `iframe`, загрузки, WebSocket и сторонние редиректы. Отказ сервиса (`401`/`403`/`407`/`451` или `429`) даже на запрос ресурса страницы останавливает проверку. Переходы по разрешённым редиректам расходуют общий лимит запросов порта.
- При попытке открыть WebSocket страница получает событие `close` без соединения с сервером и без имитации события `open`. Проверка DOM продолжается в пределах исходного тайм-аута порта.
- Выбирайте элемент внутри `body`, который появляется или обновляется после отрисовки. Совпадение со статическим HTML само по себе не доказывает выполнение JavaScript. Повтор домена означает заявление о владении. Проверка метатега включается отдельно.
- Отчёт и ошибки выводятся в строго анонимном JSON (только статусы HTTP/DOM, задержки, счётчики блокировок и фиксированные коды причин — без URL, доменов, портов, путей, селекторов, тел ответов и секретов).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
