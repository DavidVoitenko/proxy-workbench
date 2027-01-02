---
layout: guide
lang: ru
title: "Дистрибутивы Linux"
description: "Что нужно для первого запуска из исходников в каждом дистрибутиве Linux, с разобранным примером Debian."
entrance: expert
order: 70
---

# Дистрибутивы Linux

Что нужно для первого запуска из исходников на каждом дистрибутиве, по результатам проверки на нём. Один раздел на дистрибутив; свой добавьте под таблицей. Готовому AppImage всё это не нужно: он есть в разделе загрузки на [сайте](https://proxyworkbench.com/).

| Дистрибутив | Проверено на | Сначала установить | Первый запуск |
|---|---|---|---|
| Debian | 13 (trixie), x86_64, Python 3.13 | `sudo apt install git python3 python3-venv` | `./run.sh --version` печатает `Proxy Workbench 4.7.0` |

## Debian

Debian держит часть Python, которая создаёт виртуальное окружение (`ensurepip`), в отдельном пакете, поэтому одного `python3` недостаточно:

```bash
sudo apt install git python3 python3-venv
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
./run.sh --version
```

Без `python3-venv` Python пишет `ensurepip is not available` и называет нужный пакет, а `./run.sh` останавливается с сообщением `Could not create .venv.` Неудачная попытка оставляет папку `.venv` без pip. После установки пакета удалите эту папку (`rm -r .venv`) и запустите `./run.sh` снова.

После этого `./run.sh --version` создаёт `.venv`, устанавливает зависимости и печатает `Proxy Workbench 4.7.0`. Чтобы запустить программу, выполните `./run.sh` без `--version`: окно откроется в браузере.

Пакет `python3-tk` не обязателен. Он нужен только для маленького окна выбора браузера в `./run.sh launch-local --choose-browser`. Без него команда ответит `Cannot open the dialog. Use --browser and --port.`
