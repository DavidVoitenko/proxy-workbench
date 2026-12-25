# Group ports as code

Keep the safe settings of your [group ports](group-ports.md) in one local file. Review what would change, then apply it. Quit the app first, because `apply` refuses to run while the app holds its data folder.

```sh
python -m proxy_workbench.group_plan export --data DATA > groups.yaml
# edit groups.yaml
python -m proxy_workbench.group_plan check groups.yaml
python -m proxy_workbench.group_plan plan  --data DATA groups.yaml
python -m proxy_workbench.group_plan apply --data DATA groups.yaml --confirm PLAN_ID [--approve-create CREATE_ID] [--approve-policy POLICY_ID]
```

To export only matching groups, use `proxy-workbench group-plan export --data DATA --group Germany --tag work`. Each filter is optional. A group must match both if both are present. Names and tags match as whole labels, ignoring case. Groups with the same name retain distinct IDs. An empty selection returns `no_matching_groups`. Planning and applying a filtered export leaves omitted groups alone. You can enable [completion for public names](../automation/completion.md).

## File format

The file is JSON, which is also valid YAML 1.2. You can name it `.json`, `.yaml` or `.yml`. YAML-only syntax such as block lists, comments or `---` is refused with `json_subset_required`.

```json
{
  "schema": 1,
  "groups": [
    {"id": "0123456789abcdef", "name": "Germany", "port": 8901, "country": "DE"},
    {"id": "fedcba9876543210", "port": 8902, "limit_bytes": 1000000000, "period": "month"}
  ]
}
```

- `id` must name a 16-character lowercase hex identifier. Existing groups can be exported with `export`; a missing group is created only when `"create": true` is explicitly set.
- Optional safe fields are `name`, `port`, `protocol`, `country`, `max_latency`, `tag`, `pool_id`, `limit_bytes` and `period`. The same rules apply as in the app. For existing groups, a missing field keeps its current value. For new groups (`"create": true`), `name` and `port` are required and omitted safe fields use stopped defaults (`protocol: "all"`, `country: ""`, `max_latency: 0`, `tag: ""`, `pool_id: ""`, `limit_bytes: null`, `period: "total"`).
- Groups that are not listed stay as they are. The file never deletes or starts a group, and never creates one unless `"create": true` is explicit.
- Selected members, the checked target (`target_id`), usage counters and reservations stay with the local group. The exported plan omits them and all destination rules. The file cannot set or clear `target_id`, even with an empty string, and cannot supply `selection`, `members`, `route_policy`, counters or arbitrary fields.
- The optional `destinations` object replaces the group's ordered rules after a separate approval. Omitting it keeps the installed policy. The internal `route_policy` field is always refused.
- Proxy addresses, passwords and keys are refused with `secret_in_file`. Names and tags are public labels.

## Review destination rules

Start with the IDs from `export`. Add the complete rule set for each group you intend to change. This example blocks one subdomain and permits the others under `demo.invalid`.

```json
{
  "schema": 1,
  "groups": [{
    "id": "0123456789abcdef",
    "max_latency": 800,
    "limit_bytes": 1000000000,
    "period": "month",
    "destinations": {
      "schema": 1,
      "rules": [
        {"match": "admin.demo.invalid", "action": "block"},
        {"match": "*.demo.invalid", "action": "allow"}
      ]
    }
  }]
}
```

The first matching rule wins. Use a domain, wildcard subdomain, IP or CIDR in `match`. The two actions are `allow` and `block`. An installed policy blocks unmatched destinations, including the parent domain in this example. An empty `rules` list blocks all destinations. The plan cannot remove an installed policy. A null value, a string containing JSON or more than 256 rules in one policy fails validation.

1. Run `proxy-workbench group-plan check groups.yaml`. The `policy_change` entry under `unverified` means that the file alone cannot tell whether a policy would change.
2. Run `proxy-workbench group-plan plan --data DATA groups.yaml`. Under `changes.destinations` for the group, compare the default actions and counts. Each edit gives a one-based position, the old and new actions and whether the match changed. Review the actual destinations in the local file. The report omits them for privacy. A rule reorder can change access even when the counts match.
3. If the plan prints both `plan_id` and `policy_id`, review both changes and supply both values. Copy the identifiers from the same preview.

```sh
proxy-workbench group-plan apply --data DATA groups.yaml --confirm PLAN_ID --approve-policy POLICY_ID
```

All policy changes require this second acknowledgement, including the first installation. A missing approval returns `policy_confirmation_required`. An incorrect or unnecessary approval returns `stale_policy`. A changed configuration or plan returns `stale_plan`. Generate and review a new plan before applying again. Equivalent normalized rules produce no policy edit and need no second approval.

## Creating stopped groups

Add `"create": true` alongside a new 16-hex `id`, a non-empty `name` and a free `port`:

```json
{
  "schema": 1,
  "groups": [{
    "id": "1111222233334444",
    "create": true,
    "name": "Netherlands",
    "port": 8903,
    "country": "NL"
  }]
}
```

- A missing group requires `"create": true`. Otherwise the command reports `unknown_group`. A non-boolean flag or a missing name or port returns `invalid_group`.
- For missing groups, `plan` returns the number of groups to create and a separate `create_id`. Supply `--confirm PLAN_ID --approve-create CREATE_ID` to apply the plan. A missing creation approval returns `create_confirmation_required`. An incorrect or unnecessary one returns `stale_create`.
- If a new group includes `destinations`, also supply `--approve-policy POLICY_ID`. The first write includes the approved rules, even when the list is empty. Creating that group with its policy takes one step.
- New groups stay stopped with no manual selection and zero usage. Applying the same file after a fresh preview keeps the existing groups and their restrictions. An unchanged plan needs only `--confirm PLAN_ID` and returns `applied: false`.
- If `group-ports.json` did not exist, the first application returns `backup: null`.

These settings govern group port configurations only. The gateway still requires fresh published results. The file cannot increase the lifetime of a measurement, start a listener, or create a source, profile, pool or schedule.

## Plan and apply

`plan` is read-only. It lists each change as `from` and `to` and prints a `plan_id`. The ID covers the data folder, the exact current `group-ports.json` and the requested settings.

`apply` takes the app's `gui-instance.lock`, recomputes the plan and compares the IDs. It refuses to change anything when:

- the app or another command holds the lock (`gui_or_manager_busy`)
- the configuration or file has changed since the plan was made (`stale_plan`)
- two groups would share a port (`duplicate_port`)
- the configuration is damaged (`invalid_config`)
- other users can write to the data folder (`data_not_private`)

Before the first write it copies the current `group-ports.json` to `group-plan-backups/` inside the data folder. The copy is readable only by you. Each group is saved through the normal group manager, so a changed limit or period keeps the usage of the current window. An unfinished session from a crash is still charged in full. A port swap first moves one of the groups to a free high port. That temporary value exists only in the file. No port is opened.

The command reopens the file to check the result. If a handled failure occurs after a successful write, it checks that the file still matches the manager’s last write before restoring the backup or removing a newly created file. A refused first write needs no rollback. If another writer has changed the file, the command returns `config_changed` and preserves that version. Review the current groups before planning again. A process interruption can leave completed steps in place.

Errors are printed to stderr as `{"error": "code"}`, sometimes with the group’s `index`. They never repeat values from the file. Old backups are kept. Delete them yourself when you no longer need them.

The saved target stays attached to the group ID during a rename, budget edit or port swap. Changing the target after planning invalidates the confirmation. If the saved target no longer has matching evidence, editing other fields does not remove its restriction. See [offline working counts](group-metrics.md#count-addresses-in-the-current-publication).

## Check a file in CI

`check` validates a settings file on its own. It needs no `--data`, and it does not read the data folder, `group-ports.json` or the database. Nothing is written.

```sh
python -m proxy_workbench.group_plan check groups.yaml           # or: proxy-workbench group-plan check groups.yaml
python -m proxy_workbench.group_plan check --strict groups.yaml  # warnings fail too
```

It prints one JSON report to stdout and exits with `0` when the file is clean or `1` when it has findings. `--strict` also fails on warnings. Usage errors exit with `2`. Unlike `plan`, it reports every problem at once:

```json
{"format": 1, "ok": false, "groups": 2,
 "errors": [{"code": "invalid_type", "index": 0, "field": "port"},
            {"code": "duplicate_port", "index": 1, "field": "port", "first": 0}],
 "warnings": [],
 "unverified": [{"code": "group_exists", "field": "id", "indexes": [0, 1]}]}
```

- `index` is the position in `groups`. `field` is the field name. Unknown keys are input text, so their `field` is `null`. Findings never contain values, addresses or secrets. `invalid_json` reports only `line` and `column`.
- File codes: `invalid_file`, `file_too_large`, `invalid_encoding`, `json_subset_required`, `invalid_json`.
- Document and group codes include `invalid_document` (with `reason`), `duplicate_field` (a key repeated in one object, `nested` when deeper inside a field), `secret_in_file`, `invalid_group` (no `id`, a bad `id` or a group that is not an object), `unsupported_field`, `invalid_policy` (invalid `destinations`) and `duplicate_group` (with `first`).
- Value codes: `invalid_type` and `invalid_value`, judged by the same rules as the app. `plan` reports these as `invalid_group`.
- `duplicate_port`: two listed groups ask for the same port. `first` is the earlier index.
- Warnings: `no_groups` for an empty list, `no_fields` for a group that only has an `id`.

`unverified` lists conditions that only `plan` can confirm against the current configuration:

- `group_exists`: each existing `id` (without `"create": true`) must already exist.
- `group_create`: entries with `"create": true` must be checked against `group-ports.json` to see whether the group will be created or already exists.
- `port_unique_with_current`: a new port must not be used by a group that is not listed or whose port is not set in the file.
- `budget_usage_after_edit`: how a new limit or period treats current usage depends on stored counters. Usage is never reset.

`check` does not test whether a port is free on the computer. `plan` and `apply` refuse with the same structural codes as before and still stop at the first error.

## Порты групп в файле

Безопасные настройки групп можно хранить в одном файле. Закройте приложение, выгрузите текущие настройки командой `export`, отредактируйте файл, посмотрите изменения командой `plan` и примените их командой `apply --confirm PLAN_ID [--approve-create CREATE_ID] [--approve-policy POLICY_ID]`.

Файл пишется в JSON. Это подмножество YAML 1.2, поэтому подходит и расширение `.yaml`. Синтаксис, который есть только в YAML, не поддерживается. Можно менять имя, порт, протокол, страну, задержку, метку, пул, лимит и период существующих групп, а также декларативно создавать новые **остановленные** группы при явном `"create": true`, новом 16-символьном `id`, непустом `name`, свободном `port` и безопасных полях. Состав группы (`selection`, `members`), `target_id`, счётчики, резервы и произвольные поля задавать нельзя. Группы, которых нет в файле, остаются без изменений. Существующие группы не удаляются и не запускаются; без `"create": true` неизвестный `id` по-прежнему отклоняется с кодом `unknown_group`.

Для создания групп передайте код `create_id` из вывода `plan` в параметре `--approve-create`. Без него команда вернёт `create_confirmation_required`, при неверном или лишнем коде — `stale_create`. Если заданы правила `destinations`, добавьте `--approve-policy POLICY_ID`. Новая группа записывается вместе с утверждёнными правилами за один шаг. Это относится и к пустому списку, который запрещает все назначения. Повторный `plan` с тем же файлом сохраняет действующие ограничения и не выдаёт новый `create_id` для уже созданных групп.

В поле `destinations` можно задать полный список правил доступа по образцу выше. Первое совпадение определяет решение `allow` или `block`. Если совпадения нет, установленная политика блокирует доступ. Пустой список запрещает всё. Если пропустить поле, действующие правила сохранятся. Выгрузка не содержит адресов назначения. Команда `plan` показывает номера изменённых правил с единицы, действия до и после правки и признак смены адресного условия. Сверьте сами адреса с локальным файлом. Порядок важен даже при одинаковом количестве правил.

Для изменения правил укажите оба значения из одного вывода `plan` в команде `proxy-workbench group-plan apply --data DATA groups.yaml --confirm PLAN_ID --approve-policy POLICY_ID`. При отсутствии второго подтверждения программа вернёт `policy_confirmation_required`. Неверное или лишнее подтверждение даст `stale_policy`. Если с момента просмотра изменились настройки или план, появится `stale_plan`. Повторите просмотр перед применением. Удалять политику через файл нельзя. Шлюз по-прежнему принимает только свежие результаты проверки.

Фильтр по проверенной цели остаётся у группы при смене имени, лимита или порта. Команда `export` не включает в план поле `target_id`. Если добавить его вручную, даже с пустым значением, файл будет отклонён с кодом `unsupported_field`. Смена цели после `plan` требует нового подтверждения. При отсутствии подходящих проверок фильтр сохраняется.

`apply` откажет, пока открыто приложение или если после `plan` изменились настройки. Предыдущая версия `group-ports.json` сохраняется в `group-plan-backups/`. Если файла ещё нет, копия не создаётся. При обработанной ошибке после своей записи программа сверяет текущий файл с последней записью менеджера. При совпадении она возвращает копию или удаляет созданный ею файл. При внешнем изменении программа сохраняет чужую версию и сообщает `config_changed`. Проверьте текущие настройки перед новым запуском. Аварийное прерывание может оставить уже выполненные шаги. Порты не включаются. Израсходованный трафик не обнуляется.

Перед `plan` файл можно проверить без данных приложения, например в CI: `group-plan check FILE`. Команда не читает папку данных и базу, ничего не пишет и сразу перечисляет все ошибки в JSON с номером группы (`index`) и полем (`field`). Значения из файла, адреса и секреты в отчёт не попадают. Код выхода `0` означает, что ошибок нет, а `1` — что они найдены. С `--strict` к ошибкам приравниваются и предупреждения. В `unverified` перечислено то, что можно подтвердить только по текущей конфигурации: существование групп, свободу порта среди остальных групп и учёт израсходованного трафика.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
