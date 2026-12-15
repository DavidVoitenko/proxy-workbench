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
