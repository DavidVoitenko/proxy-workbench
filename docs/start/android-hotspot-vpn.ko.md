---
layout: guide
lang: ko
title: "Android 핫스팟이 VPN을 공유하지 않아요"
description: "기본 Android 핫스팟이 VPN을 건너뛰는 이유와 Workbench VPN을 노트북, 태블릿, TV, 콘솔과 공유하는 방법."
entrance: open
order: 2.2
---

# Android 핫스팟이 VPN을 공유하지 않아요

[English](android-hotspot-vpn.md)

기본 Android는 핫스팟 트래픽을 이동통신사로 바로 보내고 모든 VPN 앱을 건너뛰어요([Android 핫스팟](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). 그래서 핫스팟에 연결된 기기에는 내 원래 주소가 보여요. 다른 기기도 VPN을 거치게 하려면 **Workbench VPN**에서 **VPN 공유**를 켜세요.

핫스팟이 켜져 있으면 **Workbench VPN** 기본 화면에 다음 문구가 표시돼요: **“인터넷을 공유 중이에요. 연결된 기기는 VPN을 거치지 않아요.”**

**필요한 버튼: VPN 공유** (Android)

## Android에서 VPN 공유하는 방법

1. 서버를 통해 **Workbench VPN**에 연결하세요. 서버 없는 모드에서는 공유할 수 없어요.
2. 휴대전화의 핫스팟을 켜거나 두 기기를 같은 Wi-Fi 네트워크에 연결하세요.
3. 메인 화면에서 **TV에 VPN 공유**를 누르거나 **더보기 → VPN 공유**를 열고 **공유 켜기**를 누르세요. QR 코드, **주소**, **포트**(보통 포트 `8899`)가 표시돼요.
4. 다른 기기를 같은 핫스팟이나 Wi-Fi에 연결하고 설정하세요:
   - **휴대전화 또는 태블릿:** 카메라로 QR 코드를 비추세요. 단계별 안내와 복사 버튼이 있는 설정 페이지가 열려요. iPhone과 iPad에서는 **설정 → Wi-Fi → i → 프록시 구성 → 자동**을 선택하고 해당 페이지의 `/proxy.pac` 주소를 입력하세요. **Workbench VPN**이 설치된 다른 Android 휴대전화에서는 **이 휴대전화로 연결**을 누르세요.
   - **컴퓨터, TV 또는 콘솔:** 네트워크 설정을 열고 수동 프록시를 선택한 다음 휴대전화에 표시된 **주소**와 **포트**를 입력하세요. 로그인과 비밀번호는 비워 두세요.
5. 다른 기기가 실제로 프록시를 통해 사이트를 열면 첫 번째 휴대전화에서 내 기기인지 물어요. **허용**을 누르세요.

설정 페이지나 `/proxy.pac`를 여는 것만으로는 승인 창이 뜨지 않아요. 허용한 기기는 이번 세션 동안만 승인된 상태로 유지돼요.

## VPN을 통과하는 항목

- 프록시 설정 사용(컴퓨터, iPhone, iPad, TV, 콘솔): 브라우저, 동영상, 다운로드가 휴대전화를 거쳐요(TCP만 지원). UDP를 쓰는 대부분의 온라인 게임과 프록시 설정을 무시하는 앱은 VPN을 거치지 않아요.
- **Workbench VPN이 있는 다른 Android 휴대전화:** 모든 앱이 첫 번째 휴대전화를 거쳐요. 현재 서버가 UDP를 지원하면 통화와 UDP 게임도 포함돼요.
- **Android TV 또는 TV 박스:** [TV에 Workbench VPN을 직접 설치](android-tv.ko.md)하는 것이 더 좋아요.

자세한 내용과 문제 해결: [TV, 콘솔 또는 공유기: Android 휴대전화에서](tv-console-router.ko.md#from-an-android-phone).

## 사용을 마칠 때

1. 한 기기만 끊으려면 옆의 **연결 끊기**를 누르고, 모든 기기 공유를 끝내려면 Android에서 **공유 끄기**를 누르세요. VPN이나 Wi-Fi가 끊기면 공유도 자동으로 멈춰요.
2. 다른 기기에서 수동 또는 자동 프록시를 다시 **끔**으로 바꾸세요. 그렇지 않으면 인터넷이 되지 않아요.

낯선 사람의 무료 서버에서는 은행을 열거나 비밀번호를 입력하지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)).

두 번째 휴대전화, USB 케이블로 연결한 컴퓨터, 휴대전화를 프록시로 쓰는 방법, iPhone에서의 세 가지 방법은 [휴대전화 VPN을 다른 휴대전화나 컴퓨터와 공유하기](share-from-phone.ko.md)를 확인하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
