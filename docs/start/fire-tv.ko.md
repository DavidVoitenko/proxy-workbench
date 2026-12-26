---
layout: guide
lang: ko
title: "Fire TV Stick: VPN 앱 설치"
description: "Fire OS 8 이상의 Fire TV에 Workbench VPN을 설치하고, 리모컨으로 쓰고, 삭제하는 방법을 안내해요."
entrance: open
order: 20.6
---

# Fire TV Stick: VPN 앱 설치

[English](fire-tv.md)

**필요한 버튼: 연결**

## 내 Fire TV에 맞는지 확인

설정 → 내 Fire TV (또는 Device & Software) → 정보를 열고 시스템 버전을 확인하세요.

- **Fire OS 8 이상:** 앱을 설치할 수 있어요. [Amazon 목록](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) 기준 Fire TV Stick 4K (2023), 4K Max (2023), 4K Plus (2025) 등이 해당해요.
- **Fire OS 7 이하:** 앱에 Android 10이 필요하고 [Fire OS 7은 Android 9](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html)이기 때문에 설치되지 않아요. 3세대 Stick, Stick Lite, 첫 번째 4K Max가 여기에 포함돼요.
- **Vega OS:** Android 파일은 설치되지 않아요. 예를 들어 4K Select와 2026년형 스틱이 해당하며, [목록](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html)에서 확인하세요.

맞지 않는다면 컴퓨터의 HDMI 케이블이나 [내 서버가 있는 라우터](tv-console-router.ko.md#for-experienced-people-a-router)를 사용하세요.

## Android 앱 설치하기

1. 설정 → 내 Fire TV → 정보를 열고 기기 이름을 선택한 뒤 가운데 버튼을 7번 누르세요. 개발자 옵션이 나타나요.
2. Amazon Appstore에서 Downloader처럼 주소로 파일을 내려받는 앱을 설치하세요.
3. 개발자 옵션에서 해당 앱에 대해 [알 수 없는 출처의 앱 허용](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html)(또는 Install unknown apps)을 켜세요.
4. 그 앱에서 [다운로드 페이지](https://proxyworkbench.com/download.ko.html)를 열고 `android-armv7.apk` 파일을 받으세요([어떤 파일인지 보기](../phone/personal-vpn-android.md#which-file-to-take)). Fire TV가 거부하면 `android-arm64.apk`를 받으세요.
5. 파일을 설치하고 **Workbench VPN**을 연 뒤 3단계에서 켠 권한을 다시 끄세요.
6. **연결**을 누르고 **알겠어요, 연결**(낯선 사람의 서버 포함) 또는 **낯선 사람의 서버 제외**를 선택한 다음 VPN 요청에 동의하세요.

낯선 사람의 서버를 쓸 때는 비밀번호를 입력하거나 은행을 열지 마세요.

## Android 앱에서 리모컨 쓰기

- 방향키로 밝은 테두리를 옮기고 가운데 버튼으로 누르며, 뒤로 가기 버튼으로 이전 화면으로 돌아가요.
- 마지막 줄 아래로 내리면 **홈**, **국가**, **더보기**로 갈 수 있어요.
- TV에는 카메라가 없어서 내 서버의 QR 코드는 스캔할 수 없어요.
- Android가 권한 창을 표시하지 않았다고 나오면 VPN을 시작할 수 없어요. 항상 켜짐으로 설정된 다른 VPN을 끄세요. 그래도 안 되면 케이블이나 라우터를 사용하세요.

## 앱 삭제하기

**연결 끊기**를 누른 다음 Fire TV에서 설정 → 애플리케이션 → 설치된 애플리케이션 관리 → Workbench VPN → [제거](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48)를 선택하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
