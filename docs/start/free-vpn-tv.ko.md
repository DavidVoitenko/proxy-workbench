---
layout: guide
lang: ko
title: "스마트 TV 및 TV 박스 무료 VPN"
description: "Android TV, Google TV, Fire TV(Fire OS 8+)에 Workbench VPN을 직접 설치하세요. Samsung, LG, Apple TV의 현실적인 대안도 안내해요."
entrance: open
order: 65
---

# 스마트 TV 및 TV 박스 무료 VPN

[English](free-vpn-tv.md)

Android TV, Google TV(Android 10+), Fire TV(Fire OS 8+)에서는 계정 없이 **Workbench VPN**을 TV에 직접 무료로 설치할 수 있어요. Samsung(Tizen), LG(webOS), Apple TV(tvOS), Roku에는 앱을 설치할 수 없으니 아래의 HDMI 미러링, 라우터 또는 다른 방법을 쓰세요.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ko.html">Proxy Workbench 다운로드</a></p>

## Android TV, Google TV, Fire TV에 설치하는 방법

1. TV의 **설정 → 정보**에서 시스템을 확인하세요([브랜드 안내서](tv-brands.ko.md)). Android 10 이상 또는 Fire OS 8 이상이 필요해요([Fire TV 안내서](fire-tv.ko.md)).
2. [다운로드 페이지](https://proxyworkbench.com/download.ko.html)에서 TV 브라우저나 Downloader로 받거나, USB 메모리, 또는 Android 휴대전화의 **Wi-Fi로 공유**를 이용해 APK(`android-arm64.apk`, 거부되면 `android-armv7.apk`)를 TV에 옮기세요([자세히 보기](android-tv.ko.md)).
3. 개발자 옵션을 열고(빌드/기기 이름에서 OK를 7번 누름) 브라우저, Downloader 또는 파일 관리자의 알 수 없는 앱 설치를 허용하세요.
4. **Workbench VPN**을 설치해 여세요. 포커스가 **연결**에 있으니 **OK**를 누르고 **알겠어요, 연결** 또는 **낯선 사람의 서버 제외**를 고른 뒤 Android VPN 요청을 확인하세요.
5. 이후 알 수 없는 앱 권한을 끄세요. 재부팅 후에도 항상 VPN을 켜고 싶다면 **더보기 → 자동으로 켜기**를 사용하세요.

무료 서버는 낯선 사람이 운영하며 영상 시청 중 끊길 수 있어요. 민감한 계정에 로그인하지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)). 매일 안정적으로 보려면 [내 서버](own-server.ko.md)가 더 좋아요.

## Samsung, LG, Apple TV에 앱을 설치할 수 있나요?

아니요. 일반 Samsung(Tizen), LG(webOS), Apple TV(tvOS), Roku, VIDAA, Titan OS 모델은 Android APK를 실행할 수 없어요. 컴퓨터에서 HDMI 케이블이나 전체 화면 미러링을 쓰거나, [내 서버](tv-console-router.ko.md)가 연결된 라우터, Linux [홈 게이트웨이](home-gateway.ko.md), 또는 tvOS 17+의 무료 App Store VPN을 사용하세요([Samsung 및 LG](tv-samsung-lg.ko.md), [Apple TV](apple-tv.ko.md)).

## 내 TV 박스에 맞는 APK 파일은?

먼저 `android-arm64.apk`를 시도하세요. TV나 박스가 호환되지 않는다고 거부하면 같은 [다운로드 페이지](https://proxyworkbench.com/download.ko.html#android)에서 `android-armv7.apk`를 설치하세요.

## 휴대전화 동영상 앱에서 전송하면 휴대전화 VPN을 쓰나요?

보통 아니에요. 동영상 플레이어의 전송(Cast)이나 AirPlay 버튼은 TV에 영상을 직접 불러오도록 지시해서 휴대전화 VPN을 우회해요. 대신 전체 화면을 미러링하거나 컴퓨터를 HDMI로 연결하세요(일부 유료 서비스는 미러링을 막아요).

## 작동하지 않을 때

- **APK가 설치되지 않아요.** Android 10 이상인지 확인하고 `android-armv7.apk`를 시도하세요.
- **Android VPN 요청 창이 안 떠요.** 일부 TV 박스는 시스템 VPN 창을 제거해 뒀어요. HDMI 케이블이나 라우터를 사용하세요.
- **수동 프록시 공유를 끈 뒤 TV 인터넷이 끊겼어요.** TV 네트워크 설정에서 수동 프록시를 끄세요.
- **무료 서버에서 영상이 버퍼링되거나 멈춰요.** 다른 국가로 바꾸거나 [내 서버](own-server.ko.md)를 사용하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
