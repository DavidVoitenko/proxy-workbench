# Проверка доказательств VPN по ОС
[English](vpn-platform-evidence.md)

Команда сверяет исходные измерения из ваших собственных испытаний с базовыми условиями раздела «Как проверять утечки». Она показывает закрытые условия и конкретные пробелы отдельно для Windows, macOS и Linux. Команда работает офлайн: она читает один локальный JSON-файл, не открывает сетевых соединений, не запускает команды и ядро, не меняет настройки системы.

```sh
python -m proxy_workbench.vpn_platform_evidence --file evidence.json [--json] \
    [--max-age-days N] [--expect-revision REV] [--expect-core VER]
```

| Флаг | Значение |
| --- | --- |
| `--file PATH` | Обязательный. Локальный обычный файл `.json` не больше 1 МиБ. Символические ссылки, URL и сетевые пути (`//`, `\\`) отклоняются. |
| `--json` | Вывести отчёт в JSON вместо текста. |
| `--max-age-days N` | Запуски старше N дней считаются устаревшими (`stale`), допустимо 1–365, по умолчанию 30. |
| `--expect-revision REV`, `--expect-core VER` | Ревизия приложения и версия ядра, к которым должны относиться доказательства. При расхождении ни одно условие не закрывается. |

API: `evaluate(document, *, now=None, max_age_days=30, expect_revision=None, expect_core=None)`, `evaluate_json(raw, **options)`, `read_document(path)`, `render(report)`, фабрика `_parser()` и `main(argv=None)`.

## Ничего не разрешает

Отчёт всегда содержит `can_enable_tunnel: false` и `protection_confirmed: false`. Даже `baseline_closed` значит только, что переданные числа и адреса согласуются с условиями теста. Включение VPN и подтверждение защиты остаются вне этой команды. Подлинность снимков команда проверить не может. Используйте исходные данные из доверенного источника.

## Формат v1

Все данные вкладываются в документ. Ссылок на другие файлы в формате нет. Лишние поля, повторяющиеся ключи и самооценки вроде `"passed": true` или `"status": "passed"` делают документ недействительным.

```json
{
  "format": "proxy-workbench.vpn-platform-evidence",
  "version": 1,
  "subject": {"app_revision": "a1b2c3d4e5f6", "core_version": "1.19.17"},
  "runs": [
    {
      "id": "linux-kill-1",
      "os": "linux",
      "os_release": "6.8.0-51",
      "scenario": "kill_switch",
      "phase": "core_failure",
      "app_revision": "a1b2c3d4e5f6",
      "core_version": "1.19.17",
      "collected_at": "2026-12-14T10:00:00Z",
      "source": "own_test",
      "status": "measured",
      "supersedes": [],
      "evidence": {"core_terminated": "observed", "duration_seconds": 30, "requests_attempted": 20,
                   "requests_succeeded": 0, "packets_total": 0, "packets_outside_exit": 0}
    }
  ]
}
```

В документе допускается до 96 запусков. Поле `id` состоит из 1–32 символов `[a-z0-9-]`. Поле `os` принимает `windows`, `macos` или `linux`. Ревизия задаётся 7–40 шестнадцатеричными цифрами, версия ядра — в виде `X.Y.Z` с необязательным префиксом `v` и суффиксом. Время указывается в UTC в формате `YYYY-MM-DDTHH:MM:SSZ`, время из будущего, включая допуск 5 минут, отклоняется. Поле `evidence` обязательно только при `status: "measured"`.

| `scenario` | `phase` | Закрывает условие | `evidence` |
| --- | --- | --- | --- |
| `leak_channels` | `connected` | `egress_ip` (IPv4, IPv6, WebRTC), `dns` | Документ v1 из [vpn-leaks.md](../vpn/vpn-leaks.md) |
| `physical_capture` | `connected` | `physical_capture` | `interface: "physical"`, `duration_seconds`, `packets_total`, `packets_outside_exit` |
| `datagrams` | `connected` | `datagrams` (IPv6, QUIC, прочий UDP) | `duration_seconds`, `packets_total`, `ipv6_outside`, `quic_outside`, `udp_other_outside`, `ipv6_probe`: `rejected`/`connected`/`unknown` |
| `kill_switch` | `core_failure` | `kill_switch` | `core_terminated`: `observed`/`unknown`, `duration_seconds`, `requests_attempted`, `requests_succeeded`, `packets_total`, `packets_outside_exit` |
| `route_conflicts` | `preflight` | `route_conflicts` | Конверт v1 из [vpn-conflicts.md](../vpn/vpn-conflicts.md), его `os` совпадает с запуском |
| `sleep_wake`, `network_change` | `transition` | одноимённое | `transitions`, `recovered`, `duration_seconds`, `packets_total`, `packets_outside_exit` |

Базовые условия: `egress_ip`, `dns`, `physical_capture`, `datagrams`, `kill_switch`. Условия этапов `route_conflicts`, `sleep_wake` и `network_change` выводятся в той же таблице с группой `stage`. Их пробелы не мешают итогу `baseline_closed`, а признаки сбоя в них учитываются.

## Как разбираются запуски

- **Ошибки, отсутствие и учебные данные.** `status: "error"` даёт `run_error`, `"not_run"` — `not_run`, запуск, которого нет в документе, — `missing`. `source: "synthetic"`, а также наблюдения утечек только из документационных диапазонов адресов дают `synthetic_only`. Нарушение формата приводит к итогу `invalid_input` с кодом причины и номером запуска.
- **Привязка.** Запуск другой ревизии или версии ядра даёт `other_revision`, запуск старше `--max-age-days` — `stale`. Фаза обязана соответствовать сценарию.
- **Замена.** В `supersedes` перечисляются более ранние запуски той же ОС и того же сценария, которые этот запуск заменяет. Заменённые запуски не учитываются. Ссылка на неизвестный, более новый или чужой запуск недействительна.
- **Противоречия.** Если действующие запуски одного условия расходятся, условие получает `conflicting_runs`. Один и тот же снимок утечек или маршрутов в нескольких запусках или на разных ОС даёт `reused_evidence`. Закрытые условия ОС, в доказательствах которой смешаны разные `os_release`, получают `mixed_os_release`.
- **Неполный охват.** Пустой захват, неизвестный исход IPv6-пробы, неподтверждённое завершение ядра, неполный канал утечек и незавершённый разбор маршрутов оставляют условие открытым (`gap`).

## Отчёт

| Код выхода | `verdict` | Значение |
| --- | --- | --- |
| 0 | `baseline_closed` | Все базовые условия закрыты на трёх ОС. |
| 1 | `failure_signal` | Хотя бы один учтённый запуск показал утечку или сбой, в том числе при противоречии. |
| 2 | `gaps` | Остались незакрытые условия, их список в `gaps`. |
| 3 | `invalid_input` | Ошибка формата, файла или аргументов, код в `reason`. |

`platforms[os][condition]` содержит `state` (`closed`, `failed`, `conflicting`, `gap`, `missing`), `reason`, `group` и счётчики `eligible_runs`, `excluded_runs`, `failed_runs`. Раздел `baseline` показывает число закрытых базовых условий для каждой ОС. `gaps` перечисляет все незакрытые ячейки, сначала базовые. `runs` содержит счётчики запусков, а `expectation` принимает значения `not_supplied`, `matched` или `mismatched`. Отчёт содержит только фиксированные коды, счётчики и номера запусков. Адресов, идентификаторов, ревизий, имён интерфейсов, путей и содержимого в нём нет.
