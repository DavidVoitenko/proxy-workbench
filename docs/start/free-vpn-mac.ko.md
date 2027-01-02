---
layout: guide
lang: ko
title: "가입 없는 Mac 무료 VPN"
description: "계정과 광고 없이 macOS(Apple Silicon, Intel)에서 Proxy Workbench를 쓰세요. Safari와 Mac 전체 모드도 지원해요."
entrance: open
order: 62
---

# 가입 없는 Mac 무료 VPN

[English](free-vpn-mac.md)

Proxy Workbench는 계정, 광고, 가입이 없는 macOS(Apple Silicon 및 Intel)용 무료 오픈 소스 VPN이에요. 기본으로 macOS 시스템 프록시를 설정해 Safari와 다른 브라우저가 바로 작동하고, 연결을 끊으면 설정을 되돌려 놓아요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ko.html">Proxy Workbench 다운로드</a></p>

## Mac에서 연결하는 방법

1. [다운로드 페이지](https://proxyworkbench.com/download.ko.html)에서 Mac용 `.dmg` 파일을 내려받아(또는 터미널에서 `curl -fsSL https://proxyworkbench.com/install.sh | sh`로 설치) 먼저 SHA-256 체크섬을 확인하세요.
2. 디스크 이미지를 열고 Proxy Workbench를 **응용 프로그램**으로 드래그하세요.
3. 앱을 실행하세요. macOS가 앱을 확인할 수 없다고 하면 **완료**를 누르고 **시스템 설정 → 개인정보 보호 및 보안 → 보안**을 열어 **확인 없이 열기**를 누르세요([자세히 보기](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. 왼쪽에서 **Internet** (인터넷)을 선택하고 **Connect** (연결)를 누르세요. 시스템이 프록시 설정 변경을 위해 macOS 관리자 비밀번호를 물으면 확인하세요.
5. **You are connected** (연결됨) 또는 **On, without a server** (켜짐, 서버 없음)가 나올 때까지 기다리세요. 연결을 끊을 때는 앱이나 시계 옆 메뉴 막대 아이콘에서 하세요.

무료 서버는 낯선 사람이 운영하므로 온라인 뱅킹, 비밀번호, 업무 문서는 열지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)). 시스템 프록시를 무시하는 프로그램에는 [**Entire computer** (전체 컴퓨터)](whole-computer.ko.md)를 켜세요.

## macOS가 앱을 확인할 수 없다고 하는 이유

Mac 빌드에는 아직 유료 Apple Developer 서명이 없어서 정품 파일이라도 Gatekeeper가 경고해요. 악성코드가 발견됐다는 뜻은 아니에요. **확인 없이 열기**를 쓰기 전에 다운로드 페이지의 SHA-256 체크섬을 먼저 확인하세요.

## Safari에서도 작동하나요?

네. 기본 **Browser and most programs** (브라우저 및 대부분의 프로그램) 모드에서 Proxy Workbench가 macOS HTTP 및 HTTPS 프록시 설정을 바꾸므로, 별도 확장 프로그램 없이도 Safari가 연결을 사용해요([Mac의 Safari 안내서](safari-mac.ko.md)).

## Mac에서 특정 앱만 VPN을 거치게 할 수 있나요?

아니요. macOS는 어떤 프로그램이 연결을 열었는지 앱에 안정적으로 알려 주지 않아서 Mac에서는 앱별 목록을 숨겨 뒀어요. 대신 **Choose which sites go through the connection** (연결을 거칠 사이트 선택) 아래에서 **Everything except** (다음을 제외한 모든 사이트) 또는 **Only sites from my list** (내 목록의 사이트만)를 사용하세요([자세히 보기](whole-computer.ko.md#일부-사이트만)).

## 작동하지 않을 때

- **Safari에 여전히 이전 국가가 표시돼요.** macOS 설정에서 iCloud 비공개 릴레이를 일시 중지하거나 [**Entire computer** (전체 컴퓨터)](whole-computer.ko.md)를 켜세요([Safari 안내서](safari-mac.ko.md)).
- **확인 없이 열기 버튼이 보이지 않아요.** 먼저 앱을 한 번 실행해 macOS가 시도를 기록하게 하세요. 버튼은 약 한 시간 동안 나타나요.
- **완료 버튼이 없어요.** macOS 14 이하예요. **취소**를 누르고 **응용 프로그램** 폴더에서 Control 키를 누른 채 앱을 클릭해 **열기**를 선택한 다음 **열기**를 한 번 더 누르세요.
- **다른 VPN이 켜져 있어요.** 먼저 다른 VPN 연결을 끊거나 [연결됐지만 아무것도 열리지 않을 때](connected-but-nothing-opens.ko.md)를 확인하세요.
- **충돌 후 인터넷이 안 돼요.** Proxy Workbench를 다시 열어 프록시 설정을 복구하거나 [VPN 사용 후 인터넷 복구하기](fix-internet.ko.md)를 따르세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
