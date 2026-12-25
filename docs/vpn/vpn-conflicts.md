# Check route conflicts before a VPN installation

Review possible conflicts with another VPN, overlapping subnets or the
system proxy before installation. Choose a saved file or request a one-time
local route check. Neither mode changes settings or sends network requests.

## Check the current routing table

```sh
python -m proxy_workbench vpn-conflicts --local
python -m proxy_workbench vpn-conflicts --local --json
python -m proxy_workbench vpn-conflicts --local --lang ru
```

Only `--local` reads current routes and, on Windows, checks active Remote
Access VPN connections. It cannot be combined with a file,
`--format`, `--data-dir` or `--guidance`. It reads neither the system proxy
nor saved Workbench settings. The command needs no supplied addresses,
paths or command options.

| Platform | Read-only source |
| --- | --- |
| Linux | `/proc/net/route` and, when present, `/proc/net/ipv6_route` in the current network namespace. The report uses the neutral `records` format. |
| macOS | `/usr/sbin/netstat -rn` with numeric addresses. |
| Windows | `route.exe print` from the directory returned by `GetSystemDirectoryW`, with name resolution off. Built-in Remote Access (RAS) and IP Helper APIs read active VPN and interface information. |

The two system commands use fixed arguments, no shell and a five-second
timeout. The report excludes raw output, error messages, addresses and
interface names. Input is limited to 2 MiB and 20,000 routes. If the
table is unavailable or malformed, the command returns `invalid_input`
with exit code 3. Use a saved export for a second opinion.

The local report always has `complete: false`. There is no installation
plan or system proxy snapshot, and the Linux files can omit policy routes.
A conflict signal still takes precedence. Route shape alone cannot
identify a running VPN application or establish that a tunnel is safe to enable.

### Windows active VPN and route evidence

Run `vpn-conflicts --local` or explicitly confirm the local route check
in the Desktop VPN preview. The check is on demand. It does not dial,
disconnect, change settings, read a saved phonebook or contact a remote
service. Opening the preview alone and analyzing a saved file do not
read live connections.

The Windows reader calls `RasEnumConnectionsW` and checks connected VPN
state with `RasGetConnectStatusW`. It compares private snapshots taken
before and after the route command. The reader allows 1.5 seconds per
snapshot and at most 256 RAS connections. An unavailable API, timeout
or changing snapshot leaves the VPN state unknown. The independent
route check still runs. Drivers outside RAS can be invisible to this list.

An exact, unique connection entry is matched locally to a PPP or tunnel
interface through IP Helper. IPv4 route rows identify an interface by
its local address. Ambiguous address ownership is rejected. IPv6 uses the
interface index. No guess is based on words in an adapter name. Connection
names, handles, phonebook locations, interface identifiers and addresses
stay out of both reports.

| Code | Interpretation and next step |
| --- | --- |
| `windows_vpn_active` | Windows confirms one or more active RAS VPNs. Read both family findings before drawing conclusions. |
| `windows_vpn_none` | No active RAS VPN was reported. Check any separate VPN client in its own window. |
| `windows_vpn_unknown` | A stable connection snapshot was unavailable. Wait for the connection to settle and repeat the check. |
| `ipv4_windows_vpn_full` / `ipv6_windows_vpn_full` | An active VPN has a default route, a pair of /1 routes or the global IPv6 prefix. A new full tunnel would claim overlapping destinations. Decide which tunnel should be primary. |
| `ipv4_windows_vpn_specific` / `ipv6_windows_vpn_specific` | Specific network routes are present. Compare planned subnets with work networks before installing. |
| `ipv4_windows_vpn_absent` / `ipv6_windows_vpn_absent` | The interface was matched in a readable address family. No qualifying network route was seen on that interface. Host-only and special-purpose routes are excluded. |
| `ipv4_windows_vpn_unmapped` / `ipv6_windows_vpn_unmapped` | The interface or route family could not be matched reliably. The presence of a route remains unknown. |

Saved route exports and older reports may omit the RAS status. Only
`windows_vpn_none` indicates that RAS reported no active VPN. If a compact
report contains an unrecognized code, repeat the local check with the
current app version and keep the code for support.

Counts refer to connections in each category. A broad route establishes
overlap with a proposed full tunnel. Actual path choice also depends on
metrics and more specific routes. On Windows a tunnel-shaped default
without connection evidence alone triggers review. A visible pair of /1
routes remains a separate structural conflict signal. Consult your
administrator before touching a managed VPN. Never remove individual
routes to silence the report.

## Check a saved file

The file mode parses the export without running system commands or reading
current network state. The optional `--data-dir` enables a comparison with
saved Workbench ports.

```sh
python -m proxy_workbench.vpn_conflicts routes.txt
python -m proxy_workbench.vpn_conflicts routes.txt --json
python -m proxy_workbench.vpn_conflicts plan.json --data-dir ./data   # also compare planned ports
python -m proxy_workbench.vpn_conflicts routes.txt --lang ru          # text summary in Russian
python -m proxy_workbench.vpn_conflicts --guidance                    # constant guidance catalog for the UI
```

The output contains only fixed codes, counts and fixed advice. It never shows interface names, addresses, hosts or file paths. The text summary follows `PROXY_WORKBENCH_LANG` (`ru` or `en`) unless `--lang` is given.

## Accepted files

Save the export yourself with the standard OS tool. `--format` selects the form explicitly. The default, `auto`, recognizes each form by its structure.

| `--format` | How to save it | Notes |
| --- | --- | --- |
| `linux-ip` | `ip route show` and, optionally, `ip -6 route show` | Put `# ipv4` and `# ipv6` header lines before each section. A section without a header is treated as IPv4, like `ip route`, unless all of its addresses are IPv6. Multipath `nexthop` lines are supported. Routes in other tables count as policy routes. Routes in the `local` table are ignored. |
| `linux-ip-json` | `ip -j route show` | One family per raw array. An envelope accepts `ipv4` and `ipv6` arrays. |
| `macos-netstat` | `netstat -rn` | The `Internet:` and `Internet6:` sections and their column headers are required. Interface-scoped routes (flag `I`) are not primary routes. |
| `windows-route-print` | `route print` | Localized headers and console code pages are accepted. Persistent routes are skipped. IPv4 rows identify the interface by its address and IPv6 rows by its index, so the families are compared separately. |
| `windows-netroute-json` | `Get-NetRoute \| ConvertTo-Json` | UTF-16 and UTF-8 files are accepted. `Store = 0` (persistent) is skipped. Metric = `RouteMetric + InterfaceMetric`. |
| `json` | Envelope v1, see below | Adds the system proxy, owner declarations and the installation plan. |

The tool rejects a line it cannot parse. In that case it reports `invalid_input` with a fixed `reason` and the line number. It never prints the line itself. The size limit is 2 MiB, at most 20,000 routes.

## Envelope v1

```json
{
  "version": 1,
  "os": "linux",
  "routes": {"format": "linux-ip", "text": "# ipv4\ndefault via 192.0.2.1 dev eth0 metric 100\n"},
  "interfaces": {"eth0": "physical"},
  "system_proxy": {"format": "linux-gsettings", "text": "org.gnome.system.proxy mode 'none'\n"},
  "plan": {"full_tunnel": true, "ipv6": "tunnel", "prefixes": ["10.66.0.0/24"],
           "ports": {"port": 0, "api_port": 8765, "gateway_port": 8899}}
}
```

- `routes`. Text forms use `{"format", "text"}`. `windows-netroute-json` uses `{"format", "items"}`. `linux-ip-json` uses `{"format", "ipv4", "ipv6"}`. The neutral form `records` lists `{"destination": "CIDR", "gateway", "interface", "metric", "type": "unicast|blocking|local", "scoped"}`. The format must match `os`.
- `interfaces` is your own statement: `tunnel`, `physical` or `unknown`. Keys are names from the export, the Windows interface address or index, or `InterfaceIndex`. A declaration overrides the structural assumption.
- `system_proxy`. `{"format": "none"}`, `records` (`entries` with `kind` `http|https|socks|pac`, `enabled`, `host`, `port`), `macos-scutil` (`scutil --proxy`), `windows-reg` (`reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings"`), or `linux-gsettings` (`gsettings list-recursively org.gnome.system.proxy`).
- `plan`. `full_tunnel` is required. `ipv6` is `tunnel`, `block`, `leave` or `unknown`. `prefixes` lists the tunnel subnets you plan to use. `ports` lists the Workbench local ports. Without `--data-dir` only the planned numbers are compared with each other. With `--data-dir`, [port diagnostics](../gateway/port-diagnostics.md) also reads the three saved settings files.

Unknown fields and duplicate JSON keys invalidate the input.

## Reading the report

Each finding has a `basis`:

| `basis` | Meaning |
| --- | --- |
| `evidence` | Visible in the supplied data or declared by you, for example two `/1` routes on one interface or the same subnet on two interfaces. |
| `assumption` | An inference from the route structure. For example, an interface holding a `/1` pair, `2000::/3` or a default route without a gateway *looks like* a tunnel. PPPoE and some mobile links look the same. Adapter names are never used. |
| `missing` | Data for a check is absent: no plan, no IPv6 routes, no system proxy, no metrics, no `ip rule` export. |

Main codes (`ipv4_` / `ipv6_` prefix): `split_default`, `half_split`, `multiple_defaults`, `default_metric_tie`, `tunnel_like_capture`, `declared_tunnel_capture`, `competing_tunnel_defaults`, `blocking_default`, `policy_table_default`, `pinned_host_routes`, `duplicate_prefixes`, `overlapping_prefixes`, `planned_prefix_overlap`. Also `ipv6_plan_unknown`, `ipv6_bypass_planned`, `system_proxy_remote`, `system_proxy_local_other`, `system_proxy_workbench_port`, `system_proxy_port_clash`, `system_proxy_auto`, `local_port_duplicate`, `saved_port_conflict`.

| Exit | `verdict` | Meaning |
| --- | --- | --- |
| 0 | `no_conflict_observed` | No signal in complete data. This is not a guarantee. |
| 1 | `conflict_signal` | At least one finding conflicts with the plan, for example another full tunnel. |
| 2 | `incomplete` | No conflict or warning, but data is missing (`complete: false`). |
| 3 | `invalid_input` | The file does not match a supported form. |
| 4 | `review_needed` | Warnings only. Review them before installing. |

To resolve a conflict, disconnect or uninstall the other VPN client through its own settings, pick a free tunnel subnet, or change the planned ports. This tool does not change routes.

## Explanations and next steps

The text summary explains every finding in plain language:

- the area and a short title, for example "Another VPN or tunnel: Another tunnel captures all IPv4 traffic with a /1 route pair";
- `Seen`: what the export shows, with counts only;
- `Why it matters`: the cause;
- `What to do`: safe steps, followed by a hint for the OS of the export (Windows, macOS or Linux);
- `Code for support`: the finding code, kept only as a reference.

An `invalid_input` result is explained the same way: what is wrong with the file, the line number when known, and how to save a new export. The line itself is never printed.

The steps never ask you to work around blocking, to turn off an antivirus, parental control or corporate security tools, or to delete another client's routes by hand. A work VPN or a proxy set by an administrator should be changed only with the administrator's consent.

`--lang ru|en` selects the language of the text summary. It does not change `--json`: the JSON report keeps its v1 contract, including `summary` and `advice` in the language of `PROXY_WORKBENCH_LANG`.

### Guidance catalog for the UI

`--guidance` (or `guidance_catalog()` in Python) prints one JSON object of fixed texts and does not need a file:

```json
{
  "version": 1,
  "languages": ["ru", "en"],
  "categories": [{"id": "other_vpn", "ru": "...", "en": "..."}],
  "findings": {"ipv4_split_default": {"category": "other_vpn", "os_hint": "vpn_settings",
                                      "ru": {"title": "...", "cause": "...", "steps": ["..."]},
                                      "en": {"title": "...", "cause": "...", "steps": ["..."]}}},
  "reasons": {"invalid_metric": {"category": "input", "os_hint": "route_export", "ru": {}, "en": {}}},
  "os_hints": {"vpn_settings": {"windows": {"ru": "...", "en": "..."}, "macos": {}, "linux": {}}},
  "verdicts": {"conflict_signal": {"ru": "...", "en": "..."}}
}
```

`findings` lists every code the check can report, `reasons` every `invalid_input` reason plus `unknown` for a reason the UI does not know yet. Append `os_hints[os_hint][report.os]` as the last step when the hint exists. Categories: `other_vpn`, `default_route`, `address_overlap`, `ipv6`, `system_proxy`, `local_ports`, `missing_data`, `input`.

## Python interface

Call `analyze_local()` only for an explicit local inspection. It accepts no
arguments. Its JSON result contains `version`, `verdict`, `complete`, `os`,
`format`, `counts` and `findings`. Each finding has only `code`, `basis`,
`severity` and `count`. Use `guidance(code, lang, os_name)` for the
corresponding fixed text. Errors use the existing `invalid_input` shape.

`analyze_bytes(raw, fmt='auto', *, data_dir=None)` and `analyze(document, *, data_dir=None)` return the report. `read_export(path)` reads one regular file and refuses links. `render(report, lang=None)` produces the text summary. `guidance(code, lang=None, os_name=None)` returns the category, title, cause and steps of a finding code (`None` for an unknown code). `reason_guidance(reason, lang=None, os_name=None)` does the same for an `invalid_input` reason. `guidance_catalog()` returns the catalog described above.

## Кратко по-русски

`python -m proxy_workbench vpn-conflicts --local --lang ru` однократно
читает текущую таблицу маршрутов по явному запросу. В Windows эта же
команда и подтверждённая локальная проверка в Desktop сопоставляют
подключённые VPN службы RAS с маршрутами IPv4 и IPv6. Общий маршрут
активного VPN пересекается с будущим полным туннелем. Для отдельных
маршрутов сравните подсети. Если интерфейс удалось сопоставить, отчёт
может показать отсутствие сетевого маршрута. При недоступной таблице
семейства или неоднозначной привязке результат останется неизвестным.
Сторонние клиенты могут не использовать RAS. Проверьте их состояние
в собственных окнах. Изменения рабочего VPN согласуйте с администратором.
В сохранённой таблице маршрутов или старом отчёте статус RAS может
отсутствовать. Только `windows_vpn_none` означает, что RAS не обнаружила
активных VPN. Если код в кратком отчёте не распознан, сохраните его
для поддержки и повторите локальную проверку в текущей версии приложения.

В Linux используются
файлы `/proc/net`, в macOS и Windows — штатные команды чтения таблицы.
Результат `--json` содержит только коды и обезличенные счётчики.
Системный прокси, план установки и правила выбора таблиц Linux не входят
в эту проверку, поэтому данные всегда помечены как неполные.
Проверка не определяет название другой VPN-программы.

`python -m proxy_workbench.vpn_conflicts <файл>` проверяет заранее сохранённую выгрузку маршрутов (`ip route`, `ip -j route`, `netstat -rn`, `route print`, `Get-NetRoute | ConvertTo-Json` или конверт v1). Команда ищет конфликты с другим VPN и системным прокси: пары `/1`, конкурирующие маршруты по умолчанию, IPv6, дубли и перекрытия подсетей, совпадения локальных портов. Сеть, процессы и команды ОС не используются. В выводе нет имён интерфейсов, адресов и путей. Каждый вывод помечен как «признак», «предположение» или «нет данных». Наличие VPN по имени адаптера не определяется. Для каждого вывода текстовый отчёт показывает область, причину и безопасные шаги с подсказкой для Windows, macOS или Linux; код остаётся только ссылкой для поддержки. `--lang ru|en` выбирает язык текста, а `--guidance` выводит постоянный каталог «код → категория, причина, шаги» на русском и английском для интерфейса. JSON-отчёт `--json` не меняется.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
