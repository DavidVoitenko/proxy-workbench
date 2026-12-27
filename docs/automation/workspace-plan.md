# Declarative Workspace Plan

Bootstrap a brand-new Proxy Workbench data directory from one local configuration file. Everything is validated offline first, staged in a private sibling directory using the application's standard writers, verified by read-back, and published atomically without replacing any existing directory.

```sh
python -m proxy_workbench.workspace_plan check examples/workspace-plan.json
python -m proxy_workbench.workspace_plan plan  --data /path/to/new-data examples/workspace-plan.json
python -m proxy_workbench.workspace_plan apply --data /path/to/new-data examples/workspace-plan.json --confirm PLAN_ID --approve-policy POLICY_ID

# Safe offline upgrade/migration of an existing managed directory into a new directory:
python -m proxy_workbench.workspace_plan plan  --data /path/to/current-data --to /path/to/upgraded-data updated-plan.json
python -m proxy_workbench.workspace_plan apply --data /path/to/current-data --to /path/to/upgraded-data updated-plan.json --confirm PLAN_ID --approve-policy POLICY_ID

# Restricted block-YAML input (requires explicit --yaml on each subcommand):
python -m proxy_workbench.workspace_plan check --yaml examples/workspace-plan.yaml
python -m proxy_workbench.workspace_plan plan  --data /path/to/new-data --yaml examples/workspace-plan.yaml
python -m proxy_workbench.workspace_plan apply --data /path/to/new-data --yaml examples/workspace-plan.yaml --confirm PLAN_ID --approve-policy POLICY_ID
python -m proxy_workbench.workspace_plan plan  --data /path/to/current-data --to /path/to/upgraded-data --yaml updated-plan.yaml
python -m proxy_workbench.workspace_plan apply --data /path/to/current-data --to /path/to/upgraded-data --yaml updated-plan.yaml --confirm PLAN_ID --approve-policy POLICY_ID
```

The shipped example includes ordered destination rules. Use the two IDs from the same preview. For a plan without rules, omit `--approve-policy`. Choose an existing private parent and a new directory name. Run the application with `--data` pointing to the new directory after verification.

## Transfer settings in the desktop app

Open **Transfer workspace settings**. To download the current configuration,
choose JSON or YAML, click **Preview export**, review the counts and confirm
**Download plan**. The desktop reads a transaction of the active database
including committed WAL changes. It exports only the portable settings listed
below. The owner chooses the file location in the browser. The CLI export
described below still requires an explicitly selected stopped workspace.

To restore settings, select a plan up to 256 KiB and choose the matching
format. Enter only a suffix, for example `team-01`. **Preview restoration**
shows the new sibling folder `workspace-team-01`, the file digest and the
planned sections. Review the actual destination rules in the input file
before approving them separately. Click **Create new workspace** and confirm
the folder. The desktop never accepts an arbitrary server path, restores over
an existing directory or switches the active workspace. Use the CLI to select
a different private parent.

Confirmations are single-use, session-local and valid for five minutes.
Changes to the file, destination, catalog definitions or exported configuration
require a new preview. The running session remains on the original data.
Open the new directory separately with `--data`. Group listeners and
schedules start disabled. No accounts, history, measurements or active jobs
move with this plan.

## Transfer linked account settings

### Link a login in the restored desktop

Open the **new** workspace. Under **My proxies**, connect the intended provider
in the system store and leave automatic refresh off. Finish any pending
provider review and stop the private gateway. Under **Traffic by account**
locate the destination login's 12-character code. The source and destination
codes can differ.

1. In **Transfer workspace settings**, expand **Link transferred settings to
   local logins**. Select the original JSON or YAML file used to create this
   workspace, with its exact bytes and format.
2. Click **Load templates and local logins**. Select the template and then a
   matching local login. Neither selector chooses a record automatically.
   The panel shows the adapter, short local code, revision and binding state.
3. Click **Compare settings**. Check the existing and proposed interval,
   lifetime cap, billing period and periodic cap. The interval applies to
   every login linked to this provider connection. Only the selected login
   receives the limits.
4. Tick the confirmation, choose **Apply to selected login** and confirm the
   displayed pair. A changed file, identity, revision, charge or affected
   login set invalidates the review. The one-use confirmation expires in
   five minutes.

After an error or missing reply, load the list again before retrying.
An existing link with identical settings is shown as already linked.
The operation does not move a template to a replacement login or overwrite a
different existing cap. The schedule, limits and pairing are saved in one
local transaction. No refresh, check or connection is started.

### Portable template format and CLI alternative

Choose **Include schedules and limits for linked logins in the system store**
in the desktop export or pass `--include-accounts` to both CLI export commands.
The preview links each portable alias to a short local code. Keep that mapping
privately for reference. The file contains only aliases, adapter names,
refresh intervals and individual limits. It carries no addresses, provider
labels, login IDs, expiry dates, keys, vault references, spent balances or
automatic activation. Previously imported templates stay in the declaration
when the live account option is off.

The `account_plans` list accepts up to 64 distinct `login-NNN` aliases. The
supported adapters are `webshare`, `proxycheap` and `proxyseller`. One adapter
has a single refresh interval per storage location, so all of its entries
must agree on a value from 15 through 1440 minutes. Both examples below
describe the same settings.

```json
{
  "schema": 1,
  "account_plans": [
    {"id":"login-001","source":"webshare","interval_minutes":90,
     "limit_mb":5000,"period":"month","limit_bytes":1000000000}
  ]
}
```

```yaml
schema: 1
account_plans:
  - id: login-001
    source: webshare
    interval_minutes: 90
    limit_mb: 5000
    period: month
    limit_bytes: 1000000000
```

`limit_mb` is the [lifetime allowance](../gateway/traffic-budget.md), 0 through
1,000,000,000,000 decimal MB. Zero leaves it unlimited. A periodic cap
uses `day` or `month` in UTC and 0 through 9,007,199,254,740,991 bytes.
Zero **blocks** transfers. Set both `period` and `limit_bytes` to JSON
or YAML null for no periodic cap. An existing different cap prevents
binding. The operation never resets measured usage.

For CLI binding, keep the exact original file. Connect the intended
provider in the destination's **system store** separately. Leave automatic
refresh off, disconnect the private gateway and close the desktop. Identify
the desired local login from its short code in the [account report](../proxies/provider-budget.md)
and `accounts`. Preview a single binding, then repeat with the returned
`bind_id`. Replace the example code and digest. Omit `--yaml` for JSON.

```sh
python -m proxy_workbench workspace-plan accounts --data ./new-workspace
python -m proxy_workbench workspace-plan bind-account --data ./new-workspace \
  --template login-001 --login 0123456789ab --yaml ./portable.yaml
python -m proxy_workbench workspace-plan bind-account --data ./new-workspace \
  --template login-001 --login 0123456789ab --yaml ./portable.yaml --confirm BIND_ID
```

Inspect `changes` and `interval_applies_to` before confirming. The interval
affects all linked logins of that local provider account. Limits apply only
to the chosen login. A held budget, active automatic refresh, conflicting
mapping, changed revision or changed plan prevents the write. A completed
binding can be repeated as a no-op. Enable automatic refresh separately
after review. Shared provider budgets, encrypted files and session stores
stay outside this transfer.

## Export the current settings

Stop the app and its workers. Select the existing workspace explicitly
with `--data` and choose a **new file outside that directory**. The first
command prints counts, warnings and an `export_id`. It creates no file.
Use that ID only after reviewing the preview.

```sh
python -m proxy_workbench workspace-plan export --data ./current --output ./portable.yaml --yaml
python -m proxy_workbench workspace-plan export --data ./current --output ./portable.yaml --yaml --confirm EXPORT_ID
python -m proxy_workbench workspace-plan check --yaml ./portable.yaml
python -m proxy_workbench workspace-plan plan --data ./new-workspace --yaml ./portable.yaml
```

For JSON choose `portable.json` and omit `--yaml` throughout. Export opens
the current database in immutable read-only mode. It uses the same
stopped-directory and file safety rules as an upgrade. It works with
ordinary workspaces as well as workspaces created from a plan. The
confirmation binds the source, destination, format and generated content.
An existing file or link is refused. Creating the new workspace is a
separate `apply` operation with its own confirmation and, for destination
rules, separate policy approval.

The file includes bundled source IDs and download pauses, the latest
active named service profiles and their default choice, pool policies,
schedule calendars and budgets, and stopped group settings including
traffic limits and ordered destination rules. Schedules are exported
disabled. System and external notifications are removed. The preview
counts these changes. History, membership, usage counters, reservations,
anonymous measurement profiles, account stores, API keys, runtime token
references and active connections stay local. Keep the file private
because it can contain your chosen names and destination rules.

An unrepresentable link stops the export. For example, a pool pinned to
an older profile revision, a private collection reference, a custom
source, a group with selected members or a group bound to a specific
target cannot safely become a broader rule on another machine. Use
[workspace transfer](../program/workspace-transfer.md) when you need the original
data and history.

### Export from the Compose volume

Stop the workspace API and any other writers before exporting. Use the same
project name as during setup. For the YAML example, run the following
commands and review the preview before replacing `EXPORT_ID`.

```sh
docker compose -p workbench-plan -f compose.workspace.yml --profile api-yaml stop api-yaml
docker compose -p workbench-plan -f compose.workspace.yml run --rm workspace-yaml export --yaml --data /app/data/workspace --output /app/data/portable.yaml
docker compose -p workbench-plan -f compose.workspace.yml run --rm workspace-yaml export --yaml --data /app/data/workspace --output /app/data/portable.yaml --confirm EXPORT_ID
```

For JSON use `api`, `workspace` and `portable.json` and omit `--yaml`.
The file stays in the named volume, outside the active workspace. Restore
into a new directory. Export omits API keys and the runtime binding.
To use `api-yaml` again, add the [variable reference](#optional-api-token-reference)
before previewing the new installation.

Both API services now stop with `SIGINT` so the server can close SQLite.
If export reports `pending_wal_changes`, check for active writers and keep
the whole volume intact. Never delete SQLite journal files to force an export.

## File format

By default (without `--yaml`), the plan file uses UTF-8 JSON, the dependency-free subset of YAML 1.2 (`.json`, `.yaml`, or `.yml` filenames are accepted). In default mode, YAML-only syntax (comments, block lists, `---`), duplicate JSON keys, `NaN`/`Infinity`, BOM, symlinks, includes (`include`, `$ref`, `path`), environment interpolation (`${VAR}`), executable code, secrets, private links, and arbitrary client URLs are refused.

With `--yaml`, `check`, `plan`, and `apply` (including `--to`) accept an explicit, dependency-free restricted block-YAML subset (`proxy_workbench/workspace/yaml.py`) that normalizes identically to JSON (`examples/workspace-plan.yaml`):
- **Allowed**: block mappings (root must be a mapping), block sequences of scalars or mappings (`- id: ...`), empty flow markers `[]`/`{}`, double/single-quoted strings, simple unquoted words, strict base-10 integers and finite decimals, `true`/`false`/`null`, and `#` comments (also screened for credentials/control chars).
- **Refused**: third-party YAML parsers, tags (`!`/`!!`), directives (`%`), anchors/aliases (`&`/`*`), merge keys (`<<`), multi-document markers (`---`/`...`), block scalars (`|`/`>`), non-empty flow syntax, BOM, tabs or control characters, invalid indentation/nesting, depth > 16, size > 256 KiB, duplicate keys, silent coercions (`yes`/`no`/`on`/`off`/`010`/`0x10`/`1_000`/`08:00`/`NaN`/`.inf`), implicit dates (`2026-12-16`), and all standard security prohibitions (includes, `${VAR}`/`$(...)`, secrets, PII/credentials, arbitrary URLs, activation flags).

```json
{
  "schema": 1,
  "name": "Example Workspace",
  "sources": {"set": "quick", "catalog_ids": ["cur-01"], "disabled_ids": ["cur-01"], "use_sources": true},
  "profiles": [{"id": "basic-service", "gallery_id": "service-basic", "is_default": true}],
  "pools": [{"id": "eu-basic", "profile": "basic-service", "collection_id": "public-base", "desired": 5, "minimum": 2, "reserve": 2}],
  "schedules": [{"id": "refill-eu-basic", "enabled": false, "pool_id": "eu-basic", "action": "refill", "kind": "interval", "interval_minutes": 30}],
  "groups": [{"id": "0123456789abcdef", "name": "EU Basic Gateway", "port": 18901, "pool_id": "eu-basic"}]
}
```

### Sections and cross-references

- **`sources`** (optional): selects explicit collectable IDs from the bundled catalog (`catalog_ids`) and/or a catalog set (`set`, except `"custom"`). Optional `disabled_ids` must be a subset of the selected IDs. Optional `catalog_revision` pins the bundled catalog revision. Writes `gui-settings.json` through `source_management.write_settings`.
- **`profiles`** (optional): verified check profiles referencing either a shipped gallery ID (`gallery_id`) or an inline service gallery entry (`entry`) using pinned catalog service presets. Validated with `profile_gallery.validate_entry` and `profile_gallery.roundtrip`. At most one profile may set `"is_default": true`. The worker resolves each rule from the installed service catalog. Demo gallery entries with separate probe definitions cannot be used in a workspace plan.
- **`pools`** (optional): named pools stored in `proxies.sqlite3` via `pools.PoolStore.create`. Each pool's `profile` must reference a logical `id` declared in `profiles`, and `collection_id` must be `"public-base"` or `"legacy-collected"`. Pools start in state `"empty"` with zero members.
- **`schedules`** (optional): saved in `proxies.sqlite3` via `scheduler.SqliteScheduleStore.save_spec`. Every schedule MUST stay disabled (`"enabled": false`, which is the default; `"enabled": true` is refused with `activation_forbidden`). Non-empty `pool_id` must reference a declared pool, and `"action": "refill"` requires `pool_id`. If specified, the schedule collection must match the linked pool. External delivery channels (`email`, `webhook`) and OS notifications are forbidden.
- **`groups`** (optional): stopped group ports saved in `group-ports.json` via `group_plan._create_group` (`selection: null`, `used_bytes: 0`, `period_start: null`, no listeners). Non-empty `pool_id` must reference a declared pool. Ports must be unique across all listed groups. Optional `destinations` rules are validated with `route_policy.Policy` and require separate confirmation.

### Optional API token reference

To opt into the Compose service `api-yaml`, add this top-level section **before**
previewing and applying the plan.

```yaml
runtime:
  api_token_env: PROXY_WORKBENCH_API_TOKEN
```

Only this exact variable name is accepted. Literal tokens, templates, other
variable names and extra runtime keys are refused. The existing `check`,
`plan` and `apply` commands need no token. The reference is part of the
approved plan. Its value stays out of plan IDs, receipts and generated files.

Set `PW_WORKSPACE_YAML_FILE` to the applied YAML file and provide
`PROXY_WORKBENCH_API_TOKEN` through the service environment. Use the same
Compose project and volume as the [workspace setup](docker.md#create-a-workspace-from-a-plan).

```sh
docker compose -p workbench-plan -f compose.workspace.yml --profile api-yaml up -d --build api-yaml
```

This optional service shares the loopback host port with `api`. Start only
one of them. Before starting `serve`, it checks the applied declaration
against the receipt, verifies that the token is present and printable ASCII
without surrounding whitespace, and checks database readiness. The API reads
the token directly from the environment. Recreate the service to rotate it.
Keep container inspection output and resolved Compose configuration private.

For a workspace accessible on the host the following command checks the
binding and environment offline, without starting a service. It permits
normal database changes after setup. It requires the original declaration
bytes and the matching normalized plan.

```sh
python -m proxy_workbench workspace-plan check-runtime --yaml --data /path/to/data plan.yaml
```

## Plan, apply, no-op, and conflict

1. `check FILE [--strict]` runs offline static, security, cross-reference, and round-trip checks without reading or creating any data directory. Exit code `0` means clean, `1` means findings (`--strict` also fails on warnings).
2. `plan --data DIR FILE` is strictly read-only:
   - If `DIR` does not exist, it returns `status: "create"`, `plan_id` (covering the resolved target path, normalized plan SHA-256, raw source SHA-256, and catalog hashes), and `policy_id` if any group defines `destinations`.
   - If `DIR` was created from the same input bytes, normalized plan and catalog definitions, and the receipt, file hashes and stored state still agree, it returns `status: "noop"` with `will_write: false`.
   - If `DIR` already exists as an unmanaged directory, has manual edits, extra files, or was created from a different plan, `plan` returns `status: "conflict"` and exits with `2`.
3. `apply --data DIR FILE --confirm PLAN_ID --approve-policy POLICY_ID`:
   - Refuses stale or missing `--confirm`, missing or stale `--approve-policy` (identical contract to `group-plan`), or any `conflict`.
   - For `"noop"`, only reads existing files and returns `applied: false, status: "noop"`.
   - For `"create"`, builds the entire configuration inside a private sibling staging directory (`0o700`), verifies every written artifact by read-back (`gui-settings.json`, read-only SQLite `proxies.sqlite3`, `group-ports.json`), writes `workspace-plan.state.json`, and publishes atomically without replacing any existing target (`renameatx_np(..., RENAME_EXCL)` on macOS, `renameat2(..., RENAME_NOREPLACE)` on Linux, `os.rename` on Windows).

### Verify the installation before first use

Run `plan` again with the **same file, format and directory** before opening
the app. For the shipped YAML example, use the new `plan_id` from the
`noop` preview in the second command.

```sh
python -m proxy_workbench workspace-plan plan --data /path/to/new-data --yaml examples/workspace-plan.yaml
python -m proxy_workbench workspace-plan apply --data /path/to/new-data --yaml examples/workspace-plan.yaml --confirm NOOP_PLAN_ID
```

For JSON use `examples/workspace-plan.json` and omit `--yaml` throughout.
Reusing the creation ID gives `stale_plan`. Omit `--approve-policy` for
`noop`. The command returns `applied: false` without rewriting files.

The final receipt and database check runs in the temporary directory.
If creation exits with code 2 and reports `storage_failed` or
`verification_failed`, check free space and permissions, then repeat
the preview. Keep any existing destination intact.

Open the verified directory with `--data`. Check that the disabled schedule
`refill-eu-basic` uses `eu-basic`. The two stopped groups on ports 18901 and
18902 should use `eu-basic` and `qa-demo` respectively. After opening the
workspace, runtime files can cause a new preview to report `conflict`.

### Review schedules before applying

Inspect `summary.schedules` in `check` and `sections.schedules` in a successful
`plan`. Each entry includes the effective collection (inherited from the pool
when linked), action, time zone, interval or daily slots, allowed windows,
quiet hours, and catch-up settings. Times use the scheduler's normalized
format. Free-text calendar labels stay out of these reports.

An upgrade can preserve an unchanged schedule that someone enabled in the
application. In that case the preview and upgrade result show `enabled: true`
and the warning `schedule_runtime_enabled_preserved`. The plan file itself
must still omit `enabled` or set it to false.

After upgrading an unused profile, run `plan --data NEW FILE` with the same
input and format. The verifier checks the installed revision against the
receipt, including revisions above 1. An otherwise pristine installation
returns `noop`. User files or runtime changes still require the upgrade workflow.

## Limitations

- **Initial mode (`plan` / `apply` without `--to`)**: creates only brand-new directories or confirms `noop` on an unmodified creation. After first use, Workbench adds locks, logs, or runtime state, so `plan` without `--to` reports `conflict`.
- **Upgrade mode (`--data CURRENT --to NEW`)**:
  - Works strictly offline on a **stopped** directory that was initialized with `workspace-plan` (contains a valid `workspace-plan.state.json` manifest). Unmanaged directories, running instances (held lock files or control sockets), pending SQLite WAL/SHM/journal sidecars, symlinks, hard links, and damaged files are refused.
  - Never modifies `CURRENT` and never writes into an existing `NEW` directory. All updates are staged in a private sibling directory (`0o700`), verified by read-back (managed sections, user files, user profiles/pools/schedules/groups, and SQLite history tables), and published atomically into `NEW`.
  - The preview shows section changes and counts of preserved user objects. It keeps existing profile names, filenames and source and destination paths out of the report. Cancelling means stopping after preview. A changed input, source file or destination requires a fresh confirmation.
  - Alongside the managed files, the upgrade accepts validated saved views, the local denylist and UTF-8 notes in `notes/*.txt` with simple filenames. Inactive lock files and the previous GUI address are local to the old process. The password of the rotating gateway stays behind too: the new directory gets its own, so enter it in your programs again. Your answer to the invitation and the choice about the line with the address (`project-sign.json`) come along. Unknown files, private stores, credentials, device grants, API keys, unsupported database tables, triggers and unfinished jobs block the upgrade. Keep the original directory intact. The separate [workspace transfer](../program/workspace-transfer.md) supports encrypted personal files.
  - An upgrade cannot re-enable disabled downloads, remove a group budget, increase its allowance or change its accounting period. It can add catalog sources and profiles, update unused managed profiles and compatible pools, add disabled schedules and stopped groups, and edit compatible settings.
  - Refuses ambiguous or destructive changes instead of guessing: catalog downgrades, removing managed sources/profiles, changing pool `collection_id` or `profile`, modifying a profile currently used by a pool, editing a runtime-enabled schedule (unchanged enabled schedules are preserved with a warning), port collisions with untouched user groups, modifying budgets of reserved groups, or removing existing `destinations` rules.
  - Adding or changing group `destinations` rules requires a separate `--approve-policy POLICY_ID` printed by the same `plan --to` preview. After migration, launch Workbench with `--data /path/to/upgraded-data`.
- **No activation or network I/O**: schedules added or updated stay `enabled: false`, group listeners stay stopped, and no source downloads, scans, or pool refills are executed.
- **Bundled catalogs only**: arbitrary client source URLs, custom probe targets and demo-only references, credentials, private links, file includes, and environment interpolation are forbidden.
- **Host ports not probed**: `check` and `plan` verify port uniqueness within the workspace plan (and existing groups during upgrade), not whether a port is currently free on the OS.

---

## Декларативный план рабочего пространства

Создание новой директории данных Proxy Workbench из одного локального файла конфигурации. Все секции проверяются совместно в офлайне, собираются во временном приватном каталоге штатными средствами записи, полностью перечитываются для верификации и публикуются атомарно без замены существующей директории.

### Перенос через настольное приложение

1. В блоке **Перенос настроек рабочего пространства** выберите JSON или YAML и нажмите **Посмотреть состав выгрузки**. Панель читает сохранённые настройки текущего приложения. Несохранённые изменения формы не попадут в файл.
2. Посмотрите, сколько расписаний будет отключено, сколько внешних уведомлений и безымянных профилей будет пропущено. Нажмите **Скачать план** и подтвердите выгрузку. Храните файл в закрытой папке. В нём могут быть имена профилей, теги и правила сайтов.
3. Для восстановления выберите файл до 256 КиБ и проверьте формат. Если в файле с расширением `.yaml` записан JSON, выберите JSON вручную. Укажите суффикс, например `team-01`. Разрешены латинские буквы, цифры, дефис и подчёркивание. Первый знак должен быть буквой или цифрой. Максимальная длина — 48 знаков.
4. Нажмите **Посмотреть план восстановления**. Папка `workspace-team-01` будет создана рядом с текущей папкой данных. Сверьте SHA-256, состав источников, профили, размеры пулов, расписания и порты. Для групп с правилами назначения просмотрите сами правила в файле и дайте отдельное согласие. В панели показаны только количества разрешений и запретов.
5. Нажмите **Создать рабочее пространство** и подтвердите имя. Исходная папка останется активной. Для работы с копией откройте приложение отдельно с параметром `--data`, указав путь к новой папке.

Панель не заменяет существующие каталоги и не принимает произвольный путь от браузера. Если имя занято, выберите другой суффикс. Если родительский каталог общий или недоступен для безопасной записи, используйте команды ниже с отдельным личным каталогом. При потере ответа сначала убедитесь, что папка ещё не появилась.

Одноразовое подтверждение действует пять минут в текущем сеансе. После смены файла, формата, выбранного имени или выгружаемых настроек повторите предпросмотр. Если настройки нельзя воспроизвести без потерь, например у группы выбрана конкретная выборка адресов, экспорт остановится. Записи личного хранилища, ключи, история, расход трафика, результаты измерений и состав пулов остаются в текущей папке. Используйте [перенос рабочего пространства](../program/workspace-transfer.md), если требуется отдельный перенос поддерживаемых личных данных.

```sh
python -m proxy_workbench.workspace_plan check examples/workspace-plan.json
python -m proxy_workbench.workspace_plan plan  --data /path/to/new-data examples/workspace-plan.json
python -m proxy_workbench.workspace_plan apply --data /path/to/new-data examples/workspace-plan.json --confirm PLAN_ID --approve-policy POLICY_ID

# Безопасное офлайн-обновление и перенос уже инициализированного каталога в новый каталог:
python -m proxy_workbench.workspace_plan plan  --data /path/to/current-data --to /path/to/upgraded-data updated-plan.json
python -m proxy_workbench.workspace_plan apply --data /path/to/current-data --to /path/to/upgraded-data updated-plan.json --confirm PLAN_ID --approve-policy POLICY_ID

# Читаемый блочный YAML (только с явным флагом --yaml на каждой подкоманде):
python -m proxy_workbench.workspace_plan check --yaml examples/workspace-plan.yaml
python -m proxy_workbench.workspace_plan plan  --data /path/to/new-data --yaml examples/workspace-plan.yaml
python -m proxy_workbench.workspace_plan apply --data /path/to/new-data --yaml examples/workspace-plan.yaml --confirm PLAN_ID --approve-policy POLICY_ID
python -m proxy_workbench.workspace_plan plan  --data /path/to/current-data --to /path/to/upgraded-data --yaml updated-plan.yaml
python -m proxy_workbench.workspace_plan apply --data /path/to/current-data --to /path/to/upgraded-data --yaml updated-plan.yaml --confirm PLAN_ID --approve-policy POLICY_ID
```

В примере используются два профиля штатного каталога. Проверяющий модуль должен уметь найти каждую цель по её идентификатору. Демонстрационные профили с отдельными описаниями запросов для этого режима не подходят. Коллекция расписания должна совпадать с коллекцией указанного пула.

Если план не содержит правил назначения, опустите `--approve-policy`. Сохраните исходный файл без изменений. При повторном чтении сверяются его байты, определения каталогов, квитанция и записанные настройки. После первого запуска приложения в каталоге могут появиться служебные файлы. В таком случае команда сообщит о конфликте и сохранит каталог без изменений.

### Проверка установки перед первым запуском

До открытия приложения повторите `plan` с тем же файлом, форматом и каталогом.
Для примера YAML подставьте во вторую команду новый `plan_id` из ответа `noop`.

```sh
python -m proxy_workbench workspace-plan plan --data /path/to/new-data --yaml examples/workspace-plan.yaml
python -m proxy_workbench workspace-plan apply --data /path/to/new-data --yaml examples/workspace-plan.yaml --confirm NOOP_PLAN_ID
```

Для JSON укажите `examples/workspace-plan.json` и опустите `--yaml` во всех
командах. Старый идентификатор создания даст `stale_plan`. При `noop` опустите
`--approve-policy`. Команда вернёт `applied: false` и сохранит файлы без изменений.

Последняя проверка квитанции и базы проходит во временной папке.
Если команда завершилась с кодом 2 и ошибкой `storage_failed` или
`verification_failed`, проверьте свободное место и права доступа, затем
повторите предпросмотр. Существующую целевую папку оставьте без изменений.

Откройте проверенную папку через `--data`. В приложении проверьте, что
выключенное расписание `refill-eu-basic` связано с пулом `eu-basic`, а две
остановленные группы на портах 18901 и 18902 привязаны к `eu-basic` и
`qa-demo` соответственно.

### Экспорт текущей конфигурации

Закройте приложение и фоновые обработчики. Укажите рабочую папку явно
и выберите новый файл за её пределами. Первая команда показывает
количество объектов, предупреждения и `export_id`. Вторая создаёт файл
после подтверждения. Для блочного YAML используйте расширение `.yaml`
и добавляйте `--yaml` на каждом шаге.

```sh
python -m proxy_workbench workspace-plan export --data ./current --output ./portable.json
python -m proxy_workbench workspace-plan export --data ./current --output ./portable.json --confirm EXPORT_ID
python -m proxy_workbench workspace-plan check ./portable.json
python -m proxy_workbench workspace-plan plan --data ./new-workspace ./portable.json
```

Исходная база открывается только для чтения. Экспорт сохраняет выбор
источников встроенного каталога, отключённые загрузки, текущие именованные
профили сервисов, настройки пулов, расписания и их бюджеты, группы, лимиты
трафика и правила назначения. В копии расписания отключены. Системные
и внешние уведомления исключены. Счётчики расходов, история, адреса
участников, ключи и личные хранилища остаются в исходной папке.
Имена и правила назначения могут быть частными. Храните файл у себя.

Если пул связан со старой ревизией профиля либо группа ограничена
выбранными участниками или конкретной целью, экспорт остановится.
Формат плана также не поддерживает произвольные источники и ссылки на
частные коллекции. Существующие файлы и ссылки не перезаписываются.
Для создания нового рабочего пространства нужен отдельный `apply`
с подтверждениями из его собственного предпросмотра.

### Экспорт из тома Compose

Остановите API и другие процессы, которые пишут в базу. Укажите то же имя
проекта, что при установке. Для YAML выполните команды ниже. Перед последней
командой сверьте предпросмотр и подставьте полученный `EXPORT_ID`.

```sh
docker compose -p workbench-plan -f compose.workspace.yml --profile api-yaml stop api-yaml
docker compose -p workbench-plan -f compose.workspace.yml run --rm workspace-yaml export --yaml --data /app/data/workspace --output /app/data/portable.yaml
docker compose -p workbench-plan -f compose.workspace.yml run --rm workspace-yaml export --yaml --data /app/data/workspace --output /app/data/portable.yaml --confirm EXPORT_ID
```

Для JSON используйте `api`, `workspace` и `portable.json`, опустите `--yaml`.
Файл останется в именованном томе за пределами рабочей папки. Восстанавливайте
настройки в новый каталог. Ключи API и ссылка на переменную окружения
не переносятся. Если нужен `api-yaml`, верните в план ссылку из следующего
раздела до предпросмотра новой установки.

При остановке оба сервиса API получают `SIGINT`, чтобы сервер успел закрыть
SQLite. При ошибке `pending_wal_changes` проверьте, остались ли процессы,
которые пишут в базу. Сохраните весь том. Не удаляйте журналы SQLite вручную.

### Ссылка на переменную для API

Если нужен сервис Compose `api-yaml`, перед просмотром и применением добавьте
в план раздел верхнего уровня.

```yaml
runtime:
  api_token_env: PROXY_WORKBENCH_API_TOKEN
```

Разрешено только это имя. Значение токена, шаблоны, другие имена и лишние
поля отклоняются. Командам `check`, `plan` и `apply` токен не нужен.
Укажите путь к применённому файлу в `PW_WORKSPACE_YAML_FILE`, передайте
`PROXY_WORKBENCH_API_TOKEN` через окружение сервиса и выберите тот же проект
Compose и том данных, что при создании рабочего пространства.

```sh
docker compose -p workbench-plan -f compose.workspace.yml --profile api-yaml up -d --build api-yaml
```

Сервисы `api` и `api-yaml` занимают один порт. Запускайте только один из них.
Перед запуском API команда `check-runtime` сверяет исходный файл и
нормализованный план с квитанцией, затем проверяет наличие и формат токена.
Для проверки на хосте без запуска сервиса используйте
`python -m proxy_workbench workspace-plan check-runtime --yaml --data /путь/к/данным plan.yaml`.
Сам токен считывает `serve` из окружения. При смене токена пересоздайте
сервис. Повторно применять план не требуется. Не публикуйте вывод проверки
окружения контейнера или развёрнутую конфигурацию Compose.

### График обновления и лимиты личных записей

Включите флажок **Включить график и лимиты связанных записей системного хранилища**. Для командной строки добавьте `--include-accounts` при предпросмотре и при подтверждении экспорта. В предпросмотре запомните соответствие шаблона `login-001` местному коду нужной записи. В файл войдут только псевдоним, адаптер, интервал и два числовых лимита. Если флажок снят, сохраняются уже перенесённые шаблоны без чтения действующих личных записей.

При восстановлении проверьте список и отдельно согласитесь сохранить шаблоны. Они остаются в квитанции нового пространства. Аккаунты не подключаются. Для привязки нужен тот же файл плана, без изменений, включая комментарии.

#### Привязка в настольном приложении

1. Откройте **новое** рабочее пространство. В разделе **Мои прокси** подключите нужного провайдера в системном хранилище. Оставьте автоматическое обновление выключенным. Завершите предпросмотр импорта провайдера и остановите личный шлюз. В разделе **Трафик по аккаунтам** найдите местный код нужной записи из 12 знаков. Код в новом пространстве может отличаться от исходного.
2. Вверху блока **Перенос настроек рабочего пространства** раскройте **Связать перенесённые настройки с местными записями**. Выберите исходный файл плана и формат JSON или YAML. Нажмите **Загрузить шаблоны и местные записи**.
3. Выберите шаблон и запись того же провайдера вручную. Сверьте местный код и ревизию. Нажмите **Сравнить настройки**. В таблице показаны прежние и будущие значения. Обратите внимание на число записей с общим интервалом обновления. Изменение лимитов касается только выбранной записи.
4. Отметьте согласие, нажмите **Применить к выбранной записи** и подтвердите показанную пару. Подтверждение одноразовое, действует пять минут. При изменении файла, привязки, ревизии, лимита, расхода или состава затронутых записей повторите сравнение. Для другой записи потребуется собственное подтверждение.

Если ответ не получен, снова загрузите список. Пометка **Связано** показывает зарегистрированную привязку. Повторное сравнение с теми же настройками не запускает запись заново. Исчезнувшую запись нельзя заменить другой под прежней привязкой. При конфликте лимитов сначала просмотрите действующие ограничения в **Трафике по аккаунтам**. Привязка не запускает синхронизацию и не включает таймер.

#### Альтернатива через CLI

1. В новом пространстве отдельно подключите нужного провайдера в системном хранилище. Оставьте автоматическое обновление выключенным. Остановите личный шлюз и закройте приложение.
2. Выполните `python -m proxy_workbench workspace-plan accounts --data ./new-workspace`. Найдите код по соответствующей записи в [отчёте по аккаунтам](../proxies/provider-budget.md). Коды исходного и нового пространства могут различаться.
3. Выполните `python -m proxy_workbench workspace-plan bind-account --data ./new-workspace --template login-001 --login 0123456789ab --yaml ./portable.yaml`, подставив местный код. Для JSON опустите `--yaml`. Сверьте изменения `changes` и число записей `interval_applies_to`, на которые распространяется интервал.
4. Повторите эту команду с `--confirm BIND_ID` из предпросмотра. Сохранение лимитов и интервала проходит в одной транзакции. Автообновление включается отдельно самим владельцем.

Интервал от 15 до 1440 минут общий для записей одного подключения. Лимиты применяются только к выбранной записи. Ноль в `limit_mb` означает отсутствие общего лимита за весь срок. Ноль в `limit_bytes` закрывает передачу. Если периодический лимит не нужен, укажите `null` в `period` и `limit_bytes`. Разные интервалы одного адаптера, незакрытый резерв, несовпадение провайдера или уже установленный другой лимит приводят к отказу. При изменении записи запросите новый предпросмотр.

Временные записи, зашифрованные файлы, общие лимиты по названию провайдера, даты окончания и накопленные расходы не переносятся. Перед использованием сопоставьте оставшийся трафик с данными провайдера. Новые команды переноса аккаунтов пока не запускались.

### Обновление и миграция в новый каталог (`--to`)

- **Офлайн и без изменения текущей папки**: режим `--data CURRENT --to NEW` работает только при полностью остановленном приложении, никогда не изменяет файлы в `CURRENT` и не записывает поверх существующей папки `NEW`.
- **Только управляемые каталоги**: `CURRENT` должен содержать корректный манифест `workspace-plan.state.json`. Каталоги без манифеста, с запущенным экземпляром (активные lock-файлы или сокет управления), незавершёнными файлами WAL/SHM/journal, симлинками, жёсткими ссылками или частичными повреждениями отклоняются.
- План показывает изменения по разделам и количество сохраняемых объектов. Имена существующих пользовательских профилей, файлов и пути к папкам остаются закрытыми. Для отмены достаточно остановиться после просмотра. При изменении исходных файлов или пути назначения потребуется новый план.
- Кроме управляемых файлов переносятся проверенные сохранённые представления, локальный список запретов и текстовые заметки UTF-8 с простыми именами в `notes/*.txt`. Файлы блокировки и адрес старого процесса остаются в исходной папке. Пароль ротирующего шлюза тоже: для новой папки создаётся свой, поэтому укажите его в программах заново. Ответ на приглашение и выбор о строке с адресом проекта (`project-sign.json`) переносятся. Неизвестные файлы, личные хранилища, признаки учётных данных, разрешения устройств, ключи API, посторонние таблицы, триггеры и незавершённые задания блокируют обновление. Сохраните исходную папку целиком. Для зашифрованного личного файла предусмотрен отдельный [перенос рабочего пространства](../program/workspace-transfer.md).
- Обновление не включает отключённые загрузки, не снимает и не увеличивает лимит группы, не меняет его период.
- **Отказ при неоднозначности и потерях**: даунгрейд каталога, удаление управляемых источников или профилей, смена `collection_id` или `profile` у пула, изменение используемого профиля, правка расписания с `enabled: true`, конфликт портов с пользовательской группой и удаление `destinations` отклоняются без записи.
- **Подтверждения и запуск**: `apply --to` проверяет привязку `PLAN_ID` к исходной папке, целевому пути, снимку исходных файлов и плану. При добавлении или изменении правил `destinations` требуется отдельное подтверждение `--approve-policy POLICY_ID`. После миграции запускайте приложение с `--data /path/to/upgraded-data`.

### Проверка расписаний и повторного применения

Команда `check` показывает расписания в `summary.schedules`, а успешный
`plan` — в `sections.schedules`. Перед применением проверьте коллекцию
связанного пула, действие, часовой пояс, интервал или дни и часы запуска,
разрешённые окна, тихие часы и параметры обработки пропущенных запусков.
Подписи временных окон в отчёт не попадают.

Если пользователь включил расписание в приложении и план его не меняет,
при переносе `plan --to` и `apply --to` показывают `enabled: true` и
предупреждение `schedule_runtime_enabled_preserved`. Включить расписание
через YAML по-прежнему нельзя.

После обновления неиспользуемого профиля повторный `plan --data NEW FILE`
сверяет ревизию с квитанцией, в том числе для второй и последующих ревизий.
При совпадении файла и настроек в чистом каталоге результат — `noop`.

### Ограничения и гарантии

- **Режим без `--to` (новая инсталляция)**: `apply` никогда не изменяет и не перезаписывает существующие пользовательские директории и файлы. Повторный `plan`/`apply` для неизменённой конфигурации сообщает `noop`, а при ручных изменениях, следах работы приложения или чужой директории — `conflict`.
- **Без активации и сети**: добавляемые и обновляемые расписания остаются с `"enabled": false` (`"enabled": true` в файле плана запрещён), группы остаются остановленными без запущенных сокетов, внешние каналы (`email`/`webhook`) и сетевые обращения не выполняются.
- **Без секретов, произвольных URL и выполнения кода**: запрещены произвольные клиентские URL, учётные данные, приватные ключи/ссылки, файловые включения, подстановки переменных окружения, дубликаты ключей и неявные преобразования. Без `--yaml` принимается только UTF-8 JSON; с явным флагом `--yaml` разрешён ограниченный блочный YAML (`proxy_workbench/workspace/yaml.py`: блочные словари и списки `- id: ...`, списки строк, строки в кавычках и простые слова, `int`, `bool`, `null`, `#`-комментарии) без тегов, подстановок, anchors/aliases, `<<`, `---`/`...`, BOM, управляющих символов, неверной вложенности, неявных дат и сторонних библиотек, с тем же нормализованным представлением и проверками, что и для JSON (`examples/workspace-plan.yaml`).
- **Отдельное подтверждение политик групп**: при добавлении или изменении `destinations` в группах требуется `--approve-policy POLICY_ID` из того же вывода `plan`, аналогично `group-plan`.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
