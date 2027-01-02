---
layout: guide
lang: ko
title: "휴대전화 VPN을 다른 휴대전화나 컴퓨터와 공유하기"
description: "Android VPN을 두 번째 휴대전화로, USB 케이블이나 프록시로 공유하는 방법과 iPhone에서 쓸 수 있는 세 가지 방법을 안내해요."
entrance: open
order: 2.25
---

# 휴대전화 VPN을 다른 휴대전화나 컴퓨터와 공유하기

[English](share-from-phone.md)

휴대전화에서 켜 둔 VPN을 다른 휴대전화나 컴퓨터와 공유하고 싶거나, iPhone에서 공유해 봤는데 작동하지 않았나요?

**VPN 공유** (Android에서)

## Android에서 두 번째 휴대전화로 공유하기

1. 첫 번째 Android 휴대전화에서 Workbench VPN을 서버를 통해 연결하세요. 서버 없는 직접 우회 모드에서는 공유할 수 없어요.
2. 휴대전화 핫스팟을 켜거나 두 휴대전화를 같은 Wi-Fi 네트워크(게스트 Wi-Fi 제외)에 연결하세요.
3. **더보기 → VPN 공유**를 열고 **공유 켜기**를 누르세요. QR 코드와 **주소**, **포트**(보통 `8899`)가 표시돼요.
4. 두 번째 휴대전화에서 QR 코드를 스캔하세요.
   - Workbench VPN이 설치된 Android: **이 휴대전화로 연결**을 누르세요. 서버가 UDP를 지원하면 통화와 UDP 게임을 포함한 모든 앱이 첫 번째 휴대전화를 거쳐요.
   - iPhone: 설정 페이지를 열어 `/proxy.pac` 주소를 복사한 다음 설정 → Wi-Fi → i → 프록시 구성 → 자동을 열고 URL에 붙여넣으세요(또는 **주소**와 **포트**를 직접 입력해도 돼요).
   - 앱이 없는 Android: 이 Wi-Fi 네트워크의 설정을 열어 수동 프록시를 선택하고 **주소**와 **포트**를 입력하세요.
5. 두 번째 휴대전화가 프록시를 통해 사이트를 열면 첫 번째 Android 휴대전화에서 **예, 허용**을 누르세요.

## Android에서 USB 케이블 또는 프록시로 컴퓨터에 공유하기

기본 [Android 핫스팟과 USB 테더링](https://support.google.com/android/answer/9059108)은 VPN 앱([VpnService](https://developer.android.com/reference/android/net/VpnService))을 거치지 않아요. 대신 **VPN 공유**를 사용하세요.

1. Android 휴대전화에서 서버를 통해 Workbench VPN을 연결하세요.
2. USB 케이블로 연결할 경우(Windows, Linux 또는 USB 이더넷을 지원하는 macOS), 먼저 데이터 케이블을 연결하고 Android 네트워크 설정에서 USB 테더링을 켜세요. 무선으로 쓰려면 핫스팟을 켜거나 같은 Wi-Fi에 연결하세요.
3. **더보기 → VPN 공유**를 열고 **공유 켜기**를 누르세요. 앱에 로컬 **주소**, **포트**(보통 `8899`), `/proxy.pac` 링크가 표시돼요.
4. 컴퓨터에서 해당 `/proxy.pac` URL을 설정하거나 수동 HTTP/HTTPS **주소**와 **포트**(로그인과 비밀번호는 비워 두세요)를 입력하세요. Windows(설정 → 네트워크 및 인터넷 → 프록시), macOS(시스템 설정 → 네트워크 → 세부사항 → 프록시), Linux 네트워크 설정 또는 개별 프로그램에 입력할 수 있어요.
5. 컴퓨터에서 아무 사이트나 열고 Android 휴대전화에서 **예, 허용**을 누르세요.

프록시를 사용하는 앱만 TCP 트래픽을 휴대전화로 보내요. UDP를 사용하는 게임과 프록시를 무시하는 앱에서는 내 주소가 노출될 수 있어요. 다 쓰면 이전 프록시 설정으로 되돌리세요. 공유가 멈추면 VPN이 다시 연결된 뒤 휴대전화가 공유를 다시 시작하려 시도해요. 핫스팟 주소가 바뀌면 다시 허용해야 할 수 있어요.

## iPhone에서 쓸 수 있는 세 가지 방법

iOS [개인용 핫스팟](https://support.apple.com/en-us/111785)은 모바일 데이터를 직접 공유하며 타사 VPN 앱을 다른 기기로 전달하지 않아요. 대신 다음 세 가지 방법 중 하나를 사용하세요.

1. iPhone의 개인용 핫스팟은 인터넷용으로만 켜고, [컴퓨터에서 Proxy Workbench](connect.ko.md) 또는 [Android에서 Workbench VPN](phone-android.ko.md)을 실행하세요.
2. 같은 Wi-Fi에 연결된 [컴퓨터에서 Proxy Workbench](phone-iphone.ko.md)를 실행해 iPhone과 다른 기기로 VPN을 공유하세요(또는 [Linux 홈 게이트웨이](home-gateway.ko.md)를 사용하세요).
3. [공유기](home-router.ko.md)에 [내 서버](i-have-a-key.ko.md) 연결을 설정하고 각 기기에서 연결을 확인하세요.

## 작동하지 않을 때

- Android 휴대전화에서 허용을 묻지 않아요. **공유 켜기**를 누르기 전에 USB 테더링이나 핫스팟을 켜고, 기기끼리 차단하는 게스트 Wi-Fi 네트워크는 피하세요.
- 중지한 뒤 인터넷이 안 돼요. 두 번째 휴대전화나 컴퓨터에서 프록시를 다시 끔으로 설정하세요.
- 개인정보 보호 안내. 낯선 사람의 무료 서버를 통해 비밀번호를 입력하거나 은행 사이트를 열지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)).

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
