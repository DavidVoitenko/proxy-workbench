---
layout: guide
lang: ru
title: "Дистрибутивы Linux"
description: "Что нужно для первого запуска из исходников в каждом дистрибутиве Linux, а также готовые пакеты .deb/.rpm и PKGBUILD для Arch."
entrance: expert
order: 70
---

# Дистрибутивы Linux

Что нужно для первого запуска из исходников в каждом дистрибутиве. Готовым пакетам `.deb`, `.rpm`, `PKGBUILD` для Arch и файлу AppImage всё это не нужно: см. раздел загрузки на [сайте](https://proxyworkbench.com/) и [инструкцию для Linux](free-vpn-linux.ru.md).

`./run.sh` безопасно читает `/etc/os-release` (не исполняя файл) и печатает точную команду установки для вашей системы, если нет Python 3.11+ или `venv`. Если именно этот запуск создал неполную папку `.venv` и завершился с ошибкой, `./run.sh` удалит только её; уже существовавшую папку `.venv` скрипт не трогает.

| Дистрибутив | Сначала установить | Готовый пакет |
|---|---|---|
| Debian | `sudo apt install git python3 python3-venv` | `.deb` (`amd64` / `arm64`) или AppImage |
| Ubuntu | `sudo apt install git python3 python3-venv` | `.deb` (`amd64` / `arm64`) или AppImage |
| Linux Mint | `sudo apt install git python3 python3-venv` | `.deb` (`amd64` / `arm64`) или AppImage |
| Kali | `sudo apt install git python3 python3-venv` | `.deb` (`amd64` / `arm64`) или AppImage |
| Zorin OS | `sudo apt install git python3 python3-venv` | `.deb` (`amd64` / `arm64`) или AppImage |
| Fedora | `sudo dnf install git python3 python3-pip` | `.rpm` (`x86_64` / `aarch64`) или AppImage |
| openSUSE | `sudo zypper install git python3 python3-pip` | `.rpm` (`x86_64` / `aarch64`) или AppImage |
| Arch Linux | `sudo pacman -S git python` | Локальный `packaging/linux_packages/PKGBUILD` или AppImage |

## Debian, Ubuntu, Linux Mint, Kali и Zorin OS

Эти дистрибутивы держат `ensurepip` в отдельном пакете `python3-venv`, поэтому одного `python3` недостаточно:

```bash
sudo apt install git python3 python3-venv
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
./run.sh --version
```

При неудачной первой попытке без `python3-venv` скрипт `./run.sh` сам удалит созданную им неполную папку `.venv` и подскажет команду `sudo apt install python3 python3-venv`.

## Fedora, openSUSE и Arch Linux

- **Fedora:** `sudo dnf install git python3 python3-pip`
- **openSUSE:** `sudo zypper install git python3 python3-pip`
- **Arch Linux:** `sudo pacman -S git python`

После установки зависимостей проверьте запуск командой `./run.sh --version` и откройте окно программы в браузере командой `./run.sh`.

Пакет `python3-tk` не обязателен. Он нужен только для маленького окна выбора браузера в `./run.sh launch-local --choose-browser`. Без него команда ответит `Cannot open the dialog. Use --browser and --port.`
