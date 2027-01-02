---
layout: guide
lang: ko
title: "작동하지 않을 때: 이제 어떻게 하나요"
description: "앱에 표시된 메시지를 찾아 무엇을 눌러야 하는지 확인하세요."
entrance: both
order: 1
---

# 작동하지 않을 때: 이제 어떻게 하나요

[English](it-does-not-work.md)

컴퓨터에서는 왼쪽에서 **인터넷**을 선택하고 큰 글씨로 표시된 줄을 확인하세요. 현재 상황이 적혀 있어요. Android 휴대전화에서는 [모두 괜찮나요](#모두-괜찮나요)부터 확인하세요. 왼쪽에 **인터넷**이 없나요? [다운로드 페이지](https://proxyworkbench.com/download.ko.html)에서 4.0.0 이상 버전을 받으세요.

**눌러야 할 버튼: 다시 시도**

<!-- help-tree: written by packaging/help_tree.py -->
<a id="tree"></a>

## 질문 세 개, 할 일 하나

**어떤 기기인가요?**

<a id="computer"></a>

<details markdown="1">
<summary>컴퓨터</summary>

**무엇이 보이나요?**

<a id="off"></a>

<details markdown="1">
<summary>연결 안 됨</summary>

큰 원형 버튼을 누르세요.<br>[버튼 하나로 차단된 사이트 열기](connect.ko.md)

</details>

<a id="search"></a>

<details markdown="1">
<summary>서버 찾는 중 상태가 3분 넘게 계속됨</summary>

버튼을 눌러 중지한 다음 다시 누르세요.<br>[버튼 하나로 차단된 사이트 열기](connect.ko.md)

</details>

<a id="not-yet"></a>

<details markdown="1">
<summary>아직 연결 안 됨</summary>

**어떤 네트워크인가요?**

- **집 또는 모바일 인터넷**<br>휴대전화 핫스팟을 켜고 이 컴퓨터의 Wi‑Fi 목록에서 선택한 뒤 다시 시도하세요.<br>[버튼 하나로 차단된 사이트 열기](connect.ko.md)
- **호텔, 카페 또는 공항**<br>이 네트워크는 먼저 로그인이나 결제가 필요해요. ‘로그인 페이지 열기’를 누르세요. 로그인을 마치면 검색이 자동으로 이어져요.<br>[호텔, 카페 또는 공항 Wi-Fi](hotel-wifi.ko.md)
- **직장 또는 학교**<br>직장이나 학교 컴퓨터라면 관리자에게 문의하세요. 본인 기기라면 모바일 인터넷으로 바꾸세요.<br>[학교나 대학 네트워크에서 사이트가 차단된 경우](school-or-university-block.ko.md)
- **여기서는 일부 사이트만 열려요**<br>현재 이 네트워크에서는 허용 목록의 사이트만 열려요. 집 Wi-Fi 같은 다른 네트워크나 이런 제한에 맞는 키를 사용해 보세요.<br>[허용된 사이트만 열리는 경우](allowed-sites-only.ko.md)

</details>

<a id="offline"></a>

<details markdown="1">
<summary>인터넷 없음</summary>

**어떤 네트워크인가요?**

- **집 또는 모바일 인터넷**<br>인터넷이 없어요. Wi-Fi나 케이블을 확인하고 다시 시도하세요.<br>[연결됐는데 아무것도 열리지 않을 때](connected-but-nothing-opens.ko.md)
- **호텔, 카페 또는 공항**<br>이 네트워크는 먼저 로그인이나 결제가 필요하지만 주소를 숨기기 위해 인터넷이 차단돼 있어요. ‘로그인 페이지 열기’를 누르면 그 페이지만 열리고, 그다음에는 앱이 알아서 이어가요.<br>[호텔, 카페 또는 공항 Wi-Fi](hotel-wifi.ko.md)
- **직장 또는 학교**<br>직장이나 학교 컴퓨터라면 관리자에게 문의하세요. 본인 기기라면 모바일 인터넷으로 바꾸세요.<br>[학교나 대학 네트워크에서 사이트가 차단된 경우](school-or-university-block.ko.md)

</details>

<a id="weak"></a>

<details markdown="1">
<summary>연결 약함</summary>

할 일은 없어요. 앱이 다른 서버를 고르는 중이에요<br>[속도와 주소 확인](check-connection.ko.md)

</details>

<a id="bare"></a>

<details markdown="1">
<summary>켜짐, 서버 없음</summary>

서버를 통해 연결<br>[연결됐는데 아무것도 열리지 않을 때](connected-but-nothing-opens.ko.md)

</details>

<a id="site"></a>

<details markdown="1">
<summary>사이트가 열리지 않나요?</summary>

이미 연결되어 있어요. 사이트 페이지를 새로고침하세요.<br>[사이트나 메신저가 열리지 않을 때](site-does-not-open.ko.md)

</details>

<a id="nothing"></a>

<details markdown="1">
<summary>연결됐는데 아무것도 열리지 않을 때</summary>

다른 서버를 선택하세요. 그래도 아무것도 안 열리면 ‘연결 끊기’를 누르고 인터넷 연결 자체, 날짜와 시간, 다른 VPN이 켜져 있는지 확인하세요.<br>[연결됐는데 아무것도 열리지 않을 때](connected-but-nothing-opens.ko.md)

</details>

<a id="proxy"></a>

<details markdown="1">
<summary>내 서버가 응답하지 않아요.</summary>

이 프록시가 응답하지 않아요. 주소와 포트를 확인하거나 판매자에게 문의하세요.<br>[내 프록시로 연결하기](own-proxy.ko.md)

</details>

<a id="after-vpn"></a>

<details markdown="1">
<summary>VPN 사용 후 인터넷 복구</summary>

VPN을 껐는데 사이트가 안 열리나요? 점검은 아무것도 바꾸거나 사이트를 열지 않고 이 컴퓨터의 설정만 확인해요. 앱 이름은 단서일 뿐 원인은 다를 수 있어요.<br>[VPN 사용 후 인터넷 복구](fix-internet.ko.md)<br>[인터넷이 완전히 끊김](#gone)

</details>

<a id="start"></a>

<details markdown="1">
<summary>시스템에서 앱을 열 수 없음.</summary>

[안전하게 여는 방법](../program/download-warnings.md#if-your-system-warns-about-a-download)을 확인하세요.

</details>

[앱의 모든 메시지](messages.ko.md#computer)

</details>

<a id="android"></a>

<details markdown="1">
<summary>Android 휴대전화</summary>

**무엇이 보이나요?**

[모두 괜찮나요](#health)

<a id="android-blocked"></a>

<details markdown="1">
<summary>인터넷은 연결됐지만 이 네트워크에서 모든 시도가 차단됐어요. 다른 네트워크를 쓰는 게 가장 좋아요.</summary>

**어떤 네트워크인가요?**

- **집 또는 모바일 인터넷**<br>다른 네트워크 선택<br>[Android 휴대전화에서 차단된 사이트 열기](phone-android.ko.md)
- **호텔, 카페 또는 공항**<br>이 네트워크에서는 먼저 자체 페이지에서 로그인해야 해요. 그러면 검색이 자동으로 시작돼요.<br>[호텔, 카페 또는 공항 Wi-Fi](hotel-wifi.ko.md)
- **직장 또는 학교**<br>직장이나 학교 컴퓨터라면 관리자에게 문의하세요. 본인 기기라면 모바일 인터넷으로 바꾸세요.<br>[학교나 대학 네트워크에서 사이트가 차단된 경우](school-or-university-block.ko.md)
- **여기서는 일부 사이트만 열려요**<br>현재 이 네트워크에서는 허용된 사이트만 열려요. 모바일 데이터를 사용 중이라면 비행기 모드를 켰다가 한 번 꺼 보세요.<br>[허용된 사이트만 열리는 경우](allowed-sites-only.ko.md)

</details>

<a id="android-offline"></a>

<details markdown="1">
<summary>네트워크는 연결됐지만 인터넷이 응답하지 않아요. 공유기나 잔액을 확인하거나 다른 네트워크를 선택하세요.</summary>

인터넷에 연결되지 않았어요. Wi-Fi, 모바일 데이터, 잔액을 확인하고 다시 시도하세요.<br>[연결됐는데 아무것도 열리지 않을 때](connected-but-nothing-opens.ko.md)

</details>

<a id="android-country"></a>

<details markdown="1">
<summary>현재 이 국가의 서버가 응답하지 않아요. 나중에 다시 시도하거나 ‘다른 방법’의 ‘가장 빠른 국가 선택’을 고르세요.</summary>

가장 빠른 국가 선택<br>[국가 선택](choose-country.ko.md)

</details>

<a id="android-vpn"></a>

<details markdown="1">
<summary>다른 VPN이 켜져 있어 이 앱을 막고 있어요.</summary>

VPN 설정 열기<br>[모든 VPN 끄기 또는 삭제하기](turn-off-vpn.ko.md)

</details>

<a id="android-permission"></a>

<details markdown="1">
<summary>VPN을 쓰려면 Android 권한이 필요해요. Android 창에서 허용하세요.</summary>

Android에서 VPN 권한을 받지 못했어요. 버튼을 다시 누르고 Android 창에서 허용하세요.<br>[Android에서 Workbench VPN은 어떤 권한이 필요한가요?](android-permissions.ko.md)

</details>

<a id="android-site"></a>

<details markdown="1">
<summary>사이트가 열리지 않나요?</summary>

이미 연결되어 있어요. 사이트 페이지를 새로고침하세요.<br>[사이트나 메신저가 열리지 않을 때](site-does-not-open.ko.md)

</details>

[앱의 모든 메시지](messages.ko.md#android)

</details>

<a id="iphone"></a>

<details markdown="1">
<summary>iPhone 및 Apple TV</summary>

**iPhone / iPad**. sing-box에서 선택한 프로필과 VPN 스위치를 확인하세요. 단축어가 작동하지 않으면 여기서 VPN을 켜세요. 서버 목록을 업데이트하고 다른 국가를 선택해 다시 확인하세요. [설정을 바꾸는 방법](iphone-auto-switch.ko.md) · [앱과 App Store 없이 사용하기](iphone-built-in-vpn.ko.md)

</details>

<a id="tv"></a>

<details markdown="1">
<summary>TV 및 콘솔</summary>

- [TV, 콘솔 또는 공유기](tv-console-router.ko.md)
- [Android TV, Google TV, TV 박스, Apple TV, Samsung, LG](android-tv.ko.md)
- [Fire TV Stick: VPN 앱 설치](fire-tv.ko.md)
- [PlayStation: VPN으로 PS5와 PS4 연결하기](playstation.ko.md)
- [Xbox에서 VPN 사용하기: 핫스팟, 케이블 또는 공유기](xbox.ko.md)
- [Nintendo Switch와 Switch 2를 VPN으로 연결하기](nintendo-switch.ko.md)

</details>
<!-- /help-tree -->

## 직접 추가한 프록시가 응답하지 않음

1. **모든 방법 및 설정**을 누른 다음 **고급 사용자용**과 **내 서버**를 누르세요.
2. **모두 확인**을 누르세요. 작동하는 프록시나 서버에는 **84 ms**처럼 숫자가 표시돼요.
3. 모두 **작동 안 함**로 표시되나요? 판매자에게 다른 프록시를 요청하세요. 또는 프록시를 삭제하고 **인터넷**으로 돌아가 **연결**를 누르세요. 앱이 무료 서버를 찾아요.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: 응답 시간과 작동하지 않음 표시가 나온 확인 후 서버 목록 -->

<a id="gone"></a>

## 인터넷이 완전히 끊김

지금 이 부분을 사진으로 찍어 두세요. 인터넷이 끊기면 이 페이지를 다시 열 수 없어요.

1. Proxy Workbench를 실행하고 **인터넷**을 선택하세요. 컴퓨터의 네트워크 설정이 복원되지 않았다는 메시지가 있나요? **자세히**를 누른 다음 **설정 복원**을 누르세요. 큰 버튼에 **연결 끊기**라고 표시되면 누르세요.
2. 앱이 실행되지 않나요? 프록시를 직접 끄세요.
   - **Windows:** **설정 → 네트워크 및 인터넷 → 프록시**를 열고 **수동 프록시 설정**을 찾으세요. Windows 11에서는 **프록시 서버 사용** 옆의 버튼을 누르고 스위치를 끈 다음 **저장**을 누르세요. Windows 10에서는 **프록시 서버 사용**을 끄세요.
   - **macOS:** **시스템 설정 → 네트워크**를 열고 연결을 선택한 다음 **세부 정보 → 프록시**를 여세요. <strong>웹 프록시(HTTP)</strong>와 <strong>보안 웹 프록시(HTTPS)</strong>를 끄고 **확인**을 누르세요.

<a id="health"></a>

## 모두 괜찮나요

휴대전화 앱에서 **더보기**를 열고 **도움말**을 누른 다음 첫 번째 항목인 **모두 괜찮나요**를 누르세요. 연결에 실패하면 **다른 방법** 아래에도 같은 항목이 표시돼요.

1. **확인**을 누르세요.
2. 몇 초 기다리세요. 앱이 인터넷, 휴대전화 설정, 서버 목록, VPN을 확인하고 무엇을 먼저 고쳐야 하는지 알려 줘요.
3. 각 항목에 상태가 표시되고, 앱에서 도울 수 있는 경우 버튼 하나가 나타나요. 맨 아래에는 먼저 할 일을 한 줄로 안내해요.
4. 프로젝트에 내용을 보내려면 **보고서 복사**를 누르세요. 보고서에는 주소, 네트워크 이름, 사이트, 앱 이름이 들어 있지 않아요.

주소를 숨기거나 이중 보호를 사용 중이면 동의하지 않는 한 직접 네트워크 확인을 건너뛰어요.

## 다른 사람에게 물어보기

1. 컴퓨터에서는 오류 카드, 연결 확인 화면 또는 **작동 방식**에서 **잘 안 됐나요? 문의하기**를 누르세요. Android 휴대전화에서는 **아직 연결하지 못했어요** 카드나 **더보기**에서 **안 되나요? 문의하기**를 누르세요.
2. 무엇을 열려 했고 어떤 일이 있었는지 적으세요. 비밀번호, 키, 개인 주소는 빼세요. 메모 아래에 준비된 텍스트를 읽어 보세요.
3. **복사하고 Telegram 열기** (GitHub 계정 필요 없음) 또는 **복사하고 GitHub 열기**를 선택한 다음 채팅이나 새 토론에 텍스트를 붙여넣으세요. 지금 둘 다 차단돼 있으면 **복사만 하기**을 선택하고 나중에 보내세요. 앱이 자동으로 아무것도 보내지 않아요.

## 그래도 해결되지 않음

- **시스템에서 앱을 열 수 없음.** [안전하게 여는 방법](../program/download-warnings.md#if-your-system-warns-about-a-download)을 확인하세요.
- **연결됐지만 아무것도 열리지 않음.** [다섯 가지 원인을 순서대로 확인](connected-but-nothing-opens.ko.md).
- **다른 VPN이 방해함.** [끄거나 삭제하기](turn-off-vpn.ko.md).
- **VPN 요금이 청구됐나요?** [해지 방법](cancel-vpn-subscription.ko.md).
- **프록시가 너무 적음.** [작동하는 무료 프록시 찾기](find-free-proxies.ko.md)를 확인하세요.
- **휴대전화 앱이 작동하지 않음.** [Android](phone-android.ko.md#작동하지-않을-때) 또는 [iPhone](phone-iphone.ko.md#작동하지-않을-때)을 확인하세요.

여전히 문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
