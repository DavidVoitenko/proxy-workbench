---
layout: guide
lang: ko
title: "가입 없는 Windows 무료 VPN"
description: "계정과 광고 없이 Windows 10 또는 11에 Proxy Workbench를 설치하고 파일을 확인한 뒤 버튼 하나로 연결하세요."
entrance: open
order: 61
---

# 가입 없는 Windows 무료 VPN

[English](free-vpn-windows.md)

Proxy Workbench는 계정, 광고, 서류 요구가 없는 Windows 10 및 11(64비트)용 무료 오픈 소스 VPN이에요. **Connect** (연결)를 누르면 브라우저 설정을 쉽게 복구할 수 있는 상태로 작동하는 서버나 프록시를 찾아 연결해요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ko.html">Proxy Workbench 다운로드</a></p>

## Windows에서 연결하는 방법

1. [다운로드 페이지](https://proxyworkbench.com/download.ko.html)에서 Windows 설치 파일(또는 포터블 압축 파일)을 내려받아 열기 전에 SHA-256 체크섬을 비교하세요. PowerShell로도 설치할 수 있어요: `irm https://proxyworkbench.com/install.ps1 | iex` ([명령어 한 줄 안내](connect.ko.md#one-command)).
2. 파일을 실행하세요. Windows가 "Windows의 PC 보호"를 표시하면 **추가 정보**와 **실행**을 차례로 누르세요([경고 이유](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택한 뒤 **Connect** (연결)를 누르세요.
4. 무료 서버에 대한 첫 안내를 읽으세요. 낯선 사람이 운영하며 내가 여는 사이트를 볼 수 있어요. **Got it, connect** (알겠어요, 연결)를 누르거나 건너뛰려면 **Only without other people’s servers** (다른 사람의 서버 없이만)를 누르세요.
5. **You are connected** (연결됨) 또는 **On, without a server** (켜짐, 서버 없음)가 나올 때까지 기다리세요. 브라우저 밖의 앱에도 적용하려면 [**Entire computer** (전체 컴퓨터)](whole-computer.ko.md)를 켜세요. 다 쓰면 **Disconnect** (연결 끊기)를 누르세요.

무료 서버는 낯선 사람 소유라서 공개 페이지와 동영상에는 괜찮지만 비밀번호, 은행, 업무 문서에는 맞지 않아요([얼마나 안전한가요?](is-it-safe.ko.md)). 소스 코드는 AGPL-3.0-only로 공개되어 있어요.

## Windows SmartScreen이 설치 파일을 경고하는 이유

Windows 빌드에는 아직 유료 게시자 서명이 없어서 정상 파일에도 SmartScreen이 "알 수 없는 게시자"를 표시해요. 먼저 다운로드 페이지에서 SHA-256 체크섬을 확인하고, 스마트 앱 컨트롤이나 백신 경고는 절대 끄지 마세요.

## Windows 7이나 스마트 앱 컨트롤 환경에서도 작동하나요?

Proxy Workbench는 Windows 7에서 실행되지 않아요. 대신 오래된 PC는 같은 집 네트워크의 최신 컴퓨터에서 연결을 빌려 쓸 수 있어요([Windows 7 안내서](windows-7.ko.md)). 스마트 앱 컨트롤은 서명되지 않은 앱을 차단하므로 그대로 켜 두고 다른 컴퓨터나 [Android 휴대전화](phone-android.ko.md)를 사용하세요.

## Windows 프로그램 하나만 VPN을 거치게 할 수 있나요?

네. **All ways and settings** (모든 방법 및 설정) → **Choose which sites go through the connection** (연결을 거칠 사이트 선택) → **Programs** (프로그램)에서 **Only these programs through the VPN** (이 프로그램만 VPN 사용)을 선택하고 프로그램을 추가한 뒤 **Whole computer, every program (VPN)** (전체 컴퓨터, 모든 프로그램 (VPN))을 켜세요([자세히 보기](one-program.ko.md)).

## 작동하지 않을 때

- **백신이 `mihomo-`를 삭제해요.** 앱에 포함된 오픈 소스 네트워크 도우미예요. 백신을 끄는 대신 [정확한 해결 절차](../program/download-warnings.md#the-antivirus-removes-only-the-network-component)를 따르세요.
- **브라우저만 VPN을 사용해요.** [**Entire computer** (전체 컴퓨터)](whole-computer.ko.md)를 켜고 Windows 권한 창에서 확인하세요.
- **충돌 후 인터넷이 안 돼요.** Proxy Workbench를 다시 열어 프록시 설정을 복구하거나 [VPN 사용 후 인터넷 복구하기](fix-internet.ko.md)를 읽으세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
