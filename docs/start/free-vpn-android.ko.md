---
layout: guide
lang: ko
title: "가입 없는 안드로이드 무료 VPN"
description: "계정, 광고 없이 최소 권한만으로 Android 10 이상에 APK로 Workbench VPN을 직접 설치하세요."
entrance: open
order: 63
---

# 가입 없는 안드로이드 무료 VPN

[English](free-vpn-android.md)

**Workbench VPN**은 Android 10 이상 휴대전화와 태블릿용 무료 오픈 소스 앱(GPL-3.0)이에요. 계정을 요구하지 않고, 광고가 없으며, 컴퓨터 없이 탭 한 번으로 연결할 수 있어요.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ko.html">Proxy Workbench 다운로드</a></p>

## Android에 설치하고 연결하는 방법

1. 휴대전화에서 [다운로드 페이지](https://proxyworkbench.com/download.ko.html#android)를 열고 `.apk` 파일을 받으세요. 최신 휴대전화는 대부분 `ARM64`가 맞고, 오래된 기기나 일부 TV 박스는 `ARMv7`이 필요해요.
2. 파일을 여세요. Android가 물으면 브라우저의 앱 설치를 허용한 뒤 **설치**를 누르세요.
3. **Workbench VPN**을 실행하고 **시작하기**, **연결** 순서로 누르세요. 무료 서버 안내를 읽고 **알겠어요, 연결** 또는 **낯선 사람의 서버 제외**를 선택하세요.
4. Android VPN 요청을 확인하세요. **연결됨**이 표시되면 필요한 사이트나 앱을 여세요.
5. 이후 Android 설정에서 "알 수 없는 앱"을 검색해 브라우저의 설치 권한을 끄세요.

**국가**, **용도**(동영상, 통화, 게임, AI), **봉인** 및 **이중** 보호, **VPN 공유**가 포함된 전체 안내: [Android 휴대전화 안내서](phone-android.ko.md). 무료 서버는 낯선 사람 소유이므로 은행 업무나 비밀번호 입력에는 쓰지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)).

## Google Play가 아닌 APK로 제공하는 이유

이 앱은 스토어 계정이나 광고 없이 SHA-256 체크섬이 포함된 서명된 APK로 GitHub Releases에 공개돼요. 채팅방이 아닌 프로젝트 다운로드 페이지에서만 받으세요. Android가 미인증 앱에 개발자 인증을 요구하면 [USB 케이블로 설치](phone-android.ko.md#by-cable)할 수도 있어요.

## 필요한 Android 버전과 권한

Android 10 이상이 필요해요. VPN 권한, QR 코드를 스캔할 때만 쓰는 카메라 권한, 자체 업데이트 설치 권한만 요청해요. 연락처, 위치, 파일, 메시지는 절대 요청하지 않아요([권한 설명](android-permissions.ko.md)).

## 은행 앱을 VPN 밖으로 빼는 방법

**더보기 → VPN을 사용할 앱**을 열고 목록에서 은행 앱을 끄세요. 앱을 이름으로 검색하거나 Android Auto, SMS/RCS, Wi-Fi 통화를 VPN에서 제외할 수도 있어요.

## 작동하지 않을 때

- **Samsung이 설치를 차단해요.** 설치하는 동안 **설정 → 보안 및 개인정보 보호**에서 **자동 차단**을 껐다가 설치 후 다시 켜세요.
- **"패키지를 구문 분석하는 중 문제가 발생했습니다."** **설정 → 휴대전화 정보**를 확인하세요. Android 10 이상이 필요해요. 오래된 휴대전화는 컴퓨터에서 공유한 VPN을 쓸 수 있어요([자세히 보기](tv-console-router.ko.md)).
- **"앱이 호환되지 않습니다."** 다운로드 페이지의 `ARMv7` APK를 시도하세요(Chromebook이나 에뮬레이터는 `x86-64`).
- **다른 VPN이 실행 중이에요.** Android는 한 번에 하나의 VPN만 허용해요. 다른 앱의 연결을 먼저 끊으세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
