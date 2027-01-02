---
layout: guide
lang: ru
title: "Дистрибутивы Linux"
description: "Одна команда, которая нужна для первого запуска из исходников в Ubuntu, Debian, Mint, Zorin OS, Kali, Fedora, AlmaLinux, openSUSE и Arch."
entrance: expert
order: 70
---

# Дистрибутивы Linux

Что нужно для первого запуска из исходников на каждом дистрибутиве, по результатам проверки на нём. Вашего нет? Добавьте его в таблицу, как это сделать, написано в [задаче 172](https://github.com/DavidVoitenko/proxy-workbench/issues/172). Хотите просто пользоваться программой? Файлам [.deb, .rpm и AppImage](free-vpn-linux.ru.md) всё это не нужно.

```bash
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
./run.sh --version
```

Если подходящего Python нет, `./run.sh` назовёт одну команду для вашей системы. Выполните её и запустите `./run.sh` снова. Скрипту подойдёт Python 3.11 или новее, даже если под именем `python3` в системе стоит более старый. Затем он создаст `.venv`, установит зависимости и напечатает `Proxy Workbench 4.7.0`. Чтобы запустить программу, выполните `./run.sh` без `--version`: окно откроется в браузере.

| Дистрибутив | Проверено на | Python | Команда |
|---|---|---|---|
| Ubuntu | 24.04, x86_64 | 3.12 | `sudo apt install python3-venv` |
| Ubuntu | 22.04, x86_64 | 3.11 | `sudo apt install python3.11-venv` |
| Debian | 13 (trixie), x86_64 | 3.13 | `sudo apt install python3-venv` |
| Debian | 12 (bookworm), x86_64 | 3.11 | `sudo apt install python3-venv` |
| Linux Mint | 22.2, x86_64 | 3.12 | `sudo apt install python3-venv` |
| Zorin OS | 18.2, x86_64 | 3.12 | `sudo apt install python3-venv` |
| Kali | Rolling, x86_64 | 3.14 | `sudo apt install python3-venv` |
| Fedora | 44, x86_64 | 3.14 | `sudo dnf install python3` |
| AlmaLinux | 9, x86_64 | 3.12 | `sudo dnf install python3.12` |
| openSUSE | Tumbleweed, x86_64 | 3.13 | `sudo zypper install python3` |
| openSUSE | Leap 16.0, x86_64 | 3.13 | `sudo zypper install python3` |
| openSUSE | Leap 15.6, x86_64 | 3.11 | `sudo zypper install python311` |
| Arch Linux | Rolling, x86_64 | 3.14 | `sudo pacman -S python` |

Эти первые запуски мы каждую неделю повторяем на машинах GitHub. Для первой строки выше нужен ещё `git`.

## Если что-то пошло не так

Debian и родственные системы держат часть Python, которая создаёт виртуальное окружение (`ensurepip`), в отдельном пакете, поэтому одного `python3` недостаточно. Тогда Python пишет `ensurepip is not available`, а `./run.sh` останавливается с сообщением `Could not create .venv.` Недоделанная папка `.venv` от этого запуска исчезнет сама. Папка `.venv`, которая была раньше, всегда остаётся. Если она больше не работает, переименуйте её и запустите скрипт снова.

Пакет `python3-tk` не обязателен. Он нужен только для маленького окна выбора браузера в `./run.sh launch-local --choose-browser`. Без него команда ответит `Cannot open the dialog. Use --browser and --port.`
