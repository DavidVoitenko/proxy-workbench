---
layout: guide
lang: ko
title: "Proxy Workbench로 Spotify 이용하기"
description: "컴퓨터의 Spotify에 로컬 프록시 주소를 입력하거나 Android에서 Spotify를 연결하세요."
entrance: open
order: 25
---

# Proxy Workbench로 Spotify 이용하기

[English](spotify.md)

현재 네트워크에서 Spotify가 열리지 않거나 Spotify 데스크톱 앱만 Proxy Workbench를 쓰게 하고 싶나요?

## 컴퓨터에서

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Choose which sites go through the connection** (연결을 거칠 사이트 선택)을 누르세요.
3. **Only programs that I set up myself** (직접 설정한 프로그램만)를 선택하고 **Save** (저장)를 누르세요(다른 앱에도 필요하다면 일반 VPN 모드를 켜 두세요. [한 프로그램만 VPN으로 연결하기](one-program.ko.md)를 참고하세요).
4. 필요하면 **Country** (국가)를 선택하세요. **Connect** (연결)를 누르세요. 다른 앱은 평소 연결을 유지하며 내 주소가 보일 수 있어요.
5. **Details** (세부 정보)를 열고 **Local address** (로컬 주소)(`127.0.0.1`과 포트 번호)를 복사하세요.
6. Spotify 데스크톱 앱에서 프로필 메뉴 → 설정을 열고 프록시 설정으로 스크롤한 뒤 HTTP 또는 SOCKS5를 선택하고 `127.0.0.1`과 해당 포트를 입력한 다음 Spotify를 다시 시작하세요.

## Android 휴대전화에서

Android용 Spotify에는 프록시 입력 칸이 없어요. [Workbench VPN](phone-android.ko.md)을 열고 **국가**에서 지원되는 국가를 선택한 다음 **연결**을 누르세요.

## Spotify 규정 안내

[Spotify 부정 사용 감지 안내](https://support.spotify.com/us/article/abuse-detection/)에 따르면 VPN이나 프록시 사용 시 보호 오류가 발생할 수 있으며 비활성화를 요청할 수 있어요. 계정 국가는 가입 위치와 결제 수단에 연결되어 있어요([Spotify 국가 또는 지역 설정](https://support.spotify.com/us/article/country-region-settings/)). 무료 공개 서버를 통해 Spotify 비밀번호나 결제 카드를 입력하지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)).

## 작동하지 않을 때

- Spotify가 요청을 처리할 수 없다고 표시해요. 공유 주소가 차단됐다면 **Another server** (다른 서버)를 누르거나 [내 프록시](own-proxy.ko.md)를 시도해 보세요.
- 프록시 항목이 없거나 작동하지 않아요. Spotify 프록시를 프록시 없음 또는 자동 감지로 되돌린 다음 Proxy Workbench를 **Everything** (모두)으로 바꾸고 **Entire computer** (전체 컴퓨터)([VPN을 거칠 항목 선택](whole-computer.ko.md))를 켜세요.
- Proxy Workbench를 닫은 뒤 Spotify가 작동하지 않아요. 앱이 실행 중이 아닐 때는 Spotify 프록시 설정을 자동 감지 또는 프록시 없음으로 되돌리세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
