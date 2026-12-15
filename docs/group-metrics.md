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
| 2 | Invalid arguments, an invalid output folder or key file, or a missing data folder. |
| 130 | Interrupted. |

## Метрики групп

Команда `python -m proxy_workbench.group_metrics --data ./data` читает сохранённый `group-ports.json` и выдаёт по каждой группе расход, остаток, лимит и период. Она не включает порты, не проверяет адреса и не подключается через прокси, поэтому запись о группе не означает, что порт работает. Записанный резерв не считается расходом: пока резерв открыт, точный расход неизвестен и показывается только нижняя граница по последней контрольной точке. У групп без лимита расход неизвестен. Неизвестные значения в JSON равны `null`, в Prometheus отсутствуют, а дашборд показывает `unknown`.

Группы обозначаются необратимыми псевдонимами. Имена, метки, пулы, порты, адреса и идентификаторы в вывод не попадают. С `--key-file` псевдонимы нельзя сопоставить с файлом настроек. С `--write ПАПКА` команда заменяет JSON и файл для node_exporter и дописывает локальную историю. Готовый дашборд Grafana лежит в `integrations/grafana/proxy-workbench.json`.
