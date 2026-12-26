---
layout: guide
lang: ko
title: "Samsung 및 LG TV에서 VPN 사용하기"
description: "Tizen이나 webOS에는 우리 VPN 앱을 설치할 수 없어요. 홈 게이트웨이나 TV 옆의 컴퓨터, 휴대전화를 이용하세요."
entrance: open
order: 20.3
---

# Samsung 및 LG TV에서 VPN 사용하기

[English](tv-samsung-lg.md)

Samsung TV는 Tizen을, LG TV는 webOS를 사용해요. 이 TV들에는 우리 앱을 설치할 수 없어요. 네트워크 설정에서 주소, 마스크, 게이트웨이, DNS는 입력할 수 있지만([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), HTTP 프록시 메뉴가 없어 우리 프로그램의 주소와 포트를 입력할 수 없어요.

## 홈 게이트웨이 이용하기

**필요한 것:** 공유기에 유선 케이블로 연결되어 항상 켜져 있는 Linux 컴퓨터예요. 먼저 [게이트웨이를 설정](home-gateway.ko.md)하면 TV에 입력할 네 가지 숫자가 표시돼요.

1. Samsung: 설정 → 일반(또는 연결) → 네트워크 → 네트워크 상태 → IP 설정을 여세요. IP 설정과 DNS 설정을 수동 입력으로 바꾸세요.
2. webOS 6 이상 LG: 전체 설정 → 일반 → 네트워크를 열고 유선 또는 Wi-Fi 연결을 선택한 다음 편집을 누르세요(Wi-Fi의 경우 고급 Wi-Fi 설정). 자동 설정을 끄세요. 구형 모델은 전체 설정 → 네트워크 또는 연결에서 시작하세요.
3. 게이트웨이에 표시된 IP 주소, 서브넷 마스크, 게이트웨이, DNS를 입력하고 연결하세요.
4. 원래대로 돌리려면 모든 항목을 다시 자동으로 설정하세요.

공유기에서 [IPv6도 확인](home-gateway.ko.md#ipv6-확인하기)하세요. 그렇지 않으면 트래픽 일부가 VPN을 거치지 않아요.

<a id="through-a-windows-computer"></a>

## Windows 컴퓨터 이용하기

TV를 컴퓨터의 Wi-Fi 핫스팟에 연결하는 방법이에요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench에서 **Internet** (인터넷)을 선택하고 **Connect** (연결)를 누른 다음 **All ways and settings** (모든 방법 및 설정)를 열고 **Entire computer** (전체 컴퓨터)를 켜세요. Windows가 물어보면 **예**를 누르세요.
2. Windows에서 설정 → 네트워크 및 인터넷 → 모바일 핫스팟을 열고 켜세요.
3. TV에서 해당 Wi-Fi 네트워크에 연결하세요.

일부 Windows 버전은 VPN을 거치지 않고 일반 연결을 공유해요. TV에 여전히 평소 국가가 표시되면 게이트웨이나 [컴퓨터의 케이블 연결](xbox.ko.md#ethernet-cable-from-a-windows-computer)을 사용하세요.

## 컴퓨터나 휴대전화 화면 보여 주기

그러면 영상이 VPN을 통해 기기에서 재생되고 TV에는 화면만 표시돼요.

- 컴퓨터에서 HDMI 케이블을 연결하는 것이 가장 간단해요.
- 케이블 없이 연결하려면 Windows에서는 [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display), Mac에서는 [화면 미러링](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac), 휴대전화에서는 [Samsung 미러링](https://www.samsung.com/us/support/answer/ANS10001896/) 또는 [LG 미러링](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809)을 이용하세요. 모든 모델이 각 방식을 지원하는 것은 아니에요.
- 전체 화면을 미러링하세요. 영상 안의 캐스트 버튼을 누르면 TV가 VPN을 거치지 않고 영상을 직접 불러와요.
- Samsung은 미러링 중 VPN 설정 오류가 나타나면 VPN을 끄라고 안내해요. 그럴 때는 케이블을 사용하세요. 일부 유료 서비스는 미러링을 허용하지 않아요.

휴대전화 핫스팟은 도움이 되지 않아요. 우리 휴대전화 앱은 주소와 포트로 VPN을 공유하는데 이 TV들에는 입력할 곳이 없어요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
