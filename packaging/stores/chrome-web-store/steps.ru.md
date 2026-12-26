# Chrome Web Store: шаги для публикации

Сверено с официальной документацией Chrome Web Store (`developer.chrome.com/docs/webstore`).

## Что уже готово

- Архив: `../packages/proxy-workbench-extension-chrome-store.zip` (MV3, 24 языка, без тестовых адресов в CSP, прошёл проверку `lint_extension.py`).
- Тексты (24 языка, имя до 75, краткое описание до 132, полное до 16 000 знаков): `listings.json`.
- Картинки (PNG 24-bit RGB без прозрачности для скриншотов и промо-плиток):
  - Иконка `128×128`: `../assets/extension/icon-128.png`
  - Скриншоты `1280×800` (4 шт.): `../assets/extension/shot-01-connected-1280x800.png`, `shot-02-countries-1280x800.png`, `shot-03-site-rules-1280x800.png`, `shot-04-gateway-privacy-1280x800.png`
  - Малая промо-плитка `440×280`: `../assets/extension/promo-small-440x280.png`
  - Большой баннер `1400×560` (по желанию): `../assets/extension/promo-marquee-1400x560.png`
- Ответы на вопросы формы: `answers.md`.

## Шаги в панели разработчика

1. Войдите в Chrome Web Store Developer Dashboard и оплатите разовый регистрационный сбор разработчика (если кабинет ещё не создан).
2. Нажмите **New Item** и загрузите `../packages/proxy-workbench-extension-chrome-store.zip`.
3. На вкладке **Store Listing**:
   - Выберите категорию **Productivity** (или **Tools**).
   - Для каждого нужного языка вставьте `title`, `short_description` и `description` из `listings.json`.
   - Загрузите иконку `128×128`, 4 скриншота `1280×800` и малую плитку `440×280`.
   - В поле Privacy policy URL укажите `https://proxyworkbench.com/privacy.html`.
4. На вкладке **Privacy Practices**:
   - Скопируйте формулировку Single Purpose из `answers.md`.
   - Заполните обоснование каждого права и адреса из таблицы в `answers.md`.
   - На вопрос **Remote code** выберите **No**.
   - Для всех 9 категорий сбора данных оставьте отметку **No** (не собирается).
   - Отметьте все 3 галочки сертификации Limited Use.
5. На вкладке **Distribution** выберите видимость (**Public** или **Unlisted** для первой проверки) и нажмите **Submit for review**.

Если что-то не сработало, спросите ИИ или напишите проекту.
