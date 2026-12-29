# Материалы для магазинов

Здесь собраны архивы расширения, тексты на 24 языках, снимки экрана на примерных данных и пояснения к разрешениям. Сборка не отправляет заявки. Перед подачей сверьте версию и требования магазина.

## Таблица магазинов

| Магазин | Что загружать | Тексты (24 языка) | Картинки | Ответы и шаги |
| --- | --- | --- | --- | --- |
| Chrome Web Store | `packages/proxy-workbench-extension-chrome-store.zip` | `chrome-web-store/listings.json` | `assets/extension/icon-128.png`, `shot-01..05-*-1280x800.png`, `promo-small-440x280.png`, `promo-marquee-1400x560.png` | `chrome-web-store/answers.md`, `chrome-web-store/steps.ru.md` |
| Firefox Add-ons (AMO) | `packages/proxy-workbench-extension-firefox-store.zip` | `firefox-addons/listings.json` | `assets/extension/shot-01..05-*-1280x800.png` | `firefox-addons/answers.md`, `firefox-addons/steps.ru.md` |
| Microsoft Edge Add-ons | `packages/proxy-workbench-extension-chrome-store.zip` | `edge-addons/listings.json` | `assets/extension/logo-300.png`, `shot-01..05-*-1280x800.png`, `promo-small-440x280.png`, `promo-marquee-1400x560.png` | `edge-addons/answers.md`, `edge-addons/steps.ru.md` |
| Microsoft Store (Windows) | Установщик `proxy-workbench-<ver>-windows-x64-setup.exe` (собирается на Windows) | `microsoft-store/listings.json` | `assets/desktop/logo-300.png`, `shot-01..04-*-1366x768.png` | `microsoft-store/answers.md`, `microsoft-store/steps.ru.md` |
| Google Play (Android) | Подписанный `.aab` (нужна Play-сборка, см. блокеры) | `google-play/listings.json` | `fdroid/fastlane/metadata/android/en-US/images/` и `ru-RU/images/` | `google-play/answers.md`, `google-play/steps.ru.md` |
| F-Droid (Android) | Рецепт `../fdroid/metadata/org.proxyworkbench.vpn.yml` | `fdroid/listings.json` и `fdroid/fastlane/metadata/android/` | `fdroid/fastlane/metadata/android/en-US/images/` и `ru-RU/images/` | `fdroid/answers.md`, `fdroid/steps.ru.md` |

## Что требует решения владельца до отправки

- **Расширения (Chrome, Firefox, Edge):** всё собрано и проверено. Нужны ваши учётные записи, согласие с условиями магазинов и ответ о данных, он объяснён в `chrome-web-store/answers.md`.
- **Microsoft Store:** нужна сборка и подпись `.exe` на Windows (`python packaging/build_windows.py --dist dist --installer --sign`).
- **Google Play:** нужна отдельная сборка без `REQUEST_INSTALL_PACKAGES` и `UPDATE_PACKAGES_WITHOUT_USER_ACTION` в формате `.aab`, а также короткое видео демонстрации `VpnService`.
- **F-Droid:** рецепт готов и собирается без самообновления. До заявки нужен выпуск с этим рецептом и решение автора о логотипе и подписи, см. `fdroid/steps.ru.md`.

## Как пересобрать файлы

1. Собрать архивы расширения, прогнать проверку прав и кода, обновить тексты на 24 языках и ответы для форм:
   `python3 packaging/stores/build.py`
   Тексты полей меняйте в `forms.json`: из него собираются три файла `answers.md`. Описания берутся из руководства `docs/start/extension*.md`.
2. Перепроверить любой архив расширения отдельно:
   `python3 packaging/stores/lint_extension.py packaging/stores/packages/proxy-workbench-extension-chrome-store.zip`
3. Переснять скриншоты и графику (нужен Python с Playwright, его Chromium и Pillow):
   `python3 packaging/stores/capture_assets.py`, только расширение: `--only extension`
4. Собрать папку для отправки, в ней архивы, картинки и страница с кнопками «Скопировать»:
   `python3 packaging/stores/forms.py --ready dist/stores`

Контрольные суммы готовых архивов лежат в `packages/SHA256SUMS`.

Если что-то не сработало, спросите ИИ или напишите проекту.
