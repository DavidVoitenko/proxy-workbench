# Firefox Add-ons (AMO): ответы для формы

<!-- Written by packaging/stores/forms.py from forms.json. Change the texts there. -->

Английский текст вставляйте в форму как есть. Русский объясняет, что вы вставляете.

- Архив: `packaging/stores/packages/proxy-workbench-extension-firefox-store.zip`
- Категория: Privacy & Security
- Сайт: https://proxyworkbench.com/
- Поддержка: https://github.com/DavidVoitenko/proxy-workbench/issues
- Почта, которую видят люди: contact@proxyworkbench.com
- Политика конфиденциальности: https://proxyworkbench.com/privacy.html#browser-extension
- Лицензия: GNU Affero General Public License v3.0 only (AGPL-3.0-only)

## Зачем нужно каждое право

| Право | Когда спрашивается | Зачем |
| --- | --- | --- |
| `proxy` | При установке | Включает и выключает прокси только в этом браузере и только по кнопке. |
| `storage` | При установке | Хранит настройки, список прокси на полчаса и состояние подключения. Синхронизация не используется. |
| `alarms` | При установке | Раз в минуту проверяет, отвечает ли прокси, пока он подключён. |
| `privacy` | При установке | Ограничивает WebRTC на время подключения. В окне есть флажок, после отключения настройка возвращается. |
| `webRequest` | По кнопке | Необязательное. Спрашивается по кнопке «Разрешить вход на прокси» и нужно только для входа на свой HTTP-прокси с паролем. |
| `webRequestBlocking` | По кнопке | Необязательное. Без него Firefox не принимает ответ с логином и паролем прокси. |
| `<all_urls>` | При установке | В Firefox без него прокси не работает вовсе. В Chrome и Edge это необязательное право, оно спрашивается вместе со входом на свой прокси. |

## Тексты для полей

### Privacy policy

```text
Proxy Workbench collects nothing about you. The project has no servers, accounts, analytics or crash reports.

The extension keeps its settings in your browser: the proxy source, country, site list, exceptions, theme, language and, if you enter them, the address, login and password of your own proxy. The browser does not encrypt them separately. Removing the extension deletes them.

While you are connected, your browser sends its traffic through the proxy that you chose. Strangers run the free proxies. The owner of a proxy sees your IP address and which sites you open. Through free proxies the extension sends only HTTPS and WSS.

The extension reads the public proxy list from raw.githubusercontent.com or, if it does not answer, from raw.githack.com and cdn.jsdelivr.net. It opens www.gstatic.com through the proxy to check that it works. The button Check IP and WebRTC asks api64.ipify.org for your address and shows it to you. These services see the address of the request.

We do not sell or transfer data to anyone and do not use it for advertising or credit decisions.

Full text: https://proxyworkbench.com/privacy.html#browser-extension
Questions: contact@proxyworkbench.com
```

### Notes to Reviewer

```text
No account is needed. Open the popup and click Connect with the source Free checked. The add-on first shows a warning that strangers run these proxies, and nothing goes through them until you click Got it, connect. It then tries up to 12 addresses. Free proxies come and go, so a search can end without a result. To test without free proxies, choose My proxy and enter any HTTP proxy of yours. Disconnect restores the browser settings.

Access to all sites: proxy.onRequest is called only for addresses that the add-on has access to. There are no content scripts.

Data: we declare none because the add-on sends us nothing: no analytics, no crash reports, no identifiers, and the project has no servers. The browser sends its own traffic to the proxy that the person chose. The popup says so before the first free proxy, and the listing says so too. The button Check IP and WebRTC makes one request to https://api64.ipify.org/ without cookies and shows the answer in the popup. If you see this differently, tell us which data type to declare and we will add it.

Linter warnings: the add-on supports Firefox 109. Older versions ignore data_collection_permissions, and where storage.session is missing the add-on keeps that state in memory.

Code: the files are not minified or generated. The source is in extensions/browser of the public repository. The same archive can be built with: python3 packaging/build_extension.py --target firefox --store --out dist/extension-store
```

## Права и данные

Отдельных полей для прав у Mozilla нет. Объяснение `<all_urls>` уже стоит в заметке для проверяющего.

В архиве записано `data_collection_permissions: {"required": ["none"]}`: расширение ничего не отправляет проекту. Трафик к выбранному прокси отправляет сам браузер, об этом сказано в окне расширения, в описании и в заметке. Если проверяющий попросит указать `browsingActivity`, замените значение в `packaging/build_extension.py` и соберите архив снова.

На вопрос об исходном коде ответьте **No**: файлы в архиве не сжаты и не собраны программой.

Если что-то не сработало, спросите ИИ или напишите проекту.
