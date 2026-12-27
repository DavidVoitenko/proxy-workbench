---
layout: guide
lang: ko
title: "iPhone에서 앱 하나만 VPN 끄기"
description: "iOS에서 보통 앱 하나만 VPN에서 제외할 수 없는 이유와 iPhone에서 쓸 수 있는 실용적인 대안을 알려드려요."
entrance: open
order: 14.4
---

# iPhone에서 앱 하나만 VPN 끄기

[English](iphone-exclude-app.md)

iOS에서는 보통 일반 VPN 앱이 이름으로 다른 앱을 제외할 수 없어요. Apple은 앱별 VPN 규칙을 조직이 MDM으로 관리하는 기기에만 허용해요([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). 그래서 [Hiddify](https://apps.apple.com/app/id6596777532)나 [Karing](https://apps.apple.com/app/id6472431552)에는 Android 같은 앱 제외 목록이 없어요.

## 대신 사용할 수 있는 방법

### 1. 사이트 이름(도메인) 규칙

한 서비스가 VPN을 거부한다면 해당 도메인(예: 은행 도메인)을 [Karing](https://apps.apple.com/app/id6472431552)이나 [Streisand](https://apps.apple.com/app/id6450534064)의 직접 연결 규칙에 추가하세요. 해당 도메인 요청은 직접 나가고 나머지 트래픽은 VPN으로 유지돼요.

### 2. 해당 앱을 연 동안 VPN 끄기

Apple의 **단축어** 앱([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios))과 **Karing**으로 자동화 두 개를 만드세요.

1. **자동화 → + → 앱**: 앱을 고르고 **열릴 때**를 선택한 뒤 **즉시 실행**을 고르고 VPN을 끄는 **Karing** 동작을 추가하세요.
2. **닫힐 때**를 선택해 **Karing**을 다시 켜는 두 번째 자동화를 만드세요.

전체 단계는 [iPhone VPN 자동 켜기](iphone-auto-vpn.ko.md)를 보세요. 해당 앱이 열려 있는 동안에는 모든 iPhone 트래픽이 VPN 없이 직접 나가요.

### 3. 앱 안의 지역 규칙

설정할 때 현재 있는 국가를 선택하세요. [Hiddify](https://apps.apple.com/app/id6596777532)에서는 **Region**, [Karing](https://apps.apple.com/app/id6472431552)에서는 **Country Or Region**이에요. 직접 목록을 만들지 않아도 많은 현지 사이트가 자동으로 직접 연결돼요.

### 4. 집의 컴퓨터를 통해 연결하기

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 여기서는 프로그램 버튼 이름을 영어로 쓰고 뜻을 괄호 안에 적었습니다.

iPhone이 Proxy Workbench의 **Without apps, over this Wi-Fi** (앱 없이 이 Wi-Fi로)로 연결되어 있다면([안내](phone-iphone.ko.md#2-앱-없이-이-wi-fi로)), 컴퓨터에서 **All ways and settings → Choose which sites go through the connection → All except** (모든 방법 및 설정 → 연결을 거칠 사이트 선택 → 다음을 제외한 모든 사이트)를 열고 도메인을 추가한 뒤 **Save** (저장)를 누르세요.

Android와 컴퓨터에서는 앱 이름으로 하나만 제외하는 기능이 바로 작동해요([프로그램 하나만 VPN으로 연결하기](one-program.ko.md)).

## 기억할 점

직접 연결되는 사이트나 앱에는 실제 IP 주소가 보이고, 인터넷 제공업체도 그 사이트를 여는 사실을 볼 수 있어요. 은행, 비밀번호, 결제는 모르는 사람이 운영하는 무료 서버보다 직접 연결이 보통 더 안전해요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
