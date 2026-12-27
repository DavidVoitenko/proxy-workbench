---
layout: guide
lang: ko
title: "가입 없는 Linux 무료 VPN"
description: "AppImage, 명령어 한 줄 설치, CLI로 Linux에서 Proxy Workbench를 실행하세요. 앱별 규칙과 화면 없는 서버도 지원해요."
entrance: open
order: 64
---

# 가입 없는 Linux 무료 VPN

[English](free-vpn-linux.md)

Proxy Workbench는 계정과 광고가 없는 Linux 데스크톱 및 서버용 무료 오픈 소스 VPN(AGPL-3.0-only)이에요. AppImage, 명령어 한 줄 설치 프로그램, 터미널 CLI로 브라우저, 특정 프로그램 하나, 또는 기기 전체를 연결할 수 있어요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ko.html">Proxy Workbench 다운로드</a></p>

## Linux에 설치하고 연결하는 방법

1. [다운로드 페이지](https://proxyworkbench.com/download.ko.html)에서 Linux AppImage를 내려받아 `sha256sum 'FILE'`로 확인하세요. 또는 명령어 한 줄로 설치할 수 있어요: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([자세히 보기](connect.ko.md#one-command)).
2. AppImage를 직접 쓴다면 `chmod u+x 'FILE'`을 실행하고 여세요. 앱이 브라우저에서 열려요.
3. 왼쪽에서 **Internet** (인터넷)을 선택하고 **Connect** (연결)를 누르세요.
4. 무료 서버에 대한 첫 안내를 읽고 **Got it, connect** (알겠어요, 연결) 또는 건너뛰려면 **Only without other people’s servers** (다른 사람의 서버 없이만)를 고르세요.
5. 시스템 프록시를 무시하는 터미널 도구나 앱은 [**Entire computer** (전체 컴퓨터)](whole-computer.ko.md)를 켜고 `polkit`/`pkexec` 창에서 확인하세요.

무료 서버는 낯선 사람이 운영하므로 비밀번호, 은행, 업무 키에는 쓰지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)). WireGuard 데스크톱 창을 선호한다면 [창이 있는 Linux용 WireGuard](wireguard-linux-window.ko.md)를 확인하세요.

## 화면 없는 Linux 서버에서도 작동하나요?

네. 커널 5.12 이상에서 `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5`를 실행하면 SSH 포트는 열어 둔 채 서버 전체를 내 주소로 연결해요. 전체 절차와 `systemd` 설정: [Linux 전체를 하나의 주소로 보내기](linux-whole-system.ko.md).

## Linux 프로그램 하나만 VPN을 거치게 할 수 있나요?

네. 데스크톱 앱에서 **Choose which sites go through the connection** (연결을 거칠 사이트 선택) → **Programs** (프로그램) 아래의 **Only these programs through the VPN** (이 프로그램만 VPN 사용)을 고르고 **Entire computer** (전체 컴퓨터)를 켜세요. 터미널에서는 `--device --only-app /path/to/program`을 붙이세요([자세히 보기](whole-computer.ko.md#일부-프로그램만)).

## Proxy Workbench를 깔끔하게 지우는 방법

`curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall`을 실행하면 시스템 프록시 설정을 복구한 뒤 데이터는 유지한 채 앱을 제거해요. 직접 정리해야 할 게 있으면 [앱 제거하기](remove-the-app.ko.md)를 확인하세요.

## 작동하지 않을 때

- **Entire computer (전체 컴퓨터) 스위치가 숨겨져 있어요.** `polkit`(일부 배포판은 `pkexec`)을 설치하고 앱을 다시 시작하세요.
- **다른 VPN(WireGuard, Tailscale)이 켜져 있어요.** `--device`는 기존 VPN을 덮어쓰지 않아요. 먼저 끄거나 브라우저 전용 모드를 사용하세요.
- **AppImage가 실행되지 않아요.** `chmod u+x 'FILE'`과 시스템의 FUSE 지원 여부를 확인하거나 터미널 CLI를 시도하세요.
- **무료 서버가 자주 끊겨요.** 매일 쓰는 서버나 업무용 기기에는 [내 서버](own-server.ko.md)가 더 안정적이에요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
