# F-Droid: ответы и аудит требований (`native/android-vpn/`)

Рецепт для `fdroiddata`: `packaging/stores/fdroid/org.proxyworkbench.vpn.yml`
Fastlane-метаданные (24 языка + графика): `packaging/stores/fdroid/fastlane/metadata/android/`

> [!IMPORTANT]
> **Два условия перед подачей merge request в `fdroiddata`:**
> 1. **Без готовых бинарников.** В `native/android-vpn/build.sh` по умолчанию скачивается готовый `libtor.so` из Tor Expert Bundle. В рецепте F-Droid передаётся `WITHOUT_TOR=1`, чтобы готовый `libtor.so` не попадал в сборку.
> 2. **Инструменты сборки и автообновление.** В `build.sh` сейчас скачиваются `aapt2`, `r8.jar` и `android.jar` по HTTPS, а в приложении есть собственный загрузчик обновлений. Для сборки в изолированной VM F-Droid нужно использовать предустановленные SDK/NDK-инструменты F-Droid и отключить самообновление (обновления доставляет F-Droid).

## Проверка политики F-Droid

| Критерий | Статус | Детали |
| --- | --- | --- |
| Лицензия | **OK** | `GPL-3.0-only` (одобрена FSF и OSI). Все зависимости движка проверяются `packaging/notices.py` при каждой сборке. |
| Проприетарные SDK | **OK** | Нет Google Play Services, Firebase, Crashlytics, рекламных SDK и трекеров. |
| Воспроизводимость | **OK** | `packaging/android_repro.py` сравнивает две независимые сборки и нормализует метаданные ZIP и выравнивание `resources.arsc`. |
| Метаданные Fastlane | **OK** | 24 локали в `fastlane/metadata/android/<bcp47>/{title,short_description,full_description}.txt`, иконка `512×512`, баннер `1024×500`, скриншоты `1080×1920` (EN и RU). |
| Аппаратные и системные требования | **OK** | `minSdkVersion 29`, `targetSdkVersion 35`, поддержка `arm64-v8a`, `armeabi-v7a`, `x86_64` и Android TV (`leanback`). |

## AntiFeatures (возможные метки F-Droid)

- `Tracking`: **Нет.**
- `Ads`: **Нет.**
- `NonFreeDep` / `NonFreeAssets`: **Нет.**
- `NonFreeNet`: стоит заранее пояснить ревьюеру, что приложение является клиентом свободных протоколов и умеет работать со своим сервером, без привязки к одному закрытому сервису; публичные списки бесплатных серверов опциональны и могут быть отмечены ревьюером на его усмотрение.
