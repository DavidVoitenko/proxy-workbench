---
layout: guide
lang: ru
title: "Эмулятор Android через Proxy Workbench"
description: "Как направить эмулятор Android через ваш VPN или прокси с помощью 10.0.2.2, разового запуска или APK x86-64."
entrance: proxies
order: 29
---

# Эмулятор Android через Proxy Workbench

[In English](android-emulator.md)

Внутри эмулятора Android адрес `127.0.0.1` указывает на сам эмулятор, а не на компьютер. Ваш компьютер доступен из эмулятора по адресу `10.0.2.2`. Из-за этого эмулятор часто выходит в сеть мимо локального прокси.

Есть три способа:

## 1. Разовый запуск (без сохранения настроек)

Запустите эмулятор с флагом `-http-proxy`. После закрытия окна настройка пропадёт:

```sh
emulator -avd YOUR_AVD -http-proxy http://127.0.0.1:PORT
```

Подставьте вместо `PORT` рабочий порт Proxy Workbench (его покажет `proxy-workbench tools emulator status`).

## 2. Уже запущенный эмулятор через `tools emulator`

Команда работает **только** с эмуляторами (`emulator-5554` и похожими). Настоящие телефоны не меняются.

```sh
proxy-workbench tools emulator status
proxy-workbench tools emulator on
proxy-workbench tools emulator off
```

Если запущено несколько эмуляторов, укажите нужный через `--serial emulator-5554`.

- `on` сохраняет прежнее значение `http_proxy` в `<data>/tools/emulator-SERIAL.json`, спрашивает согласие и ставит `10.0.2.2:PORT`.
- `off` работает без сети и возвращает точно прежнее значение (или очищает его, если ничего не было). Если вы потом изменили `http_proxy` вручную, ваша настройка не затирается.

Проверка:

```sh
adb -s emulator-5554 shell settings get global http_proxy
```

Должно вернуться `10.0.2.2:PORT`.

## 3. Если приложение не замечает HTTP-прокси или нужен UDP

Установите сборку `x86-64` приложения [Workbench VPN для Android](../phone/personal-vpn-android.md) (на английском) прямо в эмулятор. Тогда весь трафик эмулятора, включая UDP, пойдёт через VPN.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
