---
layout: guide
lang: en
title: "Linux distributions"
description: "What the first run from source needs on each Linux distribution, with a worked Debian example."
entrance: expert
order: 70
---

# Linux distributions

What the first run from source needs on each distribution, from trying it there. One section per distribution; add yours below the table. The ready AppImage needs none of this: see the download section on the [site](https://proxyworkbench.com/).

| Distribution | Tested on | Install first | First run |
|---|---|---|---|
| Debian | 13 (trixie), x86_64, Python 3.13 | `sudo apt install git python3 python3-venv` | `./run.sh --version` prints `Proxy Workbench 4.6.1` |

## Debian

Debian keeps the part of Python that creates a virtual environment (`ensurepip`) in a separate package, so `python3` alone is not enough:

```bash
sudo apt install git python3 python3-venv
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
./run.sh --version
```

Without `python3-venv`, Python says that `ensurepip is not available` and names the package, and `./run.sh` stops with `Could not create .venv.` The failed attempt leaves a `.venv` folder without pip. After installing the package, delete that folder (`rm -r .venv`) and run `./run.sh` again.

After that, `./run.sh --version` creates `.venv`, installs the requirements and prints `Proxy Workbench 4.6.1`. Run `./run.sh` without `--version` to start the program: its window opens in your browser.

`python3-tk` is optional. Only the small window that asks which browser to start in `./run.sh launch-local --choose-browser` uses it. Without it, that command says `Cannot open the dialog. Use --browser and --port.`
