# Локальная галерея профилей проверки (Н35)

Галерея — это набор JSON-файлов `examples/gallery/<id>.json`. Каждый файл
содержит один профиль проверки (`profiles.ProfileSpec`) и всё, что нужно
ревьюеру. Модуль `proxy_workbench/profile_gallery.py` работает без сети и без
вашей базы. Сам он пишет только **новый** файл, и только после строгой проверки
и прогона через штатный `profiles.import_profile` во временной синтетической
базе.

## Команды

Все команды запускаются из корня репозитория:

```sh
# Проверка для PR: строгая схема, правила, дубли/затенение и прогон через импорт.
python -m proxy_workbench.profile_gallery check                 # examples/gallery
python -m proxy_workbench.profile_gallery check path/to/new.json --json

# Импорт: запись галереи -> новый файл в формате штатного импорта профиля.
python -m proxy_workbench.profile_gallery build examples/gallery/service-basic.json \
    --out /tmp/service-basic.import.json

# Экспорт: профиль -> новая запись галереи.
python -m proxy_workbench.profile_gallery export --document exported.json \
    --id my-profile --title "..." --summary "..." --maintainer "..." --out my-profile.json
python -m proxy_workbench.profile_gallery export --db <папка данных> --name "Имя профиля" \
    --id my-profile --title "..." --summary "..." --maintainer "..." --out my-profile.json
```

Коды выхода: `0` — успешно, `1` — проверка нашла ошибки, `2` — запрос отклонён
(сообщение с кодом `E_GALLERY_*` выводится в stderr). `--db` открывает базу
только для чтения. Для демо-профилей добавьте `--gallery examples/gallery`:
описания демо-целей берутся оттуда. `--out` никогда не перезаписывает
существующий файл и не идёт по симлинкам.

Файл, созданный `build`, принимает штатный импорт:

```python
from proxy_workbench import profiles
store = profiles.open_store(data_dir)
profiles.import_profile(store, open('/tmp/service-basic.import.json', encoding='utf-8').read())
```

Из кода можно вызвать `profile_gallery.install(store, entry)`. Он работает
поверх `import_profile` и никогда не заменяет существующий профиль. Режим
`on_conflict='fail'` отклоняет занятое имя. Режим `'reuse'` возвращает
существующий профиль, только если его содержимое совпадает. Отклоняются и
похожие имена, которые отличаются регистром, пробелами или формой Unicode,
и имена профилей из архива.

## Установка в базу Workbench (`install`)

```sh
# 1. План: база только читается, ничего не записывается.
python -m proxy_workbench.profile_gallery install service-basic --db <папка данных или файл базы>
python -m proxy_workbench.profile_gallery install path/to/entry.json --db <база> --json

# 2. Запись: только с sha256 из плана, то есть именно для просмотренного файла.
python -m proxy_workbench.profile_gallery install service-basic --db <база> \
    --confirm-sha256 <sha256 из плана>
```

* Аргумент — файл записи или `id` записи штатной галереи (`examples/gallery/<id>.json`).
* `--db` обязателен. База должна уже существовать: `install` её не создаёт и
  не мигрирует. Чужая база без таблицы `profiles` отклоняется (`E_DATA_DB_FOREIGN`).
* Без `--confirm-sha256` команда только показывает план: запись, sha256 файла,
  имя и digest профиля, цели, базу и действие (`create`, `reuse` или отказ
  с причиной). Основной файл базы не меняется. SQLite может создать пустые
  служебные `-wal`/`-shm`, как при любом чтении базы в режиме WAL.
* `--confirm-sha256` — полный sha256 из плана. Файл читается один раз, и хеш
  считается от тех же байтов, из которых собрана запись. Файл, изменённый или
  подменённый после просмотра, отклоняется (`E_GALLERY_CONFIRM`). Симлинк
  вместо файла тоже не принимается.
* `--reuse`: если профиль с тем же именем и тем же содержимым уже есть, он
  используется, база не меняется. Без флага занятое имя — отказ. Профиль
  с другим содержимым, похожим именем или в архиве не заменяется никогда.
* Проверка конфликтов, вставка и чтение новой строки через `ProfileStore`
  идут в одной транзакции `BEGIN IMMEDIATE`. При любой ошибке транзакция
  откатывается, и база остаётся прежней. Параллельные установки
  выстраиваются в очередь: создаётся ровно один профиль, остальные получают
  отказ или `reuse`. Если база занята дольше 5 секунд, команда завершается
  с `E_GALLERY_IO` без изменений.
* Коды выхода: `0` — план без отказа или успешная запись, `2` — отказ.
* Сеть не используется, профиль не запускается, секреты не выводятся: в план
  попадают только имя, digest и идентификаторы целей.

Из кода: `read_install_source(path_or_id)`, `plan_install(db, source,
on_conflict='fail'|'reuse')`, `apply_install(db, source, confirm_sha256=...,
on_conflict=...)`. Тесты: `python -m unittest tests.test_gallery_install`.

После установки откройте профиль по ID через `proxy-workbench profile show ID --data DATA --json` или по точному имени через `proxy-workbench profile show --name "Имя профиля" --data DATA --json`. Если имя одной записи совпадает с ID другой, явный `--name` отдаёт приоритет имени, а позиционный аргумент отдаёт приоритет ID.

## Формат записи (version 1)

```json
{
  "kind": "proxy-workbench/profile-gallery", "version": 1,
  "id": "service-basic", "class": "service",
  "title": "...", "summary": "...", "maintainer": "...",
  "profile": {"name": "...", "digest": "<sha256 config>", "config": { ProfileSpec.as_dict() }},
  "presets": {"google-204": 1, "cloudflare-trace": 1}
}
```

* `class: "demo"`: профиль для локальной QA. Цели называются `demo.<имя>`,
  имя профиля начинается с `[demo] `. Поле `probes` описывает каждую цель:
  `url` (только хосты `*.invalid`), `method` (`GET`/`HEAD`), `statuses` и
  `headers` (только безопасные заголовки каталога).
* `class: "service"`: цели — сервисы штатного каталога
  (`proxy_workbench/data/service_sets.json`). В `presets` указаны их
  закреплённые версии. Своих адресов в записи нет: реальные данные попадают
  в галерею только через проверенный каталог.
* `config` должен быть в канонической форме `ProfileSpec.as_dict()`, а
  `digest` — совпадать с ней. Имя файла — `<id>.json`, размер — до 64 КиБ.
  Неизвестные поля, повторяющиеся ключи, `NaN` и BOM отклоняются.

## Что галерея не принимает

Запросы `POST`, вход в аккаунты (`login`, `oauth`, `oidc`, `sso` и т. п.),
пароли, токены, cookie и прочие учётные данные. Также не принимаются капчи,
обход защиты или DPI и параметры запроса, похожие на секрет (`token`, `key`,
`sig`, `session` и т. п.), а также длинные значения параметров. Под запрет
попадают IP-адреса (включая private), локальные хосты (`.local`, `.lan`,
`.internal` и т. п.), адреса и e-mail в описаниях, невидимые и bidi-символы.
Сервис каталога, который нарушает эти правила (например,
`microsoft-oidc-discovery`), в галерее использовать нельзя.

## Защита от затенения

* Демо-цель не может совпадать с идентификатором сервиса каталога.
* Внутри галереи `id`, имя профиля (NFKC + регистр) и содержимое (`digest`)
  уникальны.
* Одну демо-цель нельзя по-разному описать в двух файлах.
* При импорте существующий профиль не заменяется (см. `install`).

Файл читается только как JSON: никакого YAML, pickle или `eval`. Код из файла
галереи не выполняется.

## Как устроена проверка

`check` проверяет каждый файл и затем прогоняет запись по цепочке
`to_import_document` → `profiles.import_profile` → `profiles.export_profile` →
`entry_from_export`. Прогон идёт в свежей базе `db.migrate()` во временном
каталоге. Запись должна вернуться без изменений. Тесты:
`python -m unittest tests.test_profile_gallery`. Они идут под
`tests.offline_guard.offline_network()`.
