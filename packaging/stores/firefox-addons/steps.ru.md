# Firefox Add-ons (AMO): шаги для публикации

Сверено с официальной документацией Extension Workshop (`extensionworkshop.com`).

## Что уже готово

- Архив: `../packages/proxy-workbench-extension-firefox-store.zip` (MV2, `gecko.id = browser-proxy@proxy-workbench.org`, добавлено обязательное поле `data_collection_permissions: {"required": ["none"]}`, без тестовых адресов в CSP, прошёл проверку `lint_extension.py`).
- Тексты (24 языка, имя до 50, краткое описание до 250 знаков): `listings.json`.
- Скриншоты `1280×800` (4 шт.): `../assets/extension/shot-01-connected-1280x800.png`, `shot-02-countries-1280x800.png`, `shot-03-site-rules-1280x800.png`, `shot-04-gateway-privacy-1280x800.png`.
- Ответы на вопросы формы и пояснения по `<all_urls>`: `answers.md`.

## Шаги на addons.mozilla.org

1. Войдите в Developer Hub на `https://addons.mozilla.org/developers/`.
2. Нажмите **Submit a New Add-on** и выберите **On this site** (публикация в каталоге AMO).
3. Загрузите `../packages/proxy-workbench-extension-firefox-store.zip`.
4. На вопрос о минифицированном коде выберите **No** (все файлы внутри архива читаются без сборки и минификации).
5. На странице описания:
   - Добавьте `title`, `summary` и `description` из `listings.json` для нужных языков.
   - Выберите категорию **Privacy & Security** и лицензию **AGPL-3.0-only**.
   - Укажите домашнюю страницу `https://proxyworkbench.com` и страницу политики `https://proxyworkbench.com/privacy.html`.
   - Загрузите 4 скриншота `1280×800`.
6. В поле **Notes to Reviewer** вставьте пояснение про `<all_urls>` для `proxy.onRequest`, опциональные права `webRequest`/`webRequestBlocking` и команду сборки из `answers.md`.
7. Отправьте дополнение на проверку. По желанию локально можно дополнительно прогнать официальный `npx web-ext lint -s <распакованный_архив>`.

Если что-то не сработало, спросите ИИ или напишите проекту.
