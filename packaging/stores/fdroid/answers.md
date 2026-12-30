# F-Droid для Workbench VPN: ответы проверяющему

Рецепт для `fdroiddata` находится в `packaging/fdroid/metadata/org.proxyworkbench.vpn.yml`, шаги заявки в `steps.ru.md`.

## Что входит в сборку

- Приложение Workbench VPN для Android 8 и новее, включая Android TV. Рецепт собирает пакет для ARM64 (`arm64-v8a`). Целевая версия API в манифесте равна 35.
- Лицензия приложения указана в `native/android-vpn/LICENSE` (GPL-3.0-only). Программа для компьютера в том же репозитории распространяется под AGPL-3.0-only. Из неё пакет берёт только списки в формате JSON.
- Перечень библиотек с их лицензиями собирается из готового движка и лежит в пакете: `assets/THIRD_PARTY_NOTICES.txt`. Библиотека без известной лицензии останавливает сборку.
- Go, движок и код на Java собираются из исходного кода. Готовая программа Tor в пакет не входит.
- Список для блокировки рекламы упаковывается при сборке из текста StevenBlack/hosts. Номер его коммита и SHA-256 записаны в `native/android-vpn/release/ads.py`.
- В `fastlane/metadata/android/` есть тексты на 24 языках. Снимки телефона на английском и русском показывают примерные данные.

## Ответы на вопросы

**Does the app update itself?** Not in this build. `release.py store` sets `Delivery.STORE`, and the manifest has neither `REQUEST_INSTALL_PACKAGES` nor `UPDATE_PACKAGES_WITHOUT_USER_ACTION`. The app does not look for new versions.

**Why `NonFreeNet`?** The app offers Cloudflare WARP as one of several ways to connect, and it downloads most lists of public servers and proxies from GitHub. A person can use only their own server instead.

**Why `NonFreeAssets`?** The name and the logo belong to the author, see `TRADEMARKS.md`. The other pictures come under the license of the app.

**Does it track anybody?** No analytics, no advertising and no account. A report about an error leaves the phone only when the person sends it.

**Why is cleartext traffic allowed?** Hotels and cafes show their sign-in pages without encryption. Only `SignInScreen` opens them.

**Why does `queries` name every app?** The person chooses which apps use the VPN. The names stay on the phone.

**Who runs the servers?** Other people. The app says so before the first connection and asks for consent. Operators may see the addresses of sites and unencrypted data.
