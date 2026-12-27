# Microsoft Store (Win32 EXE): шаги для публикации

Сверено с документацией Microsoft Store для Win32 EXE/MSI (`learn.microsoft.com/windows/apps/publish/publish-your-app/exe`).

## Что уже готово

- Параметры пакета и тихих флагов: `package-config.json`.
- Тексты (24 языка, короткое до 1000, полное до 10 000, список возможностей до 200 знаков, до 7 ключевых слов): `listings.json`.
- Картинки (PNG 24-bit RGB без прозрачности):
  - Логотип `300×300`: `../assets/desktop/logo-300.png`
  - Скриншоты `1366×768` (4 шт.): `../assets/desktop/shot-01-vpn-1366x768.png`, `shot-02-proxies-1366x768.png`, `shot-03-countries-1366x768.png`, `shot-04-gateway-1366x768.png`
- Ответы по рейтингу, данным и заметка ревьюеру: `answers.md`.

## Шаги перед отправкой и в Partner Center

1. На машине с Windows соберите и подпишите установщик:
   `python packaging/build_windows.py --dist dist --installer --sign`
   (нужны PyInstaller, Inno Setup 6 и сертификат подписи Authenticode).
2. Разместите подписанный `proxy-workbench-<ver>-windows-x64-setup.exe` по постоянной HTTPS-ссылке (например, в релизах GitHub) и проверьте, что его SHA-256 совпадает с записью в `proxy-workbench-<ver>-windows-x64.manifest.json`.
3. В Microsoft Partner Center выберите **Apps and games → New product → MSI or EXE app**.
4. Укажите ссылку на установщик, тип **EXE**, архитектуру **x64** и флаги тихой установки/удаления из `package-config.json`.
5. Заполните **Properties** (категория **Utilities & tools**, политика `https://proxyworkbench.com/privacy.html`), **Age ratings** (ответы из `answers.md`) и **Store listings** из `listings.json`.
6. Загрузите логотип `300×300` и 4 скриншота `1366×768`.
7. Вставьте заметку для проверки из `answers.md` и нажмите **Submit to the Store**.
8. Настройки обычной версии с сайта подхватятся автоматически, потому что обе установки используют `%LOCALAPPDATA%\proxy-workbench`.

Если что-то не сработало, спросите ИИ или напишите проекту.
