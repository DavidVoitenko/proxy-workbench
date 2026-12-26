# Microsoft Edge Add-ons: шаги для публикации

Сверено с документацией Microsoft Partner Center (`learn.microsoft.com/microsoft-edge/extensions-chromium/publish`).

## Что уже готово

- Архив: `../packages/proxy-workbench-extension-chrome-store.zip` (MV3, 24 языка, подходит для Chrome и Edge без изменений, прошёл проверку `lint_extension.py`).
- Тексты (24 языка): `listings.json`.
- Картинки:
  - Логотип `300×300`: `../assets/extension/logo-300.png`
  - Скриншоты `1280×800` (4 шт.): `../assets/extension/shot-01-connected-1280x800.png`, `shot-02-countries-1280x800.png`, `shot-03-site-rules-1280x800.png`, `shot-04-gateway-privacy-1280x800.png`
  - Малая промо-плитка `440×280`: `../assets/extension/promo-small-440x280.png`
  - Большая промо-плитка `1400×560`: `../assets/extension/promo-marquee-1400x560.png`
- Ответы и заметка для ревьюера: `answers.md`.

## Шаги в Microsoft Partner Center

1. Откройте Microsoft Partner Center и перейдите в раздел **Microsoft Edge** (регистрация для расширений бесплатная).
2. Нажмите **Create new extension** и загрузите `../packages/proxy-workbench-extension-chrome-store.zip`.
3. В разделе **Availability** выберите нужные рынки и видимость (**Public**).
4. В разделе **Properties**:
   - Выберите категорию **Productivity** (или **Developer Tools**).
   - Укажите политику конфиденциальности `https://proxyworkbench.com/privacy.html` и сайт `https://proxyworkbench.com`.
5. В разделе **Store listings**:
   - Имя и краткое описание берутся автоматически из `manifest.json` и `_locales/`.
   - Для каждого языка вставьте `description` из `listings.json`.
   - Загрузите логотип `300×300`, 4 скриншота `1280×800` и промо-плитки.
6. В поле **Notes for certification** вставьте текст из `answers.md`.
7. Нажмите **Publish**.

Если что-то не сработало, спросите ИИ или напишите проекту.
