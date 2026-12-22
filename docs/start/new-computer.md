---
layout: guide
lang: en
title: "Move to a new computer"
description: "One folder has your proxies, settings and results. Copy it, and the app goes on where it stopped."
entrance: open
order: 12
---

# Move to a new computer

[Русский](new-computer.ru.md)

Your proxies, servers, settings and results are in one folder. Copy it, and the app goes on where it stopped.

## What to do

1. On the old computer, quit the app: on a Mac in the menu next to the clock, on Windows with **Quit Proxy Workbench** in the Start menu. Closing its page is not enough.
2. Open the folder from the table below and go one folder up. Copy the whole folder `proxy-workbench` to a USB stick.
3. On the new computer, [download the app](https://davidvoitenko.github.io/proxy-workbench/download.html) and [make it ready](../download-warnings.md#if-your-system-warns-about-a-download), but do not start it yet.
4. Put the folder `proxy-workbench` in the place from the table.
5. Start the app. Your proxies and settings are there. Press **Connect**.
6. Delete the copy from the stick.

| System | Where the folder is | How to open it |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\proxy-workbench` | Paste the line into the address bar of any folder and press Enter |
| Mac | `~/Library/Application Support/proxy-workbench` | In Finder, press Cmd+Shift+G and paste the line |
| Linux | Beside the AppImage file, with the same name and `.profile` at the end | Copy the file and this folder together |

**One thing to know.** The folder contains your links and passwords. Do not send it by mail or leave the stick lying around.

## If it did not work

- **There is no such folder.** You use the portable version for Windows? Its data is in the folder `data` next to the program: copy that one. Or you once chose another place: the app shows it under **How it works**.
- **The app is empty on the new computer.** The folder is in the wrong place, or it lies inside another folder with the same name. Quit the app, compare with the table and start again.
- **The app asks for a login again.** Logins that the system itself keeps stay on the old computer. Type them once more.
