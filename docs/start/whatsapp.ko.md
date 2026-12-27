---
layout: guide
lang: ko
title: "WhatsApp 메시지 및 통화"
description: "UDP를 지원하는 VPN으로 WhatsApp 통화 문제를 해결하거나, 메시지용 공식 WhatsApp 채팅 프록시를 실행하세요."
entrance: open
order: 30
---

# WhatsApp 메시지 및 통화

[English](whatsapp.md)

WhatsApp 메시지가 전송되지 않거나, 음성 및 영상 통화가 다시 연결 중 상태로 멈추고 끊겨요.

## Android 휴대전화에서 통화와 메시지 이용하기

1. [Workbench VPN](phone-android.ko.md)을 열고 **용도: 모두**를 누른 다음 **통화**를 선택하세요. 그러면 앱이 지연이 작고 일정하게 UDP를 전달하는 서버를 선택해요.
2. **연결**을 누르고 **서버 없음**이 아니라 서버를 통해 연결됐는지 확인하세요.
3. 통화가 계속 끊기면 **더보기** → **게임 및 통화**를 열고 **게임 서버 찾기**를 눌러 UDP 응답 시간을 비교하세요.

## 컴퓨터에서 통화와 메시지 이용하기

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 **Internet** (인터넷)을 선택한 다음 **Connect** (연결)를 누르고 **Entire computer** (전체 컴퓨터)를 켜세요([VPN을 거칠 항목 선택](whole-computer.ko.md)).
2. WhatsApp 통화에는 UDP 및 TCP 포트 3478, 3480, 3484가 필요해요([WhatsApp 통화 FAQ](https://faq.whatsapp.com/1318057905455179)). 브라우저 전용 프록시는 통화를 전달하지 못해요.

## 휴대전화 VPN 없이 메시지용 프록시 쓰기

1. Docker가 설치된 Linux 컴퓨터에서 `proxy-workbench whatsapp-proxy`를 사용하세요. 계획(`plan`)을 검토하고 이미지를 검증한 다음 프록시를 시작(`start`)하고 설정 안내(`guide`)를 받으세요([WhatsApp 프록시 안내](../gateway/whatsapp-proxy.md)).
2. 신뢰할 수 있는 네트워크를 사용하세요. 열린 포트에 접근할 수 있는 사람은 누구나 프록시를 쓸 수 있어요. 휴대전화에서 WhatsApp 설정 → 저장 용량 및 데이터 → 프록시를 열고 주소를 입력하세요([WhatsApp 프록시 FAQ](https://faq.whatsapp.com/520504143274092)).

WhatsApp의 기본 채팅 프록시는 텍스트와 미디어만 전달하며 음성이나 영상 통화는 지원하지 않아요. 메시지는 WhatsApp에 의해 계속 종단 간 암호화돼요.

## 작동하지 않을 때

- 통화가 계속 다시 연결돼요. 일부 무료 서버는 UDP를 차단하거나 버려요. **Another server** (다른 서버)를 누르거나 가까운 국가를 선택하세요. 정기적인 통화에는 [내 서버](own-server.ko.md)가 더 안정적이에요.
- WhatsApp 웹은 되는데 데스크톱 앱이 안 돼요. **Entire computer** (전체 컴퓨터)가 켜져 있는지 확인하세요.
- Docker 프록시를 멈춘 뒤 메시지가 오지 않아요. WhatsApp에서 프록시 설정을 끄세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
