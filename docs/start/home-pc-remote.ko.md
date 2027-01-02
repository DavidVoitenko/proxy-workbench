---
layout: guide
lang: ko
title: "집 컴퓨터에 원격으로 연결하기"
description: "집 컴퓨터에 원격으로 연결하기: Moonlight, Steam Link, TCP. 집 컴퓨터를 켜 두세요. CGNAT 환경에서는 중계 서버가 필요할 수 있습니다."
entrance: open
order: 34.4
---

# 집 컴퓨터에 원격으로 연결하기

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

집 컴퓨터를 켜 두고 HOST를 외부에서 접속 가능한 주소로 바꾸세요. 미리보기는 포트를 열지 않습니다. CGNAT 환경에서는 중계 서버가 필요할 수 있습니다.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

## 2. CODE → WireGuard

같은 컴퓨터에서 2분 안에 CODE를 확인 코드로 바꾸세요. 두 번째 명령이 입력을 기다리면 일회용 초대 코드를 입력하세요.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

클라이언트 프로필만 다른 기기에 비공개로 보내세요. 다음 프로필은 집에서 적용하세요. 양쪽에서 WireGuard와 방화벽을 설정하세요. 직접 연결은 VPN을 통하지 않습니다.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

터널을 끄고 PEER_ID를 기기 ID로 바꾸세요. 권한을 취소하거나 기간이 만료되면 집에서 새 프로필을 적용하세요.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[여행 중 집 인터넷 사용하기](home-exit.ko.md) · [친구와 Minecraft 즐기기](minecraft-with-friend.ko.md)

문제가 해결되지 않았나요? AI에게 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
