# Google Play (Android): шаги для публикации

Сверено с правилами Google Play Console для `VpnService` и `REQUEST_INSTALL_PACKAGES` (`support.google.com/googleplay/android-developer`).

## Что уже готово

- Тексты (24 языка, имя `Workbench VPN` до 30, краткое описание до 80, полное до 4000 знаков): `listings.json`.
- Графика нужных размеров:
  - Иконка `512×512` (PNG, до 1 МБ): `../fdroid/fastlane/metadata/android/en-US/images/icon.png`
  - Баннер `1024×500` (24-bit RGB без прозрачности): `../fdroid/fastlane/metadata/android/en-US/images/featureGraphic.png`
  - Скриншоты телефона `1080×1920` (9:16, EN и RU, без обрезки интерфейса): `../fdroid/fastlane/metadata/android/en-US/images/phoneScreenshots/` и `../fdroid/fastlane/metadata/android/ru-RU/images/phoneScreenshots/`
- Полный аудит разрешений, форма Data Safety и форма `VpnService`: `answers.md`.

## Что нужно сделать до загрузки

1. Подготовить отдельную сборку (flavor) для Google Play **без** `REQUEST_INSTALL_PACKAGES` и `UPDATE_PACKAGES_WITHOUT_USER_ACTION` и без встроенного загрузчика APK.
2. Упаковать ту же сборку в подписанный Android App Bundle (`.aab`). Сейчас `native/android-vpn/build.sh` выпускает только отдельные APK.
3. Записать короткое видео (30–60 секунд, ссылка YouTube с доступом по ссылке) по чек-листу из `answers.md`.

## Шаги в Google Play Console

1. Создайте приложение **Workbench VPN** (`org.proxyworkbench.vpn`).
2. В **App content** заполните:
   - Политика конфиденциальности: `https://proxyworkbench.com/privacy.html`.
   - **Data safety**: ответы из `answers.md`.
   - **VpnService declaration**: вставьте ответы и ссылку на видео из `answers.md`.
   - **Foreground service permissions**: выберите тип `systemExempted` для VPN.
3. В **Main store listing** вставьте тексты из `listings.json` для нужных языков и загрузите иконку, баннер и скриншоты.
4. Загрузите подписанный `.aab` сначала в **Internal testing**, проверьте на устройстве и затем отправьте в **Production**.

Если что-то не сработало, спросите ИИ или напишите проекту.
