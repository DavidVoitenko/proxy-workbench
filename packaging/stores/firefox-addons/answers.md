# Firefox Add-ons (AMO): ответы для формы (сверено по коду `extensions/browser/`)

Пакет для загрузки: `packaging/stores/packages/proxy-workbench-extension-firefox-store.zip`
Manifest: MV2, `browser_specific_settings.gecko.id = "browser-proxy@proxy-workbench.org"`, `strict_min_version = "109.0"`.
В store-сборке добавлено обязательное поле `data_collection_permissions`:

```json
"data_collection_permissions": {
  "required": ["none"]
}
```

## Сбор данных (`data_collection_permissions`)

**Ответ: `required: ["none"]`.**
Разработчик не собирает и не передаёт личные данные, историю, телеметрию или отчёты об ошибках. Все настройки и кэш хранятся локально в `browser.storage.local`.

Оговорка для ревьюера:
- Когда пользователь сам нажимает «Подключить» к бесплатному прокси, трафик браузера идёт через выбранный внешний прокси (перед первым подключением показывается экран согласия, а незашифрованный `http://` блокируется в `shared/pac.js`).
- Кнопка «Проверить IP и WebRTC» работает только по клику и делает один запрос к `https://api64.ipify.org/` без cookie и referrer (`shared/visibility.js`).

## Обоснование прав (`manifest.firefox.json`)

| Право | Где используется | Зачем нужно |
| --- | --- | --- |
| `proxy` | `firefox/adapter.js` (`browser.proxy.onRequest`, `browser.proxy.onError`) | Маршрутизация запросов браузера через выбранный прокси, включая режим «Только эта вкладка». |
| `storage` | `firefox/adapter.js` (`browser.storage.local`) | Локальные настройки, кэш списка прокси и состояние подключения. |
| `alarms` | `firefox/adapter.js` (`browser.alarms`) | Проверка работоспособности текущего прокси и переключение при сбое. |
| `privacy` | `firefox/adapter.js` (`browser.privacy.network.webRTCIPHandlingPolicy`) | Ограничение не проксированного UDP в WebRTC при активном подключении. |
| `<all_urls>` | `firefox/adapter.js` (`browser.proxy.onRequest.addListener(..., { urls: ['<all_urls>'] })`) | В Firefox MV2 слушатель `proxy.onRequest` требует разрешения на все URL, чтобы применять правила маршрутизации. |
| `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/*` | `shared/constants.js` | Список проверенных бесплатных прокси. |
| `https://raw.githack.com/DavidVoitenko/proxy-workbench/*` | `shared/constants.js` | Зеркало списка. |
| `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/*` | `shared/constants.js` | Второе зеркало списка. |
| `https://www.gstatic.com/generate_204` | `shared/constants.js`, `shared/runtime.js` | Проверка доступности прокси (HTTP 204). |
| `optional_permissions`: `webRequest`, `webRequestBlocking` | `firefox/adapter.js` (`onAuthRequired`) | Запрашиваются только по кнопке «Разрешить вход на прокси» для собственного HTTP-прокси с логином и паролем. |

## Исходный код и проверка для ревьюера

- Минификаторов, сборщиков и обфускации нет: все `.js`, `.html` и `.css` внутри архива читаются напрямую.
- Воспроизводимая сборка из корня репозитория:
  `python3 packaging/build_extension.py --target firefox --store --out dist/extension-store`
- Удалённый код отсутствует: нет `eval`, `new Function`, встроенных `<script>` или загрузки внешних скриптов.
