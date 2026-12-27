# Chrome Web Store: ответы для формы (сверено по коду `extensions/browser/`)

Пакет для загрузки: `packaging/stores/packages/proxy-workbench-extension-chrome-store.zip`
Manifest: MV3, без тестовых адресов (`127.0.0.1`, `localhost`, `*.test`) в `content_security_policy`.
Политика конфиденциальности: `https://proxyworkbench.com/privacy.html`

## Single Purpose (единственная цель)

> Route this browser's traffic through a user-selected proxy (checked free proxy, own HTTP/SOCKS5 proxy, or local Proxy Workbench gateway at 127.0.0.1:8899) with optional site rules and WebRTC leak mitigation.

## Обоснование прав (`manifest.chrome.json`)

| Право | Где используется | Зачем нужно |
| --- | --- | --- |
| `proxy` | `chrome/adapter.js` (`chrome.proxy.settings.set/get/clear`, `chrome.proxy.onProxyError`) | Включает и выключает PAC-прокси только в этом браузере. |
| `activeTab` | `shared/popup.js` (`chrome.tabs.query` при открытии окна) | Показывает кнопку «Только этот сайт» для текущей вкладки, не запрашивая широкое право `tabs`. |
| `storage` | `chrome/adapter.js` (`chrome.storage.local`, `chrome.storage.session`) | Хранит настройки, кэш списка прокси и состояние подключения локально. |
| `alarms` | `chrome/adapter.js` (`chrome.alarms.create/clear/onAlarm`) | Проверяет доступность бесплатного прокси. При сбое ищет замену. Если ничего не нашлось, основной путь остаётся на паузе. |
| `privacy` | `chrome/adapter.js` (`chrome.privacy.network.webRTCIPHandlingPolicy`) | По выбору пользователя ограничивает UDP вне прокси в WebRTC, если браузер это позволяет. |
| `optional_permissions`: `webRequest` | `chrome/adapter.js` (`chrome.webRequest.onAuthRequired`) | Запрашивается только по нажатию «Разрешить вход на прокси», чтобы передать логин и пароль собственному HTTP-прокси. |
| `optional_permissions`: `webRequestAuthProvider` | `chrome/adapter.js` (`asyncBlocking` в `onAuthRequired`) | Необходимо в MV3 для ответа с учётными данными собственного HTTP-прокси. |
| `host_permissions`: `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/*` | `shared/constants.js` (`PROXY_LIST_URLS`, `METADATA_URLS`) | Читает опубликованный список проверенных бесплатных прокси. |
| `host_permissions`: `https://raw.githack.com/DavidVoitenko/proxy-workbench/*` | `shared/constants.js` | Зеркало того же списка. |
| `host_permissions`: `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/*` | `shared/constants.js` | Второе зеркало того же списка. |
| `host_permissions`: `https://www.gstatic.com/generate_204` | `shared/constants.js`, `shared/runtime.js` | Проверка доступности прокси (ожидается HTTP 204, тело не читается). |
| `optional_host_permissions`: `<all_urls>` | `chrome/adapter.js` (только вместе с `webRequest`) | Запрашивается только по нажатию кнопки «Разрешить вход на прокси» для собственного HTTP-прокси с паролем. |

## Remote Code (удалённый код)

**Ответ: No.**
Весь код JavaScript упакован внутри ZIP-архива. Нет `eval`, `new Function`, удалённых тегов `<script>` или загрузки исполняемого кода. Список прокси читается только как текстовые данные и разбирается парсером (`shared/list.js`).

## Privacy Practices (раздел данных пользователя)

Расширение не требует аккаунта проекта и не отправляет аналитику разработчику. Все 9 категорий сбора данных разработчиком: **No (не собирается и не передаётся проекту)**.

- Personally identifiable information: **No**
- Health information: **No**
- Financial and payment information: **No**
- Authentication information: **No** (логин и пароль собственного прокси хранятся локально в `chrome.storage.local` и передаются только выбранному вами прокси)
- Personal communications: **No**
- Location: **No**
- Web history: **No**
- User activity: **No**
- Website content: **No**

### Сертификация Limited Use (все 3 пункта)
- Data is not sold to third parties: **Yes**
- Data is not used/transferred for unrelated purposes: **Yes**
- Data is not used/transferred for creditworthiness/lending: **Yes**

### Примечание для ревьюера
- Сторонние бесплатные прокси видят домены и IP пользователя; перед первым подключением расширение показывает явное предупреждение и пропускает через бесплатный прокси HTTPS и WSS (`shared/pac.js`).
- Кнопка «Проверить IP и WebRTC» в разделе «Что видят сайты» запускается только вручную и делает один запрос к `https://api64.ipify.org/` без cookie и referrer (`shared/visibility.js`). Запрос может пойти напрямую, тогда ipify увидит исходный IP. Проверка WebRTC проходит локально.
- Расширение меняет настройки только этого браузера и не является системным VPN.
