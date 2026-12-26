---
layout: guide
lang: ko
title: "Linux에서 창으로 WireGuard 쓰기"
description: "Linux의 Proxy Workbench 창에서 WireGuard 또는 AmneziaWG .conf 파일을 연결해요."
entrance: expert
order: 37
---

# Linux에서 창으로 WireGuard 쓰기

[English](wireguard-linux-window.md)

Linux에 WireGuard `.conf` 파일이 있고, `wg-quick`를 직접 실행하는 대신 Proxy Workbench 창에서 연결하고 싶은 경우예요.

Proxy Workbench는 Linux에서 `.conf` 파일을 쓰는 두 가지 방법을 이미 지원해요. **Internet** (인터넷) 창에 붙여 넣는 방법(WireGuard와 AmneziaWG 모두 지원)과 NetworkManager에 임시 프로필을 등록하는 방법이에요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Linux에서 Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. 텍스트 편집기에서 `.conf` 파일을 열고 전체 내용(`[Interface]`와 `[Peer]` 모두)을 복사하세요. 터미널에서 파일을 한 번만 읽고 싶다면 `proxy-workbench unblock add --file tunnel.conf`를 실행하고 3단계는 건너뛰세요.
3. **I have my own proxy** (내 프록시가 있어요)를 누르고 입력란에 내용을 붙여 넣은 다음 **Check and connect** (확인하고 연결)를 누르세요.
4. **You are connected** (연결됨)가 표시될 때까지 기다리세요. 브라우저 밖의 앱도 WireGuard를 거치게 하려면 **All ways and settings** (모든 방법 및 설정)를 열고 **Entire computer** (전체 컴퓨터)를 켜세요([VPN을 거칠 항목 선택하기](whole-computer.ko.md)).
5. 평소 인터넷으로 돌아가고 싶으면 **Disconnect** (연결 끊기)를 누르세요.

## 기본 NetworkManager 모드 (키 붙여 넣기 없이)

텍스트 입력란에 키를 붙여 넣지 않고 Linux NetworkManager가 터널을 다루게 하려면 `PROXY_WORKBENCH_HOST_VPN=1`로 데스크톱 앱을 실행하세요(NetworkManager, `nmcli`, JSON을 지원하는 `busctl`, PyGObject 필요). 게이트웨이의 LAN 접근을 끄고 **Gateway → Temporary WireGuard** (게이트웨이 → 임시 WireGuard)를 연 다음 `.conf` 파일의 전체 경로(권한 `0400` 또는 `0600`)를 입력하고 **Review registration → Register profile** (등록 검토 → 프로필 등록)과 **Preview connect → Connect VPN** (연결 미리 보기 → VPN 연결)을 차례로 누르세요. 전체 요구 사항: [WireGuard 프로필 안내](../vpn/wireguard-profile.md) (러시아어).

## 작동하지 않을 때

- **텍스트를 인식하지 못해요.** `[Interface]`(`PrivateKey`, `Address`)와 `[Peer]`(`PublicKey`, `Endpoint`)를 모두 빠짐없이 복사했는지 확인하세요.
- **Linux에서 Entire computer (전체 컴퓨터)가 숨겨져 있어요.** `polkit` (`pkexec`)를 설치하고 Proxy Workbench를 다시 시작하세요.
- **Temporary WireGuard (임시 WireGuard)가 파일을 거부해요.** `chmod 600 file.conf`를 실행하고 LAN 게이트웨이 접근을 끈 다음 `PreUp`/`PostUp` 명령이나 AmneziaWG 항목을 제거하세요. AmneziaWG라면 위의 **Internet** (인터넷) 탭 단계를 사용하세요.
- **키를 안전하게 보관해야 해요.** `.conf` 파일이나 키를 채팅이나 공개 보고서에 절대 보내지 마세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
