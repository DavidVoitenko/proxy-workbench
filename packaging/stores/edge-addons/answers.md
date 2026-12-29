# Microsoft Edge Add-ons: ответы для формы

<!-- Written by packaging/stores/forms.py from forms.json. Change the texts there. -->

Английский текст вставляйте в форму как есть. Русский объясняет, что вы вставляете.

- Архив: `packaging/stores/packages/proxy-workbench-extension-chrome-store.zip`
- Категория: Productivity
- Сайт: https://proxyworkbench.com/
- Поддержка: https://github.com/DavidVoitenko/proxy-workbench/issues
- Почта, которую видят люди: contact@proxyworkbench.com
- Политика конфиденциальности: https://proxyworkbench.com/privacy.html#browser-extension

## Зачем нужно каждое право

| Право | Когда спрашивается | Зачем |
| --- | --- | --- |
| `proxy` | При установке | Включает и выключает прокси только в этом браузере и только по кнопке. |
| `activeTab` | При установке | Показывает домен открытой вкладки в кнопке «Только этот сайт». Более широкое право tabs не нужно. |
| `storage` | При установке | Хранит настройки, список прокси на полчаса и состояние подключения. Синхронизация не используется. |
| `alarms` | При установке | Раз в минуту проверяет, отвечает ли прокси, пока он подключён. |
| `privacy` | При установке | Ограничивает WebRTC на время подключения. В окне есть флажок, после отключения настройка возвращается. |
| `webRequest` | По кнопке | Необязательное. Спрашивается по кнопке «Разрешить вход на прокси» и нужно только для входа на свой HTTP-прокси с паролем. |
| `webRequestAuthProvider` | По кнопке | Необязательное. Без него расширение Manifest V3 не может ответить на запрос логина прокси. |
| `https://www.gstatic.com/generate_204` | При установке | Единственный обязательный адрес. По нему видно, что прокси отвечает. |
| `<all_urls>` | По кнопке | В Firefox без него прокси не работает вовсе. В Chrome и Edge это необязательное право, оно спрашивается вместе со входом на свой прокси. |

## Тексты для полей

### Single purpose description

```text
Route the traffic of this browser through one proxy that the person chooses: a free public proxy from a checked list, their own HTTP or SOCKS5 proxy, or the Proxy Workbench gateway on this computer. One button turns the proxy on and off. The site list, the country choice and the WebRTC limit only decide what goes through that proxy.
```

### proxy justification

```text
This is the core of the extension. After the person clicks Connect, chrome.proxy.settings.set applies a PAC script built inside the extension from the chosen proxy, site list and exceptions. Disconnect calls chrome.proxy.settings.clear and the previous browser settings return. onProxyError shows when the browser cannot use the proxy.
```

### activeTab justification

```text
When the person opens the popup, the extension reads the address of the current tab to offer the button Only this site with its domain. The address stays in the popup unless the person selects that site. We use activeTab so that we do not need the broader tabs permission.
```

### storage justification

```text
Keeps the settings in this browser: proxy source, country, site list, exceptions, the person's own proxy, theme, language and the accepted warning. It also keeps a copy of the public proxy list for 30 minutes and the connection state, so the extension can restore them after its service worker sleeps. We do not use sync storage.
```

### alarms justification

```text
While a proxy is connected, an alarm runs once a minute and checks that the proxy still answers. If a free proxy stops, the extension looks for a replacement or pauses the traffic instead of sending it directly. Disconnect removes the alarm. An alarm is required because a service worker cannot keep a timer.
```

### privacy justification

```text
Used for one setting, network.webRTCIPHandlingPolicy. While connected, the extension sets disable_non_proxied_udp so that WebRTC does not reveal the address outside the proxy. The popup has a checkbox for it. Disconnect clears the setting. No other privacy setting is read or changed.
```

### webRequest justification

```text
Optional, not requested at install. Asked only when the person enters a login and password for their own HTTP proxy and clicks Allow proxy login. The extension listens to onAuthRequired and answers only the login request of that proxy host and port, once per request. It does not read or change pages or requests.
```

### webRequestAuthProvider justification

```text
Optional, requested together with webRequest by the button Allow proxy login. In Manifest V3 this permission is required to answer onAuthRequired asynchronously with the login and password of the person's own HTTP proxy.
```

### Host permission justification

```text
https://www.gstatic.com/generate_204: The only required address. The extension opens this small page through the chosen proxy to see that the proxy works. The answer has status 204 and no content, and reading that status needs access to the host.

<all_urls>: Optional, not requested at install. Asked only with the button Allow proxy login, because the browser reports the login request of a proxy for the site being opened, whichever it is. The extension answers only the person's own proxy and reads no pages.
```

### Notes for certification

```text
No account is needed. Open the popup and click Connect with the source Free checked. The extension first shows a warning that strangers run these proxies, and nothing goes through them until you click Got it, connect. It then tries up to 12 addresses. Free proxies come and go, so a search can end without a result. To test without free proxies, choose My proxy and enter any HTTP proxy of yours. Settings contains the site list, the exceptions and the import of rules. Disconnect restores the browser settings. Permissions: proxy applies the chosen proxy, activeTab reads the domain of the current tab when the popup opens, storage keeps the settings in the browser, alarms checks the proxy once a minute, privacy limits WebRTC while connected. The permissions for proxy login are optional.
```

## Удалённый код

Выберите **No, I am not using remote code**. Весь код лежит в архиве. Из сети приходит только список прокси, он читается как текст.

## Какие данные отметить

Вопрос формы: What user data do you plan to collect from users now or in the future?

| Пункт | Отметить | Почему |
| --- | --- | --- |
| Personally identifiable information | нет | Расширение не спрашивает имя, почту и другие сведения о человеке. |
| Health information | нет | Нет. |
| Financial and payment information | нет | Нет. |
| Authentication information | **да** | Логин и пароль своего прокси лежат в профиле браузера и уходят только этому прокси. |
| Personal communications | нет | Нет. |
| Location | **да** | Google относит сюда IP-адрес. Кнопка «Проверить IP и WebRTC» показывает его в окне и нигде не сохраняет. |
| Web history | **да** | Истории посещений расширение не ведёт. Но адреса сайтов идут через прокси, который выбрал человек, а его список сайтов хранится в браузере. |
| User activity | нет | Расширение не следит за действиями человека. |
| Website content | нет | Расширение не читает страницы. |

Правила Google требуют назвать и те данные, которые не покидают браузер (вопрос 3 в User Data FAQ). Похожие расширения, например FoxyProxy, пишут, что ничего не собирают. Отметить три пункта безопаснее: за неполный ответ расширение могут снять. Решаете вы, потому что подтверждение даёте вы.

Ниже отметьте все три подтверждения:

- I do not sell or transfer user data to third parties, outside of the approved use cases
- I do not use or transfer user data for purposes that are unrelated to my item's single purpose
- I do not use or transfer user data to determine creditworthiness or for lending purposes

Если что-то не сработало, спросите ИИ или напишите проекту.
