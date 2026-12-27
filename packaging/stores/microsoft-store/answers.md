# Microsoft Store (Win32 EXE): ответы для Partner Center

Конфигурация пакета: `packaging/stores/microsoft-store/package-config.json`
Скрипт сборки на Windows: `python packaging/build_windows.py --dist dist --installer --sign`
Установщик: `proxy-workbench-<version>-windows-x64-setup.exe` (Inno Setup, `PrivilegesRequired=lowest`, без прав администратора).

## Параметры Win32-установщика

- Тип пакета: **EXE** (Inno Setup 6).
- Архитектура: **x64** (работает нативно на Windows 10/11 x64 и через эмуляцию x64 на Windows 11 Arm64).
- Тихая установка: `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART`.
- Тихое удаление: `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART`.
- Папка установки: `%LOCALAPPDATA%\Programs\Proxy Workbench`.
- Папка пользовательских данных: `%LOCALAPPDATA%\proxy-workbench`.
- Перенос настроек с обычной версии сайта: **автоматический** (та же папка `%LOCALAPPDATA%\proxy-workbench`).

## Конфиденциальность и данные

- Политика конфиденциальности: `https://proxyworkbench.com/privacy.html`
- Сбор данных разработчиком: **нет** (нет аккаунтов, телеметрии и автоматических отчётов об ошибках).
- Сеть: программа обращается к GitHub для проверки обновлений (можно отключить), к выбранным источникам списков прокси и к сайтам, которые указывает пользователь.
- Локальный шлюз: `127.0.0.1:8899` (слушает только loopback по умолчанию).

## Возрастной рейтинг (IARC)

- Заполните анкету для загружаемой сборки. Итоговый рейтинг возьмите из Partner Center.
- Категория в магазине: **Utilities & tools**.

## Заметка для ревьюера (Notes for certification)

- Приложение с открытым исходным кодом (`AGPL-3.0-only`), не требует учётной записи проекта.
- Внутри установщика рядом с `proxy-workbench-gui.exe` и `proxy-workbench-cli.exe` лежит неизменённый архив открытого сетевого компонента Mihomo (`GPL-3.0-only`) с его лицензией и адресом исходников.
- Установка выполняется только для текущего пользователя без запроса прав администратора.
- При удалении программа пытается восстановить прежние настройки прокси, DNS и автозапуска. Удаление личных данных требует отдельного согласия.
