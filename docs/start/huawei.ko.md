---
layout: guide
lang: ko
title: "Huawei 휴대전화나 태블릿의 VPN"
description: "Huawei 기기가 EMUI/HarmonyOS 2~4인지 HarmonyOS NEXT (5+)인지 확인해 Workbench VPN을 설치하거나 프록시를 쓰세요."
entrance: open
order: 2.3
---

# Huawei 휴대전화나 태블릿의 VPN

[English](huawei.md)

Huawei 기기에서 Workbench VPN을 쓰고 싶은데 `.apk` 파일이 설치될지, 아니면 컴퓨터 프록시가 필요할지 확실하지 않나요?

## Android 호환성 확인

설정 → 휴대전화 정보를 확인하세요([Huawei 지원](https://consumer.huawei.com/en/support/), [Huawei Developers](https://developer.huawei.com/consumer/en/)):

| 시스템 버전 | Workbench VPN 실행 가능 여부 | 할 일 |
| --- | --- | --- |
| EMUI 10~14 | 기기가 Android 10 이상을 지원하면 가능 | 아래 단계에 따라 Workbench VPN 직접 설치 |
| Android 앱 지원이 있는 HarmonyOS 2~4 | 기기가 Android 10 이상을 지원하면 가능 | 아래 단계에 따라 Workbench VPN 직접 설치 |
| EMUI 9 이하(Android 9 이하) | 불가 | [컴퓨터](tv-console-router.ko.md#old-phone) 또는 [다른 휴대전화](share-from-phone.ko.md)의 Wi-Fi 프록시 사용 |
| HarmonyOS NEXT / HarmonyOS 5+ | 불가 | Android `.apk` 파일을 실행할 수 없어요. [컴퓨터](tv-console-router.ko.md), [다른 휴대전화](share-from-phone.ko.md) 또는 [공유기](home-router.ko.md)의 프록시 사용 |

## EMUI 10+ 또는 HarmonyOS 2~4 (Android)에 설치하기

1. [다운로드 페이지](https://proxyworkbench.com/download.ko.html#android)를 열고 `ARM64` `.apk` 파일을 내려받으세요.
2. 설정 → 보안(또는 보안 및 개인정보 보호) → 추가 설정 → 외부 출처 앱 설치를 열고 브라우저를 허용하세요.
3. 내려받은 `.apk`를 여세요. HarmonyOS App Guard에서 AppGallery 앱이 아니라고 경고하면 공식 페이지에서 받았고 SHA-256을 확인한 경우에만 계속하세요.
4. Workbench VPN을 열고 **시작하기**, **연결**을 차례로 누른 뒤 VPN 요청에 동의하세요.
5. 2단계의 외부 출처 허용 권한을 끄세요. 필요하면 설정 → 배터리 → 앱 실행에서 Workbench VPN을 찾아 자동 관리를 끄고 백그라운드에서 실행을 켜 두어 휴대전화가 VPN을 닫지 않게 하세요.

무료 서버는 모르는 사람들이 운영하며 방문하는 사이트를 볼 수 있어요. 이 서버에서는 은행 업무와 비밀번호 입력을 피하세요([얼마나 안전한가요?](is-it-safe.ko.md)).

## 작동하지 않을 때

- 파일이 열리지 않거나 호환되지 않는다고 나와요. 기기가 HarmonyOS NEXT (5+)이거나 EMUI 9 이하일 수 있어요. [컴퓨터](tv-console-router.ko.md)나 [Android 휴대전화](share-from-phone.ko.md)의 Wi-Fi 프록시, 또는 [내 서버를 쓰는 공유기](home-router.ko.md)를 사용하세요.
- 시스템에서 악성코드나 바이러스라고 경고해요. 즉시 중단하고 경고를 우회하지 마세요. 다운로드 페이지에서 파일의 SHA-256을 확인하세요.
- 화면이 꺼지면 VPN이 끊겨요. 5단계의 배터리 앱 실행 설정을 확인하세요.

잘 안 되나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
