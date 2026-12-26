---
layout: guide
lang: ko
title: "Signal 메시지, 통화 및 TLS 프록시"
description: "VPN을 통해 Signal 메시지와 통화를 연결하거나 Signal TLS 프록시 링크를 입력하세요."
entrance: open
order: 31
---

# Signal 메시지, 통화 및 TLS 프록시

[English](signal.md)

현재 네트워크에서 Signal 메시지가 전송되지 않거나 음성 및 영상 통화가 연결되지 않나요?

## 해결 방법

1. 기기에서 사용할 수 있다면 먼저 Signal의 기본 검열 우회 기능(Signal 설정 → 개인 정보 보호 → 고급 → 검열 우회)을 켜 보세요.
2. 컴퓨터에서는 Proxy Workbench를 열고 **Internet** (인터넷)을 선택한 다음 **Connect** (연결)를 누르고 **Entire computer** (컴퓨터 전체)([VPN을 거칠 항목 선택](whole-computer.ko.md))를 켜서 Signal Desktop과 UDP 통화 트래픽이 VPN을 거치도록 하세요.
3. 휴대전화에서는 신뢰할 수 있는 사람이 보낸 Signal 프록시 링크(`https://signal.tube/#...`)를 열고 Signal에서 확인하세요([Signal 프록시 지원](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).
4. 서버에서 직접 TLS 프록시를 운영하려면 공식 [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy) 안내를 따르세요. Proxy Workbench는 Signal TLS 프록시를 자동으로 설정하지 않아요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

## Android 휴대전화에서

1. [Workbench VPN](phone-android.ko.md)을 열고 **용도: 모두**를 누른 다음 **통화**를 선택하세요.
2. **연결**을 누르고 음질이 불안정하면 **더보기** → **게임 및 통화**를 확인하세요.

Signal은 메시지와 통화를 종단 간 암호화하므로 프록시나 VPN 서버는 메시지 내용을 읽을 수 없어요. 다만 프록시는 내 IP 주소를 볼 수 있어요. Signal 통화에는 TCP 443이 필요하며 UDP(그룹 통화용 포트 3478 및 10000 포함)가 허용될 때 가장 잘 작동해요([Signal 지원](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## 작동하지 않을 때

- 메시지는 되는데 통화가 안 돼요. 서버가 UDP를 차단할 수 있어요. 컴퓨터에서는 **Another server** (다른 서버)를 누르고, Android에서는 **게임 및 통화**를 이용하세요.
- Signal Desktop이 오프라인 상태예요. **Entire computer** (컴퓨터 전체)가 켜져 있는지 확인하세요.
- TLS 프록시 링크가 연결되지 않아요. 링크를 운영하는 사람에게 확인하거나 대신 VPN으로 전환하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
