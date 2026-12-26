---
layout: guide
lang: ko
title: "동영상 및 스트리밍 서비스"
description: "동영상에 맞는 빠른 서버를 고르고 열리는 항목을 확인하세요. 스트리밍 앱이 VPN을 차단하는 이유도 알아봅니다."
entrance: open
order: 29
---

# 동영상 및 스트리밍 서비스

[English](video-services.md)

동영상 사이트나 스트리밍 앱이 버퍼링되거나, 콘텐츠를 사용할 수 없다고 나오거나, VPN이나 프록시를 끄라는 메시지가 표시돼요.

주요 스트리밍 플랫폼은 지역 라이선스 때문에 알려진 VPN과 데이터센터 주소를 적극적으로 차단해요. 예를 들어 [Netflix 고객 센터](https://help.netflix.com/en/node/277)는 VPN과 프록시가 프록시 오류를 일으키는 이유를 설명하며, 광고형 멤버십과 라이브 이벤트에서는 VPN이 지원되지 않는다고 안내해요. 어떤 VPN도 모든 동영상 카탈로그에 대한 접속을 보장할 수는 없어요.

## 컴퓨터에서

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Country** (국가)를 누르고 필요한 국가를 선택하세요([국가 선택](choose-country.ko.md)).
3. **All ways and settings** (모든 방법 및 설정) → **Set which sites must open** (열려야 하는 사이트 설정) → **Which sites must open?** (어떤 사이트가 열려야 하나요?)를 열고 사이트 주소(예: `youtube.com`)를 입력한 다음 **Save** (저장)와 **Connect** (연결)를 누르세요.
4. **Speed and cleanliness** (속도와 주소)를 눌러 처리 속도와 서버 주소가 프록시로 표시되는지 확인하세요([속도와 주소 확인](check-connection.ko.md)).
5. 브라우저 대신 데스크톱 동영상 앱을 사용한다면 **Entire computer** (전체 컴퓨터)를 켜세요([VPN을 거칠 항목 선택](whole-computer.ko.md)).

## Android 휴대전화에서

1. [Workbench VPN](phone-android.ko.md)을 열고 **용도: 모두**를 누른 다음 **동영상**을 선택하세요. 그러면 앱이 더 빠르고 안정적인 서버를 우선 골라요.
2. 필요하면 **국가**에서 국가를 선택하고 **연결**을 누르세요. 주요 사이트를 테스트하려면 **더보기** → **열리는 서비스**를 확인하세요.

## 작동하지 않을 때

- 서비스에서 VPN이나 프록시를 사용 중이라고 나와요. 무료 공개 서버는 자주 감지돼요. **Another server** (다른 서버)를 시도하거나, [내 프록시](own-proxy.ko.md)를 쓰거나, 사이트와 하위 도메인에 내 IP 주소를 공유해도 괜찮은 경우에만 **Everything except** (다음을 제외한 모든 사이트)를 사용하세요.
- 동영상이 계속 버퍼링돼요. 컴퓨터에서 현재 서버로 [동영상 연결을 테스트](../vpn/network-modes.md)하세요. 속도와 멈춤을 측정하며, 특정 영화에 대한 접근 여부는 확인할 수 없어요.
- TV나 콘솔에서 시청하고 있어요. [TV, 콘솔 또는 공유기](tv-console-router.ko.md)를 참고하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
