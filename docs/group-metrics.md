# Group metrics

This optional Python command turns the traffic counters of your [group ports](group-ports.md) into local time series. Each run reads `group-ports.json` once and writes one timestamped sample. It runs separately from the GUI and the group manager. It doesn't open a listener, start a port, probe an address or connect through any proxy. A saved group therefore never counts as a working port.

For the published list, use [home metrics](home-metrics.md). For live traffic, scrape the gateway's authenticated `/metrics`. See [gateway traffic](gateway-stats.md).

## Print a sample

```sh
python -m proxy_workbench.group_metrics --data ./data
```

```json
{"configured": 2, "groups": {"g3f0c…": {"limit_bytes": 1000000, "limited": true, "period": "day", "remaining_bytes": 750000, "reservation_open": false, "reset_at": 1700006400, "used_bytes": 250000, "used_bytes_lower_bound": null}, "g9a1d…": {"limit_bytes": 500000, "limited": true, "period": "month", "remaining_bytes": null, "reservation_open": true, "reset_at": 1701388800, "used_bytes": null, "used_bytes_lower_bound": 100000}}, "reservations_open": 1, "schema": 1, "snapshot": "ok", "t": 1700000000}
```

Use `--format prometheus` to print the textfile instead.

## What the numbers mean

| Field | Meaning |
| --- | --- |
| `snapshot` | `ok`, `absent` (no file, zero groups), `corrupt` (fails the manager's own validation, a symbolic link or too large) or `unavailable` (data folder missing or unreadable). Only `ok` and `absent` carry counts. |
| `used_bytes` | Exact bytes relayed in the current window. |
| `used_bytes_lower_bound` | The last saved checkpoint while a reservation is open. The real usage can be higher. |
| `remaining_bytes` | Exact bytes left in the current window. |
| `reservation_open` | The manager reserved the balance on disk for a running port, or a previous process stopped before its final checkpoint. |
| `reset_at` | When the current day or month window ends, in UTC. `null` for the total period. |

The rules follow the group manager and [traffic limits](traffic-budget.md):

- A reserved balance is never reported as usage. While a reservation is open in the current window, `used_bytes` and `remaining_bytes` are `null`. The manager itself charges such a group its whole limit until the window ends.
- When a reserved window has ended, the new window starts at zero. The manager writes the next window to disk before its first byte, so an unwritten window has no usage.
- Unlimited groups aren't metered, so their usage is `null`.
- Unknown values are `null` in JSON and left out of the textfile. Dashboards show them as `unknown`, never as zero.
- Counters change on disk only when the app checkpoints them: when you view a running group's status and when you stop it.

## Privacy

Groups appear only as pseudonyms such as `g3f0c9a1d2b4e5f60`, a truncated SHA-256 of the random group identifier. The outputs contain only counts, byte totals, periods, states and Unix timestamps. They never contain group names, tags, pool names, ports, endpoint countries, members, access rules, addresses or the identifiers themselves.

Pseudonyms stay the same between runs, so time series continue. Anyone who has your `group-ports.json` can recompute them. To make them unlinkable to the file, pass `--key-file PATH`. The command creates the file with 32 random bytes, readable only by you, if it doesn't exist. Keep it outside the output folder and use the same file every time.

## Save the files and history

```sh
python -m proxy_workbench.group_metrics --data ./data --key-file ./group-metrics.key --write ./group-metrics
```

| File | Use |
| --- | --- |
| `group-metrics.json` | The latest sample |
| `proxy_workbench_group.prom` | The node_exporter textfile collector |
| `group-metrics-history.jsonl` | One sample per line, oldest first, readable only by you |

The two documents are written in full and each is replaced in a single step. Then the sample is added to the history, which is also replaced in one step. The history keeps the newest `--keep` samples (default 10080, one week at one run per minute). A sample from the same second replaces the previous one. Damaged lines are skipped and dropped on the next write. The `--write` folder follows the same rules as home metrics: it can't be the data folder, a folder inside `exports/`, a folder that contains the data folder or a symbolic link.

Run the command from cron or a systemd timer. In Python, read the history with `group_metrics.read_history(path)` and get one series with `group_metrics.series(history, 'used_bytes', 'g…')`. Missing values are `None`.

## Usage trends and limit forecasts

```sh
python -m proxy_workbench.group_metrics --history ./group-metrics/group-metrics-history.jsonl
```

The command only reads a history that `--write` already saved. It takes no other options. It doesn't read `group-ports.json` and doesn't change the history. For each group of the latest readable sample it prints the usage rate over the last day and when the limit of the current window runs out:

```json
{"as_of": 1699963200, "gap_seconds": 900, "generated": 1699963260, "groups": {"g3f0c…": {"coverage_percent": 100, "exhaust_at": 1699976000, "forecast": "exhaust_at", "gaps": 0, "limit_bytes": 1000000, "limited": true, "period": "day", "points": 25, "rate_bytes_per_hour": 180000, "reason": null, "remaining_bytes": 640000, "reset_at": 1700006400, "segment_start": "history_start", "span_seconds": 7200, "used_bytes_in_span": 360000}}, "other_pseudonyms": 0, "samples": 25, "schema": 1, "unusable_samples": 0, "window_seconds": 86400}
```

A rate compares only exact counters of one pseudonym. Every compared sample has the same period and limit and belongs to the same fixed window, and no reservation is open. The counted samples stop at the first older sample that breaks this rule. `segment_start` says which one:

| `segment_start` | The older sample |
| --- | --- |
| `history_start` | None: the history starts here |
| `window_start` | Is more than one day older than `as_of` |
| `group_absent` | Doesn't have this group |
| `conditions_changed` | Has a different period or limit |
| `period_reset` | Belongs to the previous day or month window |
| `counter_reset` | Has higher usage, so the counter was reset in between |
| `reservation` | Has an open reservation. Its balance can later be charged in full, so a rise across it isn't proven traffic. |

Samples whose snapshot was damaged or unavailable are skipped and leave a pause. A pause longer than three typical sample intervals, and at least 5 minutes, is a gap (`gap_seconds`). `coverage_percent` is the share of the span without gaps. Usage across a gap is still exact, because the counters on both sides are exact.

`forecast` is one of:

| `forecast` | Meaning |
| --- | --- |
| `exhaust_at` | At the current rate the limit runs out at `exhaust_at`, before the window resets |
| `not_before_reset` | The balance lasts until `reset_at` |
| `no_usage` | A total limit with no usage in the span |
| `exhausted` | Nothing is left |
| `unlimited` | No limit |
| `unknown` | Not enough information. `reason` says why. |

| `reason` | Meaning |
| --- | --- |
| `latest_unusable` | Samples after `as_of` couldn't be read |
| `reservation_open` | The latest sample has an open reservation, so usage and balance are unknown |
| `stale` | The latest sample is older than one gap. The window may have reset since. |
| `too_few_points` | Fewer than 3 exact samples |
| `too_short` | The samples cover less than 30 minutes |
| `gaps` | Gaps cover more than half of the span |

The forecast assumes the average rate over the span continues. It isn't a guarantee: traffic can stop or spike. Groups that appear only in older samples, for example under another `--key-file`, are counted in `other_pseudonyms` and never merged. The report has the same privacy as the samples: pseudonyms, counts, byte totals and Unix timestamps only. A missing, non-regular or linked history file gives exit code 2 and `{"result": "history_unavailable"}`.

## Prometheus

| Metric | Labels | Meaning |
| --- | --- | --- |
| `proxy_workbench_group_snapshot_state` | `state` | 1 for the current snapshot state |
| `proxy_workbench_group_generated_timestamp_seconds` | | When the sample was taken |
| `proxy_workbench_group_configured` | | Groups in the snapshot |
| `proxy_workbench_group_reservations_open` | | Groups with an open reservation |
| `proxy_workbench_group_period` | `group`, `period` | 1 for the group's budget period |
| `proxy_workbench_group_limited` | `group` | 1 if the group has a byte limit |
| `proxy_workbench_group_reservation_open` | `group` | 1 while a reservation is open |
| `proxy_workbench_group_limit_bytes` | `group` | Byte limit |
| `proxy_workbench_group_used_bytes` | `group` | Exact usage, when known |
| `proxy_workbench_group_used_bytes_lower_bound` | `group` | Checkpoint while a reservation is open |
| `proxy_workbench_group_remaining_bytes` | `group` | Exact balance, when known |
| `proxy_workbench_group_reset_timestamp_seconds` | `group` | End of the day or month window |

All are gauges. Usage resets at the start of each window, so don't apply `rate()` to it. Example alerts:

```text
proxy_workbench_group_snapshot_state{state="ok"} == 0
proxy_workbench_group_remaining_bytes == 0
time() - proxy_workbench_group_generated_timestamp_seconds > 3600
```

## Grafana dashboard

Import `integrations/grafana/proxy-workbench.json` in **Dashboards → New → Import** and pick a Prometheus data source. It has three rows: group budgets, the publication from home metrics and the gateway's `/metrics`. A row stays empty if you don't collect that source. Every expression in it is checked by the tests against the real output of the three generators. Panels show `unknown` where a value is missing. The dashboard sets no colors, links, images or environment-specific labels.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | The sample was printed or written. A damaged snapshot is reported in `snapshot`, not in the exit code. |
| 1 | The files or the history couldn't be written. |
| 2 | Invalid arguments, an invalid output folder or key file, a missing data folder or an unavailable history file. |
| 130 | Interrupted. |

## Метрики групп

Команда `python -m proxy_workbench.group_metrics --data ./data` читает сохранённый `group-ports.json` и выдаёт по каждой группе расход, остаток, лимит и период. Она не включает порты, не проверяет адреса и не подключается через прокси, поэтому запись о группе не означает, что порт работает. Записанный резерв не считается расходом: пока резерв открыт, точный расход неизвестен и показывается только нижняя граница по последней контрольной точке. У групп без лимита расход неизвестен. Неизвестные значения в JSON равны `null`, в Prometheus отсутствуют, а дашборд показывает `unknown`.

Группы обозначаются необратимыми псевдонимами. Имена, метки, пулы, порты, адреса и идентификаторы в вывод не попадают. С `--key-file` псевдонимы нельзя сопоставить с файлом настроек. С `--write ПАПКА` команда заменяет JSON и файл для node_exporter и дописывает локальную историю. Готовый дашборд Grafana лежит в `integrations/grafana/proxy-workbench.json`.

Команда `--history ФАЙЛ` читает уже записанную историю и для каждой группы последней читаемой выборки показывает расход за последние сутки и момент исчерпания лимита в текущем окне. Сравниваются только точные счётчики одного псевдонима при неизменных периоде и лимите в одном окне и без открытого резерва. Сброс окна или счётчика, смена условий и резерв начинают отсчёт заново. Если данных мало, есть крупные разрывы, резерв открыт или история устарела, прогноз равен `unknown`, а поле `reason` объясняет причину.
