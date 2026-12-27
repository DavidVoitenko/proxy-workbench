---
layout: guide
lang: ko
title: "Zoom 및 화상 회의"
description: "끊기거나 참여되지 않는 Zoom 통화를 해결하고 화상 회의에 맞는 서버를 고르세요."
entrance: open
order: 32
---

# Zoom 및 화상 회의

[English](zoom.md)

Zoom 회의가 멈추거나, 소리가 끊기거나, 현재 네트워크에서 연결되지 않아요.

## 해결 방법

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. [Zoom 네트워크 안내](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)에서는 프록시가 지연을 늘리기 때문에 실시간 오디오와 비디오는 웹 프록시를 우회하라고 권장해요. Zoom에 내 IP 주소가 보이는 것에 동의한다면 [한 프로그램만 VPN으로 연결하기](one-program.ko.md)를 이용해 제외할 수 있어요.
2. 네트워크에서 Zoom을 차단한다면 Proxy Workbench를 열고 **Internet** (인터넷)을 선택한 다음 **Connect** (연결)를 누르고 **Entire computer** (전체 컴퓨터)를 켜세요([VPN을 거칠 항목 선택](whole-computer.ko.md)). 그러면 Zoom의 UDP 미디어 스트림([Zoom 고객 센터](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) 기준 포트 3478, 3479, 8801~8810)도 VPN을 거쳐요.
3. **Country** (국가)에서 가까운 국가를 선택하세요([국가 선택](choose-country.ko.md)).
4. 회의 전에 **Speed and cleanliness** (속도와 주소)를 눌러 속도와 안정성을 확인하세요([속도와 주소 확인](check-connection.ko.md)).
5. 짧은 테스트 통화에 참여해 마이크와 카메라를 확인하세요.

## Android 휴대전화에서

1. [Workbench VPN](phone-android.ko.md)을 열고 **용도: 모두**를 누른 다음 **통화**를 선택하세요.
2. **연결**을 누르고 소리가 밀리면 **더보기** → **게임 및 통화**에서 UDP 지연을 확인하세요.

무료 공개 서버는 통화 중에 느려지거나 끊길 수 있어요. 업무 통화나 긴 회의에는 [내 서버](own-server.ko.md)가 더 안정적이에요.

## 작동하지 않을 때

- 소리나 화면이 끊겨요. 더 가까운 국가를 고르거나 **Another server** (다른 서버)를 누르고, 통화 중 HD 비디오를 끄세요.
- Zoom에 네트워크 오류가 표시돼요. **Entire computer** (전체 컴퓨터)가 켜져 있는지 확인하세요. 회사나 학교 네트워크에서는 엄격한 방화벽이 UDP 자체를 차단할 수 있어요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
