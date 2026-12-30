# Firefox Add-ons (AMO): шаги для публикации

Сверено с официальной документацией 29.12.2026: [отправка](https://extensionworkshop.com/documentation/publish/submitting-an-add-on/), [правила](https://extensionworkshop.com/documentation/publish/add-on-policies/), [данные](https://extensionworkshop.com/documentation/develop/firefox-builtin-data-consent/).

## Что уже готово

- Архив `../packages/proxy-workbench-extension-firefox-store.zip`: Manifest V2, Firefox 109 и новее, номер расширения `browser-proxy@proxy-workbench.org`, отметка о данных `none`.
- Описания `listings.json`. Каталог показывает 15 языков из 24, поле `store_language` говорит, какой пункт выбрать.
- Пять снимков 1280×800 в `../assets/extension/`, русские в `ru/`.
- Текст политики и заметка для проверяющего на английском: `answers.md`.

Удобнее всего собрать папку с кнопками «Скопировать»: `python3 packaging/stores/forms.py --ready dist/stores`, затем открыть `dist/stores/index.html`.

## Отправка

1. Войдите в [Developer Hub](https://addons.mozilla.org/developers/) учётной записью Mozilla. Регистрация бесплатная. Прочитайте и примите соглашение. В профиле укажите имя `Proxy Workbench`.
2. **Submit a New Add-on**, затем **On this site**.
3. Загрузите архив. Из платформ оставьте **Firefox**, без Android. Проверка покажет четыре предупреждения и ни одной ошибки, это ожидаемо. Два о том, что ключ `data_collection_permissions` появился позже Firefox 109: старые версии его пропускают. Два о `storage.session`: в старых версиях расширение хранит эти данные в памяти.
4. На вопрос об исходном коде ответьте **No**.
5. Заполните описание: краткое и полное, категория **Privacy & Security**, почта и адрес поддержки, лицензия **AGPL-3.0-only**. Отметки об экспериментальном и платном дополнении не ставьте.
6. Отметьте **This add-on has a privacy policy** и вставьте текст политики из `answers.md`: здесь нужен сам текст, а не адрес.
7. Вставьте **Notes for Reviewers** и нажмите **Submit Version**.
8. Откройте страницу дополнения, раздел **Images**, и добавьте снимки. Русское описание добавляется там же, если переключить язык.

Сначала дополнение проверяет программа. Позже его может посмотреть человек и задать вопрос по почте.

Если что-то не сработало, спросите ИИ или напишите проекту.
