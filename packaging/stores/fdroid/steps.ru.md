# F-Droid (Android): шаги для публикации

Перед подачей сверьте требования с документацией F-Droid (`f-droid.org/docs`).

## Что уже готово

- Основной рецепт для `fdroiddata` лежит в `packaging/fdroid/metadata/org.proxyworkbench.vpn.yml`.
- Fastlane-метаданные на 24 языках (`title.txt`, `short_description.txt`, `full_description.txt`): `fastlane/metadata/android/`.
- Графика (иконка `512×512`, баннер `1024×500`, скриншоты `1080×1920` для EN и RU): `fastlane/metadata/android/en-US/images/` и `fastlane/metadata/android/ru-RU/images/`.
- Сведения о сборке и список проверок есть в `answers.md`.

## Что нужно подготовить в репозитории перед заявкой

1. Из корня репозитория запустите `python3 packaging/fdroid/check_recipe.py`. Если установлен fdroidserver, добавьте `--run-lint`.
2. Подготовьте сборку без самообновления APK. Для ARM64 используйте `packaging/fdroid/build.sh` с местным Android SDK и `WITHOUT_TOR=1`.
3. Убедитесь, что тексты и снимки из `packaging/stores/fdroid/fastlane/metadata/android/` доступны сборщику в выбранном теге.

## Шаги подачи в `fdroiddata`

1. Создайте форк `https://gitlab.com/fdroid/fdroiddata`.
2. Скопируйте `packaging/fdroid/metadata/org.proxyworkbench.vpn.yml` в `metadata/org.proxyworkbench.vpn.yml`, укажите актуальный тег и проверьте рецепт командой `fdroid lint org.proxyworkbench.vpn` и локальной сборкой `fdroid build -v -l org.proxyworkbench.vpn`.
3. Откройте Merge Request в `fdroid/fdroiddata` с краткой ссылкой на `native/android-vpn/LICENSE` (`GPL-3.0-only`) и на `packaging/android_repro.py`.
4. При необходимости ответьте ревьюеру про метку `NonFreeNet` (текст готов в `answers.md`).

Если что-то не сработало, спросите ИИ или напишите проекту.
