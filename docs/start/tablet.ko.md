---
layout: guide
lang: ko
title: "태블릿용 VPN: Android와 iPad"
description: "Android 태블릿(Android 10 이상)에 Workbench VPN을 설치하거나, iPad에서 공개 목록을 쓰는 무료 App Store 앱을 이용하세요."
entrance: open
order: 3.5
---

# 태블릿용 VPN: Android와 iPad

[English](tablet.md)

네, 태블릿에서도 작동해요. Android 태블릿(Android 10 이상)은 무료 **Workbench VPN** 앱을 직접 실행할 수 있어요. iPad(iPadOS 15 이상)는 공개 서버 목록을 쓰는 무료 App Store 앱이나 컴퓨터, Android 휴대전화를 통해 연결할 수 있어요.

**필요한 버튼: 연결**

## Android 태블릿에서

Android 10 이상이 필요하며 계정은 필요 없어요.

1. 태블릿에서 [다운로드 페이지](https://proxyworkbench.com/download.ko.html#android)를 열고 Android 파일(`.apk`)을 누르세요. 먼저 `ARM64`를 받고, 태블릿에서 설치가 안 되면 `ARMv7`(Chromebook이나 에뮬레이터는 `x86-64`)을 쓰세요.
2. 내려받은 파일을 여세요. 브라우저의 앱 설치 권한을 허용하라고 물으면 허용한 다음 **설치**를 누르세요.
3. **Workbench VPN**을 열고 **시작하기**, **연결**을 차례로 누르세요.
4. 낯선 사람의 무료 서버를 포함하려면 **알겠어요, 연결**을, 제외하려면 **낯선 사람의 서버 제외**를 선택하세요.
5. Android VPN 권한 요청을 확인하세요([Google](https://support.google.com/android/answer/9089766)).
6. **연결됨**이 표시될 때까지 기다린 다음 Android 설정에서 브라우저의 알 수 없는 앱 설치 권한을 끄세요.

Android 설치 오류(Samsung **Auto Blocker** 포함), USB 설치, 추가 옵션은 [Android 휴대전화에서 차단된 사이트 열기](phone-android.ko.md#does-not-install)를 참고하세요.

## iPad에서

자체 앱은 App Store에 없어요. 대신 이 프로젝트 외부에서 만든 무료 앱을 설치하고 3시간마다 확인하는 공개 서버 목록을 추가하세요.

1. [App Store](https://apps.apple.com/app/id6596777532)에서 **Hiddify Proxy & VPN**(개발자: Holistic Resilience, iPadOS 15.5 이상)을 설치하세요. 현재 지역에 없다면 [App Store](https://apps.apple.com/app/id6472431552)에서 **Karing**(개발자: Supernova Nebula LLC, iPadOS 15.0 이상)을 설치하세요.
2. iPad에서 [서버 페이지](https://proxyworkbench.com/servers.ko.html)를 열고 **국가**까지 스크롤하세요.
3. Hiddify에서는 현재 국가 외의 국가 행에서 **Hiddify**를 누르고 **프로필을 추가할까요?** → **확인**을 누른 다음 **탭하여 연결**을 누르세요. Karing에서는 **링크 복사**를 누르고 [iPhone 및 iPad 안내](iphone-without-computer.ko.md#app-store에-hiddify가-없는-경우)에 따라 가져오세요.
4. iPadOS에서 VPN 구성을 요청하면 허용하고([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) **연결됨**이 표시될 때까지 기다리세요.

[컴퓨터](phone-iphone.ko.md)나 [Android 휴대전화](android-hotspot-vpn.ko.md)를 통해 iPad를 연결할 수도 있어요.

## 알아둘 점

- 무료 서버는 낯선 사람이 운영하며 운영자는 내가 여는 사이트를 볼 수 있어요. 사이트와 동영상에는 괜찮지만 비밀번호, 은행, 문서에는 쓰지 마세요. [얼마나 안전한가요?](is-it-safe.ko.md)를 참고하세요.
- Android 기기 간에 내 서버를 옮기려면 **더보기 → 다른 휴대전화로 이전**을 사용하세요(태블릿에서도 작동해요).
- 무료 서버는 생겼다가 사라져요. 매일 안정적으로 쓰려면 [내 서버](i-have-a-key.ko.md)나 [내 프록시](own-proxy.ko.md)를 추가하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
