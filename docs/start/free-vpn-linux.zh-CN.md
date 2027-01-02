---
layout: guide
lang: zh-CN
title: "免注册免费 Linux VPN（AppImage 与命令行）"
description: "无需 FUSE 启动 AppImage、使用 pipx 安装、显示 Wayland 系统托盘图标，并在 GNOME 和 KDE Plasma 上恢复代理设置。"
entrance: open
order: 64
---

# 免注册免费 Linux VPN（AppImage 与命令行）

[English](free-vpn-linux.md)

无需账号或安装即可运行 Proxy Workbench。在 Ubuntu、Debian、Fedora、Arch Linux、Linux Mint 和 openSUSE 上，可以直接从 AppImage 开始使用。只需要一个浏览器就能打开界面。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.zh-CN.html">下载 Proxy Workbench</a></p>

## 无需 FUSE 启动 AppImage

1. 在[下载页面](https://proxyworkbench.com/download.zh-CN.html)选择适合您处理器架构的文件。可运行 `uname -m` 查看：`x86_64` 选 x86_64，`aarch64` 选 ARM64。
2. 将文件保存到您拥有并可写入的文件夹中。以下示例使用文件名 `Workbench.AppImage`。将 `sha256sum Workbench.AppImage` 的输出与下载页面公布的校验值进行核对。
3. 在该文件夹中打开终端，用普通用户身份运行以下命令：

```sh
chmod u+x Workbench.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
```

第一条命令只需运行一次。第二条命令会在本次运行时解包程序。如果系统支持 FUSE，也可以直接打开文件。您的数据保存在同目录下的 `Workbench.AppImage.profile` 中；移动时请保持这两个名称不变，并一起移动。

更喜欢安装到本地？可以试试[一条命令安装](connect.zh-CN.md#one-command)。如果已安装 Python 3.11 及以上版本和 pipx，可运行 `pipx install proxy-workbench`，然后运行 `proxy-workbench`。

## 连接并恢复设置

1. 在 **GNOME** 上，按平常方式启动应用。请使用有权修改 GNOME 设置的普通用户账号。AppImage 需要 `gsettings` 和 `gdbus` 命令。
2. 在 **KDE Plasma** 上，系统代理默认关闭。如需开启，请先完全退出应用，再用以下命令启动。如果通过 pipx 安装，请使用 `PROXY_WORKBENCH_SYSTEM_PROXY=1 proxy-workbench`。

   ```sh
   PROXY_WORKBENCH_SYSTEM_PROXY=1 APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
   ```

3. 打开 **互联网**，点击 **连接**。阅读提示信息。如果只想使用自己的服务器，请选择 **仅不使用他人的服务器**。免费服务器的运营者可以看到您访问的网站和未加密的数据。[了解相关风险](is-it-safe.zh-CN.md)。
4. 点击 **断开连接** 会恢复之前的设置。在 KDE 上，下次启动时去掉 `PROXY_WORKBENCH_SYSTEM_PROXY=1`，即可保持此选项关闭。

系统代理只影响遵循桌面 HTTP 和 HTTPS 设置的应用，网站例外规则会保留。其他应用和 DNS 请求仍可能直接连接。KDE 需要使用正常的 `~/.config` 文件夹，且未预设代理或受管理员策略限制。如果某个应用仍在使用旧地址，请重启该应用。

如果应用异常退出，另一个独立进程会尝试恢复您的设置。如果提示仍然存在，请用同一账号重新打开同一份副本。如果是通过 **网关** 建立的连接，在看到按钮时请选择 **检查恢复**，然后点击 **恢复之前的设置**。应用会保留您的手动修改；请在桌面网络设置中进行核对。

## 整台电脑与休眠

对于终端工具以及自带网络设置的应用，请打开 **互联网 → 所有方式与设置 → [整台电脑](whole-computer.zh-CN.md)**，并确认系统弹出的授权提示。系统需要 `pkexec` 和 polkit 授权框。请以普通用户身份运行桌面应用。如果已有其他 VPN 在运行，请先检查其状态再切换。

电脑从休眠唤醒或切换 Wi-Fi 后，请检查连接状态。如需在连接中断时保持保护，请提前开启 **连接中断时不上网**。在无界面的服务器上，请从[五分钟试用](linux-whole-system.zh-CN.md)开始。如果手里有 WireGuard 文件，请参阅[Linux 带窗口使用 WireGuard](wireguard-linux-window.zh-CN.md)。

## 只让一个应用走 VPN

在路由设置中选择 **程序 → 仅这些程序走 VPN**，添加程序文件并开启 **整台电脑**。在终端中，请传入 `--device --only-app /path/to/program`。其他应用及其 DNS 请求会直接连接。[了解如何选择应用](whole-computer.zh-CN.md#只让部分程序通过连接)。

## Wayland 上的系统托盘图标

如需显示托盘图标，请使用 `pipx install --system-site-packages 'proxy-workbench[tray]'` 安装，这样应用可以使用系统的 Python 库。系统需要 GTK 3、PyGObject、AppIndicator 以及支持 StatusNotifier 的面板。在 **使用说明** 中，勾选 **显示系统托盘图标**，然后点击 **应用**。如果没有面板，请用同一个文件或命令重新打开界面。

## 更新或卸载

- 更新前请先断开连接并退出应用。将 AppImage 和对应的 `.profile` 文件夹一起备份。如需在单独文件夹中更新，请参考[同时校验两个副本的命令](../program/portable.md#manage-a-linux-appimage-without-a-python-installation)。标准 pipx 安装请运行 `pipx upgrade proxy-workbench`。
- 卸载前请先[恢复电脑设置](remove-the-app.zh-CN.md)。然后删除 AppImage，或运行 `pipx uninstall proxy-workbench`。如果使用了一键安装脚本，请运行 `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall`。您的数据可以单独保留。

## 如果还是不行

- **AppImage 打不开。** 请检查应用所在文件夹和临时文件夹的可用空间与执行权限。如需离线检查，请运行 `APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage doctor --json --api-port 0 --gateway-port 0`。
- **只是网站域名打不开。** 检查当前由哪个服务处理 DNS：systemd-resolved 使用 `resolvectl status`，NetworkManager 使用 `nmcli device show`。这些命令只查看状态；请不要公开完整输出。
- **免费服务器经常掉线。** 如果经常使用，可以连接[自己的服务器](own-server.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
