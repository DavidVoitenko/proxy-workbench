---
layout: guide
lang: zh-CN
title: "设置自己的服务器"
description: "租一台小型服务器，应用会将它设置成只供您使用的 VPN。"
entrance: expert
order: 31
---

# 设置自己的服务器

[English](own-server.md)

适合有经验的用户。您在其他国家或地区租一台小型服务器，再由应用进行设置。只有您自己使用，网速也由您独享。

> **这比其他指南更难一些。** 您需要输入两条命令，并向主机服务商付费，也就是向出租服务器的公司付费。如果从没用过终端，请找一位熟悉的人陪您操作。

**需要的按钮：设置服务器**

## 先租用服务器

1. 在 Mac 上打开“终端”，或在 Windows 上打开 PowerShell。输入 `ssh-keygen -t ed25519`，然后按 Enter，直到它不再提问。这样会生成一个文件，以后可用它打开服务器，而不用输入密码。如果系统询问是否覆盖文件，请输入 `n`：您已经有一个密钥文件。
2. 输入 `cat ~/.ssh/id_ed25519.pub`。屏幕上会出现一行以 `ssh-ed25519` 开头的内容，请复制这一行。
3. 在境外租用最小规格的 **Debian** 或 **Ubuntu** 服务器。先查看月费，按月付款，不要按年付款。把刚才复制的内容粘贴到订单要求填写 SSH 密钥的位置。

## 然后让应用设置服务器

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有应用？[下载应用](https://proxyworkbench.com/download.zh-CN.html)，并[安全地打开](../program/download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **所有方式与设置**，再依次点击 **适合有经验的用户** 和 **搭建自己的服务器**。
3. 将新服务器的地址粘贴到 **服务器地址**。在 **这台电脑上的 SSH 密钥文件** 中输入 `~/.ssh/id_ed25519`。
4. 在 **伪装网站** 中输入一个您能打开的大型境外网站。其他人看到的会是这个网站，而不是您的服务器。
5. 点击 **查看将要更改的内容**。将指纹与主机服务商网站上的指纹对照。如果不同，请停止操作。
6. 点击 **设置服务器**，等待显示 **完成**。
7. 点击 **连接**。

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: 服务器上的更改列表及其指纹 -->

**请留意。** 主机服务商知道付款人是谁，服务器地址以后也可能被屏蔽。文件 `id_ed25519` 可以打开您的服务器，请勿发给任何人。

## 在一台服务器上设置三个入口

如果您想为电脑和 Android 手机准备备用入口，请选择这种安装方式，而不是上面的按钮。同一个地址会同时提供采用 ML-KEM-768 和 X25519 密钥交换的 VLESS Reality、带 Salamander 混淆的 Hysteria 2，以及 AmneziaWG。如果整个地址被屏蔽，切换入口也无法解决。

在电脑上打开 Proxy Workbench 源码文件夹。您需要 Python 3.11 或更新版本以及 `requirements.txt` 中的依赖包、OpenSSH，以及 `native/android-vpn/engine/go.mod` 中指定的 Go 版本。只有安装过程需要 Go。服务器需要 Debian 或 Ubuntu、x86-64 或 ARM64 处理器、Python 3、systemd，以及 nftables 或 iptables。

在 4.6 版本的窗口中打开 **搭建自己的服务器**。在 **安装方式** 下选择 **支持三种连接方式的自有服务器**。如果缺少 Go 或源码文件，请选择 **使用标准安装**。

1. 按上文填写各栏，然后点击 **查看将要更改的内容**。在断开 VPN 的状态下，应用会直接检查伪装网站；如果您未填写服务器密钥，应用还会获取服务器密钥。
2. 核对端口、程序和 SSH 指纹。如果指纹与主机服务商控制面板中的一致，请确认更改并点击 **配置三种连接方式**。应用会在您确认后才登录服务器。
3. 电脑端请点击 **复制三个密钥**，并将这行内容粘贴到密钥栏。手机端请扫描对应的二维码。完成后点击 **隐藏密钥**。两套密钥都会保留在屏幕上显示的文件夹中。

### 通过终端操作

将 `SERVER` 替换为服务器地址，将 `COVER` 替换为不含 `https://` 的伪装网站域名，然后在电脑上运行以下命令。

```sh
python3 -m proxy_workbench.unblock.servers.strong install SERVER --cover COVER
```

1. 将 SSH 指纹与主机服务商控制面板中的指纹对照。一致则输入 `yes`。默认值为 `root`、端口 22 和 `~/.ssh/id_ed25519`。如需修改，请在每条命令中加上对应的 `--user ubuntu`、`--ssh-port 2222` 或 `--identity PATH`。所用用户需要免密码的管理员权限。
2. 查看将要进行的更改。默认端口为 TCP 和 UDP 443，以及 UDP 51820。如需更换端口，请使用 `--port` 和 `--awg-port`。程序会调整服务器防火墙；如果主机服务商另外设有防火墙，请在那里开放相同端口。输入 `yes` 开始安装。电脑会下载缺少的 Go 模块，服务器会从 GitHub 获取 Mihomo。两项服务都在名为 `pwb-strong` 的独立账户下运行。
3. 打开屏幕上显示的文件夹。将 `computer.txt` 中的整行内容粘贴到 **互联网** 下的密钥栏。如需自动切换，请选择 **按顺序第一个可用的**。在 Android 上，打开 Workbench VPN 中的二维码扫描器，扫描电脑屏幕上的 `phone.svg`。确认已导入三条记录，并保持自动选择开启。如果您的列表中已有其他服务器，应用也可能会选用它们。
4. 每台设备都有自己的一套密钥。其 `.txt` 和 `.svg` 文件具有相同的访问权限，请像密码一样妥善保管，不要放入共享文件夹。

### 更换端口、伪装网站和密钥

选定两个新的空闲端口，并将 `NEW-COVER` 替换为另一个网站域名。

```sh
python3 -m proxy_workbench.unblock.servers.strong rotate SERVER --cover NEW-COVER --port 8443 --awg-port 51821
```

原有入口会保持开放。将新密钥添加到两台设备，并逐个测试新入口。在您停用前，旧密钥依然有效。然后选择以下两条命令之一运行。

- 如需停用旧入口并保留新入口，请运行 `python3 -m proxy_workbench.unblock.servers.strong finish SERVER`。
- 如需只保留原有入口，请运行 `python3 -m proxy_workbench.unblock.servers.strong rollback SERVER`。

### 更新与移除

自动更新默认关闭。运行 `python3 -m proxy_workbench.unblock.servers.strong updates-on SERVER`，可让服务器每天检查项目在 GitHub 上的列表，查看是否有新版 Mihomo。服务器会核验压缩包和程序的 SHA-256 校验值并检查配置。重启服务可能会中断 Reality 和 Hysteria 2 连接。如果新内核无法打开端口，系统会自动恢复到旧版本。重新安装时会单独重新构建 AmneziaWG。如需关闭更新，请运行 `python3 -m proxy_workbench.unblock.servers.strong updates-off SERVER`。

运行 `python3 -m proxy_workbench.unblock.servers.strong remove SERVER`，可从服务器移除此次安装的服务、定时任务、文件、防火墙规则和账户。请同时删除设备上的旧记录和文件，并关闭您在主机服务商控制面板中开放的端口。在取消租用前，主机服务商仍会继续收费。

## 如果还是不行

- **“无法操作服务器。”** 检查地址。有些服务商使用其他用户名而不是 `root`，例如 `ubuntu`；请在 **用户** 中填写。
- **您只有密码。** 在主机服务商网站打开服务器控制台并登录。用您自己的密钥行替换 `LINE`，运行：`umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **主机服务商网站没有显示指纹。** 在同一个控制台运行 `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`。
- **“这个伪装网站不合适。”** 换一个大型网站。
- **刚才能用，现在不行了。** 点击 **检查服务器**。如果服务器正常，可能是地址被屏蔽了；请向主机服务商申请另一个地址。
- **不再需要这台服务器。** 点击 **从服务器移除**，然后在主机服务商网站删除服务器，否则还会继续收费。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
