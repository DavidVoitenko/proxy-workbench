---
layout: guide
lang: ko
title: "Minecraft 서버가 VPN이나 프록시를 거부할 때"
description: "컴퓨터나 Android에서 다른 앱은 VPN을 유지하면서 Minecraft만 직접 연결하는 방법이에요."
entrance: open
order: 23
---

# Minecraft 서버가 VPN이나 프록시를 거부할 때

[English](minecraft.md)

VPN이나 프록시가 켜져 있을 때 Minecraft 멀티플레이어 서버가 연결을 거부해요.

많은 멀티플레이어 서버가 봇과 차단 회피를 막기 위해 알려진 VPN과 프록시 주소를 차단해요. [Minecraft 도움말](https://help.minecraft.net/hc/en-us)도 멀티플레이어가 실패할 때 VPN, 프록시, 방화벽, NAT, 포트를 확인하라고 권장해요. 게임 서버에 내 IP 주소를 보여 주는 데 동의할 때만 예외로 추가하세요. 같은 Java 실행 파일을 쓰는 다른 프로그램도 VPN 밖으로 나갈 수 있어요.

## 컴퓨터에서

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 여기서는 프로그램 버튼 이름을 영어로 쓰고 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Choose which sites go through the connection** (연결을 거칠 사이트 선택)을 누르세요.
3. Windows나 Linux에서는 **Programs without the VPN** (VPN을 거치지 않는 프로그램) 아래에서 **Choose a program** (프로그램 선택)을 누르고 Minecraft Launcher와 그 런처가 실행하는 게임 또는 Java 파일을 모두 추가하세요([프로그램 하나만 VPN으로 연결하기](one-program.ko.md) 보기).
4. Mac에 프로그램 선택 기능이 없으면 **Everything except** (다음을 제외한 모든 사이트)를 선택하고 서버 도메인 이름을 입력하세요. 하위 도메인도 함께 포함돼요.
5. **Save** (저장)를 누르고 Minecraft를 다시 시작한 뒤 서버에 다시 접속하세요.

## Android 휴대전화에서

1. [Workbench VPN](phone-android.ko.md)을 열고 **더보기**, **VPN을 사용할 앱**을 차례로 누르세요.
2. 다른 앱은 VPN을 유지하면서 직접 연결되도록 Minecraft를 끄세요.
3. Minecraft를 닫았다가 다시 여세요.

컴퓨터에서는 **Always hide my address** (항상 내 주소 숨기기)가 켜져 있으면 예외 목록이 잠시 멈춰요. 항상 각 서버의 VPN 및 프록시 규칙을 지키세요.

## 작동하지 않을 때

- 서버가 여전히 거부해요. 런처가 쓰는 Java 실행 파일을 추가했는지 확인하세요.
- 네트워크에서 Minecraft 자체가 차단돼 있어요. 게임을 제외하지 말고 VPN을 켠 채 **Entire computer** (전체 컴퓨터)를 켜고 **Another server** (다른 서버)나 [내 프록시](own-proxy.ko.md)를 사용해 보세요.
- 다른 멀티플레이어 오류가 나요. 게임 버전이 서버와 맞는지 확인하고 [Minecraft 도움말](https://help.minecraft.net/hc/en-us)에서 계정이나 방화벽 안내를 확인하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
