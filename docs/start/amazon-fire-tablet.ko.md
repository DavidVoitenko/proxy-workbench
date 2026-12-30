---
layout: guide
lang: ko
title: "Amazon Fire 태블릿에서 VPN 사용하기"
description: "Fire 태블릿의 Fire OS 7 여부를 확인하고 Workbench VPN을 설치하거나 Wi-Fi 프록시를 사용하세요."
entrance: open
order: 3.7
---

# Amazon Fire 태블릿에서 VPN 사용하기

[English](amazon-fire-tablet.md)

Amazon Fire 태블릿에는 Google Play가 없고, 오래된 Fire OS 버전에서는 Workbench VPN(Android 앱)을 설치할 수 없어요.

## Fire OS 버전 확인하기

**Settings → Device Options → System Updates**를 열어 Fire OS 버전을 확인하세요([Amazon 태블릿 모델 목록](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices) 참고):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8)(Android 11, API 30 기반)은 Android 버전 요구 사항을 충족해요. 예를 들어 Fire 7(12세대, 2022), Fire HD 8(12세대, 2022 및 2024), Fire HD 10(13세대, 2023), Fire Max 11(13세대, 2023)이 있어요.
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7)(Android 9 기반)도 괜찮아요.
- Fire OS 6 (Android 7.1 기반) 이하: Workbench VPN은 Android 8 이상이 필요해서 설치되지 않아요. [휴대전화](share-from-phone.ko.md)나 [컴퓨터](tv-console-router.ko.md#old-phone)의 Wi-Fi 프록시 또는 [공유기](home-router.ko.md)를 사용하세요.

## Fire OS 7+에 Android 앱 설치하기

1. 태블릿에서 Silk Browser를 열고 [다운로드 페이지](https://proxyworkbench.com/download.ko.html#android)로 이동해 `ARM64` `.apk` 파일을 받으세요. 설치가 거부되면 `ARMv7`을 시도하세요.
2. **Settings → Security & Privacy → Apps from Unknown Sources** (또는 Install unknown apps)를 여세요.
3. Silk Browser(또는 `.apk`를 열 파일 앱)의 앱 설치를 허용하세요.
4. 내려받은 `.apk`를 열고 **설치**를 누르세요.
5. 2단계의 같은 설정으로 돌아가서 허용 권한을 다시 끄세요.
6. Workbench VPN을 열고 **시작하기**, **연결**을 차례로 누른 다음 VPN 요청을 승인하세요.

무료 서버는 낯선 사람이 운영하며 어떤 사이트를 방문하는지 볼 수 있어요. 무료 서버에서는 은행 이용과 비밀번호 입력을 피하세요([얼마나 안전한가요?](is-it-safe.ko.md)).

## 작동하지 않을 때

- **“패키지를 파싱하는 중 문제가 발생했습니다.”** 대부분 태블릿이 Fire OS 6 이하(Android 7.1 이하)이거나 파일이 끝까지 받아지지 않았을 때 나와요. 파일을 삭제하고 Fire OS 버전부터 확인하세요.
- 아키텍처가 맞지 않다는 오류. 같은 다운로드 페이지에서 `ARMv7` `.apk`를 시도하세요.
- 알 수 없는 개발자 경고. Amazon Appstore 밖에서 설치할 때는 정상적인 안내예요. 악성 코드나 바이러스 경고가 나오면 멈추고 보안 검사를 끄지 마세요.
- 다른 방법이 필요해요. [컴퓨터](tv-console-router.ko.md#old-phone)나 [Android 휴대전화](share-from-phone.ko.md)에서 Wi-Fi 프록시로 VPN을 공유하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
