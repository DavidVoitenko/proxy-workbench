---
layout: guide
lang: zh-CN
title: "小型团队、成员离职与客户账号分离"
description: "向最多十人共享访问权限，成员离职时撤销权限，并将服务机构的各客户账号分开。"
entrance: expert
order: 34
---

# 小型团队、成员离职与客户账号分离

[English](small-team.md)

您管理着一个小型团队或服务机构，需要邀请最多十位成员，有人离职时收回权限，并把不同客户的账号隔离开。

1. 先准备好可信服务器。请核对许可证和单位规定（[能在工作时使用 Proxy Workbench 吗？](use-at-work.zh-CN.md)）。处理工作数据时，请使用[自己的服务器](own-server.zh-CN.md)或团队自己的付费代理，切勿使用陌生人的免费服务器。
2. 如果您有一台独立 Linux 服务器和一个共用 IPv4 地址，供最多十人使用，请运行分步团队命令（[无屏幕的 Linux 服务器](../vpn/linux-server.md#team-server-for-up-to-ten-people)）。在您传入 `--confirm` 之前，共享会保持关闭；每人最多支持三台设备，会显示每日流量上限、速度和有效期，还可以在不改动系统设置的前提下调整限额（`limits`）或生成 `systemd` 服务配置（`service`）。
3. 如果您改为从电脑端共享，请打开 **互联网 → 所有方式与设置 → 适合有经验的用户 → 分享我的网络**，设置访客人数（最多 20 人）、每人每日流量和天数（1 至 365 天），预览开放端口，并分别向每人发送各自的邀请（[给他人访问权限](../vpn/access-for-others.md)）。访客打开的网站会看到您的 IP 地址。如需按设备发放私人订阅（最多 32 个有效授权，60 秒至 90 天），请使用[设备授权](../vpn/vpn-grants.md)。如需通过 API v1 只读访问代理池或集合，请使用[团队访问](../gateway/team-access.md)。
4. 成员离职时一键收回全部权限。只需先用 `team bind <member> <id>` 为每位成员绑定一次设备授权 ID 和访客 API 密钥 ID。有人离职时，先用 `team leave <member>` 预览影响范围，再用 `team leave <member> --confirm` 确认执行：它会在服务器上撤销该成员的全部设备，删除旧的私人邀请文件，撤销已绑定的设备授权和访客 API 密钥，并分别列出已关闭（`closed`）和失败（`failed`）清单。如果是从电脑端共享，请在 **分享我的网络** 中点击该成员所在行的 **关闭**（Hysteria 2 访客可能需要重新连接）。
5. 如有需要，可为 HTTP API 启用工作账号登录（OIDC）。直接复制 [examples/team-oidc/](../../examples/team-oidc/compose.oidc.yml) 中的现成示例（`oauth2-proxy` + `Caddy`）：API 容器只留在内部 Docker 网络中，不对外开放端口；停用工作账号后，访问权限会在下一次 `OIDC_COOKIE_REFRESH` 检查时关闭（默认 15 分钟）。该示例仅控制 HTTP/API 访问；如需收回 VPN 通道权限，请使用 `team leave` 撤销该成员，或通过您自己的 Headscale/Tailscale 网络管理设备（[使用个人 Tailscale 出口节点](../gateway/tailnet-exit.md)）。
6. 更换共用的静态密钥。撤销订阅只能阻止后续下载，无法删除旧设备上已保存的静态服务器密钥。请在服务器上更换该密钥。
7. 将不同客户的账号分开（须先征得客户同意）。把每位客户的专用代理保存在 **我的代理** 中，或在 **轮换网关 → 组端口** 中为每位客户创建一个本地 TCP 端口（[组端口](../gateway/group-ports.md)）。
8. 将每个客户端口绑定到各自的浏览器配置文件。您可以为浏览器扩展导出端口（[浏览器分组](../gateway/browser-groups.md)），或点击 **导入指纹浏览器** 将它们发送到不同的配置文件（[指纹浏览器](../gateway/antidetect.md)）。

## 如果还是不行

如果您的网络服务商拦截了外部连入的共享连接，请考虑使用[自己的服务器](own-server.zh-CN.md)。应用重启后组端口默认为关闭状态，需要时请重新开启。如果离职成员仍能连接，请检查其设备上是否保存了单独的静态密钥。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
