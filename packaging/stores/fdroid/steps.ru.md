# F-Droid (Android): шаги для публикации

Сверено с правилами включения F-Droid и форматом Fastlane (`f-droid.org/docs`).

## Что уже готово

- Шаблон рецепта для `fdroiddata`: `org.proxyworkbench.vpn.yml`.
- Fastlane-метаданные на 24 языках (`title.txt`, `short_description.txt`, `full_description.txt`): `fastlane/metadata/android/`.
- Графика (иконка `512×512`, баннер `1024×500`, скриншоты `1080×1920` для EN и RU): `fastlane/metadata/android/en-US/images/` и `fastlane/metadata/android/ru-RU/images/`.
- Аудит требований лицензии, воспроизводимости и AntiFeatures: `answers.md`.

## Что нужно подготовить в репозитории перед заявкой

1. Включать сборку с `WITHOUT_TOR=1`, чтобы в пакет не попадал готовый `libtor.so`.
2. Сделать в `native/android-vpn/build.sh` режим без скачивания `aapt2`, `r8.jar` и `android.jar` (использовать предустановленные инструменты F-Droid в изолированной VM) и выключить самообновление APK.
3. Скопировать папку `packaging/stores/fdroid/fastlane/metadata/android/` в корень репозитория (или указать путь в рецепте `fdroiddata`) и выпустить новый тег релиза, чтобы F-Droid увидел файлы в теге.

## Шаги подачи в `fdroiddata`

1. Создайте форк `https://gitlab.com/fdroid/fdroiddata`.
2. Скопируйте `org.proxyworkbench.vpn.yml` в `metadata/org.proxyworkbench.vpn.yml`, укажите актуальный тег и проверьте рецепт командой `fdroid lint org.proxyworkbench.vpn` и локальной сборкой `fdroid build -v -l org.proxyworkbench.vpn`.
3. Откройте Merge Request в `fdroid/fdroiddata` с краткой ссылкой на `LICENSE` (`GPL-3.0-only`) и на `packaging/android_repro.py`.
4. При необходимости ответьте ревьюеру про метку `NonFreeNet` (текст готов в `answers.md`).

Если что-то не сработало, спросите ИИ или напишите проекту.
