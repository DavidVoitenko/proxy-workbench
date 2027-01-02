---
layout: guide
lang: ko
title: "Chromebook의 VPN: 프록시 또는 Android 앱"
description: "휴대전화나 컴퓨터의 프록시로 Chromebook을 연결하거나, 관리되지 않는 기기에서 Linux와 ADB로 Workbench VPN을 설치하세요."
entrance: open
order: 3.6
---

# Chromebook의 VPN: 프록시 또는 Android 앱

[English](chromebook.md)

Chromebook에서 VPN을 쓰고 싶지만, ChromeOS에서는 Android 휴대전화처럼 `.apk` 파일을 눌러 바로 설치할 수 없어요.

## 가장 간단한 방법: 휴대전화나 컴퓨터의 프록시

Linux나 개발자 옵션을 켤 필요가 없어요 ([ChromeOS Wi-Fi 설정](https://support.google.com/chromebook/answer/1047420)).

1. 같은 Wi-Fi(게스트 네트워크 제외)에서 [Android 휴대전화](share-from-phone.ko.md) 또는 [컴퓨터](tv-console-router.ko.md)의 공유를 시작하세요.
2. Chromebook 오른쪽 아래의 시간을 클릭하고 설정 → 네트워크 → Wi-Fi → 연결된 네트워크 이름을 여세요.
3. 프록시를 펼치고 수동 프록시 구성을 선택한 다음 모든 프로토콜에 동일한 프록시 사용을 켜세요(또는 `/proxy.pac` 링크가 제공되면 붙여 넣으세요).
4. Android 휴대전화나 컴퓨터에 표시된 **주소**와 **포트**를 입력하고, 로그인 이름과 비밀번호는 비워 두세요.
5. 사이트를 열고 Android 휴대전화나 컴퓨터에서 **예, 허용**을 누르세요.

사용이 끝나면 프록시를 다시 인터넷 직접 연결로 바꾸세요. 그렇지 않으면 Chromebook의 인터넷이 끊겨요. 프록시를 사용하는 앱만 프록시를 통해 통신해요.

## Linux와 ADB로 Android 앱 설치하기

[Android 앱](https://support.google.com/chromebook/answer/7021273)과 [Linux](https://support.google.com/chromebook/answer/9145439)를 지원하는 개인용(비관리) Chromebook에서는 [ADB 디버깅](https://chromeos.dev/en/android-environment/deploying-apps)으로 Workbench VPN을 설치할 수 있어요.

ADB를 켜기 전에 로컬 파일을 백업하세요. 나중에 끄려면 초기화(Powerwash)가 필요할 수 있어요.

1. 설정 → 개발자 → Linux 개발 환경으로 이동해 사용 설정을 선택하세요.
2. Linux 개발 환경 아래에서 Android 앱 개발을 열고 ADB 디버깅을 켜세요. Chromebook이 다시 시작돼요.
3. [다운로드 페이지](https://proxyworkbench.com/download.ko.html#android)에서 `.apk` 파일을 받으세요. Intel/AMD Chromebook은 `x86-64`, ARM Chromebook은 `ARM64`를 선택하세요. 파일은 Linux 파일 폴더에 저장하세요.
4. Linux 터미널에서 필요하면 `adb` 패키지를 설치하세요. `adb connect arc`를 실행해 안내 창을 확인한 다음 `adb install filename.apk`를 실행하세요.
5. 런처에서 Workbench VPN을 열고 **시작하기**와 **연결**을 누르세요.

학교나 회사 Chromebook에서는 프록시 변경과 ADB가 모두 차단된 경우가 많아요.

## 작동하지 않을 때

- ADB 옵션이 없거나 비활성화돼 있어요. 학교나 회사에서 관리하는 Chromebook은 로컬 ADB를 막아요. 가능하면 프록시 방법을 쓰거나 [내 서버가 있는 공유기](home-router.ko.md)를 이용하세요.
- 앱이 설치되지 않아요. 파일이 프로세서(`x86-64` 또는 `ARM64`)와 맞는지 확인하세요.
- 개인정보 안내. 낯선 사람이 운영하는 무료 서버에서는 비밀번호를 입력하거나 은행을 이용하지 마세요 ([안전한가요?](is-it-safe.ko.md)).

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
