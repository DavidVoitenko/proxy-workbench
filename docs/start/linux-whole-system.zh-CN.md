---
layout: guide
lang: zh-CN
title: "让整台 Linux 通过一个地址上网"
description: "用现成命令让整台 Linux 系统通过一个代理或服务器地址上网，并附试用与检查。"
entrance: expert
order: 36
---

# 让整台 Linux 通过一个地址上网

[English](linux-whole-system.md)

浏览器的代理设置管不到终端工具、后台服务和许多 Linux 应用。您可以用现成命令让整台 Linux 机器都通过同一个地址上网，并顺便检查是否生效。

在带桌面界面的 Linux 上，请以普通用户身份运行应用。在 **互联网 → 所有方式与设置** 下选择[整台电脑](whole-computer.zh-CN.md)。系统只会在配置网络的那一步通过 `polkit` 请求权限。

以下命令适用于在服务器上通过系统方式安装的 `proxy-workbench`。不要以 root 身份运行 AppImage。完整保护（`--device --kill-switch`）需要 Linux 内核 5.12 或更新版本、nftables 支持（`nf_tables`）以及 `ip` 命令，无需手动修改 iptables 规则。开机自启需要 `systemd`。不同用户的密钥彼此独立，因此所有步骤请使用同一个账号。

1. 为 root 安装 Mihomo 组件：`sudo proxy-workbench unblock install`。
2. 保存您的地址（如 `socks5://user:pass@host:port`、`http://...` 这类代理，或 `vless://...`、`wireguard://...` 这类服务器链接）：运行 `sudo proxy-workbench unblock add`，粘贴这一行后按 Ctrl+D。如果是没有协议前缀的普通 `host:port` 代理，请加上 `--kind socks5` 或 `--kind http`。
3. 先用五分钟试用模式启动，万一失联一切会自动恢复：

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   通过 SSH 连接时，应用会自动找到 SSH 端口并保持可访问。如果没能识别到端口，请加上 `--open-port 22`。确认无误后，去掉 `--try-minutes 5`（如果使用公共服务器，就把 `--own` 换成 `--auto --agree`）。
4. 在第二个终端中检查状态和对外显示的出口地址：

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. 按 `Ctrl+C` 或运行 `sudo proxy-workbench unblock down` 即可断开。要随 Linux 自动启动，请运行：

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

## 如果还是不行

- **已有另一个 VPN（WireGuard、Tailscale）正在运行。** `--device` 会拒绝启动，以免打断现有隧道；请先关闭它，或通过直连 SSH 登录。
- **root 提示没有密钥。** 运行 `add` 时如果没加 `sudo`，密钥会存到普通用户名下；请重新运行 `sudo proxy-workbench unblock add`。
- **需要保留某个入站服务端口。** 请添加 `--open-port PORT`（仅限宿主机本身的 TCP 端口；Docker 容器仍会被断网开关屏蔽）。
- **更多详情。** 请参阅[无屏幕的 Linux 服务器](../vpn/linux-server.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
