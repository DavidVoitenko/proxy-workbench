---
layout: guide
lang: zh-CN
title: "没有网络时传递应用"
description: "通过 U 盘、蓝牙或同一 Wi-Fi 传递应用和服务器，并校验适用于四种系统的签名文件。"
entrance: open
order: 15
---

# 没有网络时传递应用

[English](without-internet.md)

对方打不开下载页面。您可以把应用和可用服务器直接交给对方。

> **有人把应用交给您？** 只从认识的人那里接收。陌生人提供的程序可能会对您的设备做任何事。

**需要的按钮：分享应用**

如需一键打包包含指定国家/地区、安装程序、iPhone 配置文件和备忘录的出行工具包，请参阅[出行前做好准备](before-a-trip.zh-CN.md)。

## 一个文件覆盖四种系统

`.pwpack` 文件包含适用于 Windows、Mac、Linux 和 Android 的安装程序，以及项目检查过的公共服务器列表。任何人都可以通过 U 盘、蓝牙或局域网复制它，无需联网即可校验。但使用 VPN 仍然需要能连通的互联网。

从 4.8.0 之后的下一个更新起，项目会在 `spare` 分支发布已签名的开头部分（`one/head`）和服务器列表（`one/fresh.txt`）。任何可以打开 GitHub 的人都能用 `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network` 拼出完整的 `.pwpack` 文件（或准备[行前离线包](before-a-trip.zh-CN.md)）。从 4.8.0 起的标准版本已内置项目的更新验证公钥；`--public-key-file publisher.pub` 仅在使用自有密钥时需要。切勿使用随未知文件附带的密钥或校验工具。

1. 将文件复制到电脑。下面的命令以 `one.pwpack` 为例。转交给他人前，请先核验签名、有效期和 SHA-256 校验值。

   ```sh
   python -m proxy_workbench.delivery.offline_pack verify one.pwpack --public-key-file publisher.pub
   ```

2. 确认输出中包含 `"ok": true`。`bytes` 字段表示完整大小。在 `files` 中核对文件名，确保与处理器架构匹配。如需将安装程序保存到名为 `apps` 的新文件夹中，请运行：

   ```sh
   python -m proxy_workbench.delivery.offline_pack unpack one.pwpack --public-key-file publisher.pub --output apps
   ```

   任何程序都不会自动启动。请[按说明安全地打开对应文件](../program/download-warnings.md#step-3-open-the-file)。Android 设备请将对应的 APK 复制到手机。

3. 恢复联网后，可以在接收方的电脑上测试这些服务器。此步骤需要 Workbench 网络组件。

   **这些检测在 Workbench VPN 之外运行。** 公共服务器能看到您的地址。仅在您同意的情况下运行：

   ```sh
   python -m proxy_workbench.delivery.offline_pack check-servers one.pwpack --public-key-file publisher.pub --allow-network
   ```

   只有在此处响应的服务器才会加入公共备用列表。如果应用正在使用当前配置文件，或防护规则阻止检测，命令会停止。请保持防护开启。

该文件在项目签署服务器列表三天后过期。如果校验失败，请检查系统时间并获取新文件。每次请使用同一个 Workbench 配置文件，以便应用记住更新的版本和列表。

### 如果您负责打包文件，或无法访问 GitHub

发布者会将同一版本的安装程序、对应的 `SHA256SUMS` 以及已签名的 `fresh.txt` 放在同一个文件夹中。在源码目录中运行 `python packaging/offline_pack.py --help` 可查看所有选项。您需要提供发布版本号，以及单独核验过的 `SHA256SUMS` 的 SHA-256 校验值。省略 `--output` 可在签名前查看精确大小。只有发布者需要签名，其他所有人都可以直接传递同一份文件。

可选命令 `fetch-list` 和 `fetch-update` 需要加上 `--allow-network`，才能在 Workbench VPN 之外下载。例如，要在当前文件夹中获取新的已签名列表，请运行：

```sh
python -m proxy_workbench.delivery.offline_pack fetch-list --output fresh.txt --allow-network --allow-backup
```

加上 `--allow-backup` 后，命令会先尝试 GitHub，再尝试项目配置的备用地址，并在一小时内记住切换成功的地址。您也可以通过 `--mirror https://…` 传入自己的地址（此选项会自动启用 `--allow-backup`）。省略该选项则仅从 GitHub 下载。如果没有配置备用地址，则仅可使用 GitHub。签名无效会立即停止下载。对于 Windows 和 Mac，运行 `python -m proxy_workbench.delivery.offline_pack fetch-update --help` 可查看保存已签名更新的选项，操作时需要版本号和单独核验过的 `updates.json` 的 SHA-256 校验值。

### 电脑和 Android 上的备用下载位置

不做任何设置时，应用默认从 GitHub 读取服务器列表；如果 GitHub 无响应，则改从 jsDelivr 等站点的镜像副本读取。更新默认仅来自 GitHub。开启备用下载位置后，更新会增加 `raw.githubusercontent.com`、`cdn.jsdelivr.net` 和您自己的 HTTPS 地址，服务器列表还会增加 `proxyworkbench.com` 和您自己的地址。

从 4.8.0 之后的下一个更新起，当 GitHub 无法访问时，应用也会在这些备用位置查找新版本。每个位置只保存一份用项目专用更新密钥（与服务器列表密钥完全分离）签名的简短说明，其中列出最新版本、每个文件及分片的校验和以及已撤回的版本。应用只信任这份说明，绝不会提供更旧或已撤回的版本。如果这些备用位置也被屏蔽，请向能打开 GitHub 的人索取文件，或[通过 Wi-Fi](#在同一个房间通过-wi-fi) 或[用 U 盘](#用-u-盘传递)传递。

- **在电脑上：** 打开 **使用说明 → 更新 → 备用下载位置**，打开开关，也可选择填入您自己的 HTTPS 地址。从其他地址获取的列表必须带有我们的签名才会被接受；更新文件必须带有项目签名且 SHA-256 校验值正确才会被接受。大文件会以已校验的分片传输，中断后会从下一分片继续。在 **诊断** 中可以查看最新列表和更新的来源（您自己的地址绝不会写入诊断包）。
- **在 Android 上：** 打开 **更多 → 适合有经验的用户 → 更新 → 详细信息 → 备用下载位置**。只有在 GitHub 无响应，或 GitHub 提示有新版本却无法提供文件时，应用才会访问项目的备用地址；而您自己填写的地址会在每次检查时访问。被访问的地址会看到您的 IP 地址。文件必须带有我们应用的签名才会被接受。最新服务器列表和更新的来源会显示在 **一切正常吗** 页面及其纯文本报告中（不含您自己的地址）。

## 在同一个房间：通过 Wi-Fi

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有应用？[下载应用](https://proxyworkbench.com/download.zh-CN.html)，并[安全地打开](../program/download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **所有方式与设置**，再点击 **分享应用**。打开 **打不开 GitHub？**，然后点击 **离线分享应用**。
3. 在 **附带适用于以下系统的应用** 中选择对方设备的系统。
4. 点击 **通过 Wi-Fi 分享**。屏幕上会显示一个二维码和一个数字。
5. 对方连接到同一个 Wi-Fi，用相机扫描二维码并打开页面。浏览器可能会提示证书有问题，这是正常的，因为页面就在您的电脑上。然后输入显示的数字。
6. 对方从打开的页面下载并打开应用。

<img src="../assets/screenshots/open/handoff-page.webp" alt="供另一台设备使用的二维码和数字" width="440">

用 Android 手机操作更简单：点按 **更多**，再点按 **分享应用**、**无法打开 GitHub？** 和 **通过 Wi-Fi 分享**。Wi-Fi 不需要连接互联网，使用手机热点就够了。

## 用 U 盘传递

1. 从[下载页面](https://proxyworkbench.com/download.zh-CN.html)下载适用于另一台电脑的应用。[核对校验和](../program/download-warnings.md#step-2-compare-the-checksum)，然后把文件复制到 U 盘。
2. 打开 Proxy Workbench，选择 **互联网 → 所有方式与设置 → 分享应用 → 打不开 GitHub？ → 离线分享应用**，然后在 **传递哪些服务器** 中选择服务器。
3. 点击 **生成文件**。应用会生成一个扩展名为 `.pwopen` 的文件，并显示密码。
4. 把文件复制到 U 盘。将密码写在纸上，分开保管。
5. 在另一台电脑上从 U 盘复制这两个文件，并[安全地打开应用](../program/download-warnings.md#step-3-open-the-file)。
6. 在另一台电脑上的应用中，打开 **分享应用 → 打不开 GitHub？ → 离线分享应用**。点击 **我收到了一个文件**，选择扩展名为 `.pwopen` 的文件并输入密码。
7. 点击 **检查文件**，再点击 **添加服务器并保存文件**。然后点击 **连接**。

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: 文件已保存，应用显示文件密码 -->

**请留意。** 拿到您服务器的人可以像您一样使用它。只交给您信任的人。

## 如果还是不行

- **找不到保存的文件。** 点击文件路径旁的 **复制**。在 Mac 的 Finder 中按 Cmd+Shift+G 并粘贴路径。在 Windows 中，将路径粘贴到文件夹地址栏，删掉末尾的文件名，再按 Enter。
- **另一台电脑提示应用缺少一部分。** 可能是杀毒软件删除了它：[处理方法](../program/download-warnings.md#the-antivirus-removes-only-the-network-component)。或者点击 **从文件获取** 并选择 `.pwopen` 文件，前提是您已把适用于该系统的应用放进文件中。
- **密码不对。** 按组与纸上的密码逐一核对。密码中不会出现字母 I、L、O 或 U。
- **浏览器提示网页证书有问题。** 这是正常的，因为网页就在您的电脑上。请核对数字。
- **对方使用 iPhone。** 请看[连接 iPhone](phone-iphone.zh-CN.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
