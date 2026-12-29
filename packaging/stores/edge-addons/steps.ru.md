# Microsoft Edge Add-ons: шаги для публикации

Сверено с официальной документацией 29.12.2026: [регистрация](https://learn.microsoft.com/microsoft-edge/extensions/publish/create-dev-account), [публикация](https://learn.microsoft.com/microsoft-edge/extensions/publish/publish-extension).

## Что уже готово

- Архив `../packages/proxy-workbench-extension-chrome-store.zip`, тот же, что для Chrome.
- Описания `listings.json` на 24 языках, каждое длиннее обязательных 250 знаков. Там же слова для поиска `search_terms`.
- Картинки в `../assets/extension/`: `logo-300.png`, пять снимков `shot-01`…`shot-05` размером 1280×800, плитки `promo-small-440x280.png` и `promo-marquee-1400x560.png`.
- Тексты всех полей на английском: `answers.md`. Другие браузеры в описании не названы, это правило магазина.

Удобнее всего собрать папку с кнопками «Скопировать»: `python3 packaging/stores/forms.py --ready dist/stores`, затем открыть `dist/stores/index.html`.

## Учётная запись, один раз

1. Войдите в [Partner Center](https://partner.microsoft.com/dashboard/microsoftedge/public/login?ref=dd) личной учётной записью Microsoft. Подойдёт и вход через GitHub. Регистрация бесплатная.
2. Выберите страну и тип **Individual**. Потом их не изменить. Имя издателя: `Proxy Workbench`.
3. Прочитайте и примите соглашение. О результате придёт письмо.

## Отправка

1. **Create new extension**, загрузите архив, нажмите **Continue**.
2. **Availability**: **Public**, все рынки.
3. **Properties**: категория **Productivity**, сайт и адрес поддержки из `answers.md`. Отметку о контенте для взрослых не ставьте.
4. **Privacy**: вставьте цель и причины прав, выберите **No, I am not using remote code**, отметьте данные и подтверждения, как сказано в `answers.md`, вставьте адрес политики.
5. **Store listings**: откройте English, вставьте описание и слова для поиска, загрузите логотип, снимки и плитки. Под каждой картинкой нажмите **Duplicate**, чтобы она появилась во всех языках.
6. Описание обязательно для каждого языка из архива. Вставьте их по очереди или удалите лишние языки кнопкой **Remove** и добавьте потом.
7. **Publish**. В поле **Notes for certification** вставьте текст из `answers.md` и нажмите **Publish** ещё раз.

Проверка занимает до семи рабочих дней.

Если что-то не сработало, спросите ИИ или напишите проекту.
