---
layout: guide
lang: ko
title: "호텔, 카페 또는 공항 Wi-Fi"
description: "먼저 Wi-Fi 로그인 페이지를 통과한 다음 Proxy Workbench가 스스로 연결되게 하세요."
entrance: open
order: 36
---

# 호텔, 카페 또는 공항 Wi-Fi

[English](hotel-wifi.md)

호텔, 카페, 공항 Wi-Fi는 자체 페이지에서 로그인을 요구하는데, VPN이 그 페이지를 막거나 연결 중에 멈출 수 있어요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. 호텔이나 카페 Wi-Fi에 연결한 다음 Proxy Workbench를 여세요. 컴퓨터에서는 **Internet → Connect** (인터넷 → 연결)를 누르고, Android에서는 **연결**을 누르세요.
2. 앱이 네트워크 로그인을 먼저 하라고 알리면, 컴퓨터에서는 브라우저에서 아무 일반 사이트나 열어 Wi-Fi 로그인 페이지가 나타나게 하세요. Android에서는 **로그인 페이지 열기** (또는 **로그인**)를 누르세요. 다른 앱은 보호된 상태로 로그인 페이지만 VPN 밖으로 열려요.
3. 로그인(객실 번호, 접속 코드, 동의 버튼 등)을 마치고 로그인 페이지를 닫으세요.
4. 몇 초 기다리세요. 컴퓨터에서는 검색이 자동으로 재개돼요(앱이 최대 30분 동안 지켜봐요). Android에서도 로그인 뒤 검색이 자동으로 시작돼요.
5. 다음 여행을 위해 컴퓨터에서 **All ways and settings → Unfamiliar networks** (모든 방법 및 설정 → 낯선 네트워크)를 열고 집 Wi-Fi에 **This network is mine** (내 네트워크예요)을 표시한 다음 **Turn the VPN on in networks I have not marked as mine** (내가 내 네트워크로 표시하지 않은 네트워크에서 VPN 켜기)에 체크하세요. 새 네트워크의 첫 몇 초는 여전히 VPN 없이 연결돼요.

**Always hide my address** (항상 내 주소 숨기기), **Double** (이중) 보호 또는 Tor가 켜져 있으면 연결될 때까지 인터넷이 닫혀 있어요. 먼저 **Disconnect** (연결 끊기, Android에서는 **연결 끊기**)를 누르고 Wi-Fi 페이지에서 로그인한 뒤 다시 **Connect** (연결)를 누르세요([연결 제어의 모든 것](../vpn/connection-control.md)).

공용 Wi-Fi에서는 낯선 사람의 무료 서버로 비밀번호를 입력하거나 은행 사이트를 열지 마세요([안전한가요?](is-it-safe.ko.md)).

## 작동하지 않을 때

- **로그인 페이지가 열리지 않아요.** **Disconnect** (연결 끊기)를 누르고 브라우저에서 일반 사이트를 열어 로그인 화면을 띄운 뒤 로그인을 마치고 다시 **Connect** (연결)를 누르세요.
- **로그인 후에도 여전히 연결되지 않아요.** 잠시 기다렸다가 **Try again** (다시 시도, Android에서는 **다시 시도**)을 누르거나, 호텔 Wi-Fi가 VPN 포트를 막는지 확인하세요([연결됐는데 아무것도 열리지 않을 때](connected-but-nothing-opens.ko.md)).
- **앱이 재개를 묻지 않아요.** 로그인하는 동안 Proxy Workbench를 열어 두세요. 계속 대기 상태면 직접 **Connect** (연결)를 누르세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
