---
layout: guide
lang: ru
title: "Дистрибутивы Linux"
description: "Что нужно для первого запуска в каждом дистрибутиве Linux, с разобранным примером Debian."
entrance: expert
order: 70
---

# Дистрибутивы Linux

Что нужно для первого запуска на каждом дистрибутиве, по результатам проверки на нём. Один раздел на дистрибутив; свой добавьте под таблицей.

| Дистрибутив | Проверено на | Сначала установить | Первый запуск |
|---|---|---|---|
| Debian | 13 (trixie), x86_64, Python 3.13 | `sudo apt install python3 python3-venv python3-tk` | `./run.sh --version` печатает `Proxy Workbench 4.6.0` |

## Debian

Debian выносит нужные программе части стандартной библиотеки в отдельные пакеты, поэтому одного `python3` недостаточно:

```bash
sudo apt install python3 python3-venv python3-tk
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
./run.sh --version
```

Без `python3-venv` первый запуск останавливается при создании виртуального окружения с ошибкой `Error: Command '['/usr/bin/python3', '-m', 'venv', ...]' returned non-zero exit status 1` и `No module named venv`. После установки пакета удалите наполовину созданную папку `.venv` и запустите `./run.sh` снова. Пакет `python3-tk` нужен для окна; для `--version` он не требуется, но настольной программе без него не обойтись.

После установки обоих пакетов `./run.sh --version` создаёт `.venv`, устанавливает зависимости и печатает `Proxy Workbench 4.6.0`.
