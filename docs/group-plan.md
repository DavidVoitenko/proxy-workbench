# Group ports as code

Keep the safe settings of your existing [group ports](group-ports.md) in one local file. Review what would change, then apply it. Quit the app first, because `apply` refuses to run while the app holds its data folder.

```sh
python -m proxy_workbench.group_plan export --data DATA > groups.yaml
# edit groups.yaml
python -m proxy_workbench.group_plan plan  --data DATA groups.yaml
python -m proxy_workbench.group_plan apply --data DATA groups.yaml --confirm PLAN_ID
```

To export only matching groups, use `proxy-workbench group-plan export --data DATA --group Germany --tag work`. Each filter is optional. A group must match both if both are present. Names and tags match as whole labels, ignoring case. Groups with the same name retain distinct IDs. An empty selection returns `no_matching_groups`. Planning and applying a filtered export leaves omitted groups alone. You can enable [completion for public names](completion.md).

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

- `id` must name a group that already exists. Use `export` to get the identifiers.
- Optional fields are `name`, `port`, `protocol`, `country`, `max_latency`, `tag`, `pool_id`, `limit_bytes` and `period`. The same rules apply as in the app. A missing field keeps its current value.
- Groups that are not listed stay as they are. The file never creates, deletes or starts a group.
- Selected members, access rules, usage counters and reservations cannot appear in the file. Any other field is refused with `unsupported_field`.
- Proxy addresses, passwords and keys are refused with `secret_in_file`. Names and tags are public labels.

## Plan and apply

`plan` is read-only. It lists each change as `from` and `to` and prints a `plan_id`. The ID covers the data folder, the exact current `group-ports.json` and the requested settings.

`apply` takes the app's `gui-instance.lock`, recomputes the plan and compares the IDs. It refuses to change anything when:

- the app or another command holds the lock (`gui_or_manager_busy`)
- the configuration or file has changed since the plan was made (`stale_plan`)
- two groups would share a port (`duplicate_port`)
- the configuration is damaged (`invalid_config`)
- other users can write to the data folder (`data_not_private`)

Before the first write it copies the current `group-ports.json` to `group-plan-backups/` inside the data folder. The copy is readable only by you. Each group is saved through the normal group manager, so a changed limit or period keeps the usage of the current window. An unfinished session from a crash is still charged in full. A port swap first moves one of the groups to a free high port. That temporary value exists only in the file. No port is opened.

The result is checked by reading the file again. If any save or check fails, the backup is written back and the error is reported. Errors are printed to stderr as `{"error": "code"}`, sometimes with the `index` of the group in the file. They never repeat values from the file. Old backups are kept. Delete them yourself when you no longer need them.

## Порты групп в файле

Безопасные настройки существующих групп можно хранить в одном файле. Закройте приложение, выгрузите текущие настройки командой `export`, отредактируйте файл, посмотрите изменения командой `plan` и примените их командой `apply --confirm PLAN_ID`.

Файл пишется в JSON. Это подмножество YAML 1.2, поэтому подходит и расширение `.yaml`. Синтаксис, который есть только в YAML, не поддерживается. Можно менять имя, порт, протокол, страну, задержку, метку, пул, лимит и период уже созданных групп. Состав группы, правила доступа, счётчики и резервы файл не меняет. Группы, которых нет в файле, остаются без изменений. Новые группы файл не создаёт и не удаляет существующие.

`apply` не работает, пока открыто приложение. Он также откажет, если после `plan` изменились настройки или сам файл. Перед записью копия `group-ports.json` сохраняется в `group-plan-backups/`. При любой ошибке эта копия возвращается на место. Порты не включаются. Израсходованный трафик не обнуляется.
