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

**iPhone / iPad**. sing-box에서 선택한 프로필과 VPN 스위치를 확인하세요. 단축어가 작동하지 않으면 여기서 VPN을 켜세요. 서버 목록을 업데이트하고 다른 국가를 선택해 다시 확인하세요. [설정을 바꾸는 방법](iphone-auto-switch.ko.md) · [앱과 App Store 없이 사용하기](iphone-built-in-vpn.ko.md)

컴퓨터에서는 왼쪽에서 **Internet** (인터넷)을 선택하고 큰 글씨로 표시된 줄을 확인하세요. 현재 상황이 적혀 있어요. Android 휴대전화에서는 [모두 괜찮나요](#모두-괜찮나요)부터 확인하세요. 왼쪽에 **Internet** (인터넷)이 없나요? [다운로드 페이지](https://proxyworkbench.com/download.ko.html)에서 4.0.0 이상 버전을 받으세요.

컴퓨터 프로그램은 아직 한국어를 지원하지 않아 영어로 표시됩니다. 이 안내서의 이름은 프로그램에서 다음과 같이 보입니다. 큰 문구: **Not connected** (연결 안 됨), **Looking for a server** (서버 찾는 중), **You are connected** (연결됨), **On, without a server** (켜짐, 서버 없음), **Weak connection** (연결이 약함), **Not yet** (아직 연결되지 않음), **No internet** (인터넷 없음). 버튼과 다른 단어: **Internet** (인터넷), **Try again** (다시 시도), **All ways and settings** (모든 방법 및 설정), **Find out why a site does not open** (사이트가 열리지 않는 이유 확인), **For experienced people** (고급 사용자용), **My servers** (내 서버), **Check all** (모두 확인), **Does not work** (작동하지 않음), **Connect** (연결), **Disconnect** (연결 끊기), **Details** (세부 정보), **Restore the settings** (설정 복원), **How it works** (작동 방식), **It did not work? Write to us** (작동하지 않나요? 문의하기).

**눌러야 할 버튼: 다시 시도**

## 표시된 문구별 해결 방법

| 표시되는 문구 | 할 일 |
| --- | --- |
| **Not connected** (연결 안 됨) | 큰 원형 버튼을 누르세요. |
| **Looking for a server** (서버 찾는 중) 상태가 3분 넘게 계속됨 | 버튼을 눌러 중지한 다음 다시 누르세요. |
| **You are connected** (연결됨) 또는 **On, without a server** (켜짐, 서버 없음)으로 표시되지만 사이트가 열리지 않음 | 페이지를 새로고침하세요. 그래도 열리지 않나요? **All ways and settings** (모든 방법 및 설정)을 누른 다음 **Find out why a site does not open** (사이트가 열리지 않는 이유 확인)을 누르고 [사이트 주소를 입력하세요](site-does-not-open.ko.md). |
| **Weak connection** (연결이 약함) | 1분 기다리세요. 앱이 다른 서버를 찾고 있어요. |
| **Not yet** (아직 연결되지 않음) | **Try again** (다시 시도)를 누른 다음 다른 Wi-Fi나 휴대전화 핫스팟을 사용해 보세요. |
| **No internet** (인터넷 없음) | Wi-Fi나 케이블을 확인하세요. 인터넷이 전혀 연결되지 않으면 앱으로 해결할 수 없어요. |

## 직접 추가한 프록시가 응답하지 않음

1. **All ways and settings** (모든 방법 및 설정)을 누른 다음 **For experienced people** (고급 사용자용)과 **My servers** (내 서버)를 누르세요.
2. **Check all** (모두 확인)을 누르세요. 작동하는 프록시나 서버에는 **84 ms**처럼 숫자가 표시돼요.
3. 모두 **Does not work** (작동하지 않음)로 표시되나요? 판매자에게 다른 프록시를 요청하세요. 또는 프록시를 삭제하고 **Internet** (인터넷)으로 돌아가 **Connect** (연결)를 누르세요. 앱이 무료 서버를 찾아요.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: 응답 시간과 작동하지 않음 표시가 나온 확인 후 서버 목록 -->

## 인터넷이 완전히 끊김

지금 이 부분을 사진으로 찍어 두세요. 인터넷이 끊기면 이 페이지를 다시 열 수 없어요.

1. Proxy Workbench를 실행하고 **Internet** (인터넷)을 선택하세요. 컴퓨터의 네트워크 설정이 복원되지 않았다는 메시지가 있나요? **Details** (세부 정보)를 누른 다음 **Restore the settings** (설정 복원)을 누르세요. 큰 버튼에 **Disconnect** (연결 끊기)라고 표시되면 누르세요.
2. 앱이 실행되지 않나요? 프록시를 직접 끄세요.
   - **Windows:** **설정 → 네트워크 및 인터넷 → 프록시**를 열고 **수동 프록시 설정**을 찾으세요. Windows 11에서는 **프록시 서버 사용** 옆의 버튼을 누르고 스위치를 끈 다음 **저장**을 누르세요. Windows 10에서는 **프록시 서버 사용**을 끄세요.
   - **macOS:** **시스템 설정 → 네트워크**를 열고 연결을 선택한 다음 **세부 정보 → 프록시**를 여세요. <strong>웹 프록시(HTTP)</strong>와 <strong>보안 웹 프록시(HTTPS)</strong>를 끄고 **확인**을 누르세요.

## 모두 괜찮나요

휴대전화 앱에서 **더보기**를 열고 **도움말**을 누른 다음 첫 번째 항목인 **모두 괜찮나요**를 누르세요. 연결에 실패하면 **다른 방법** 아래에도 같은 항목이 표시돼요.

1. **확인**을 누르세요.
2. 몇 초 기다리세요. 앱이 인터넷, 휴대전화 설정, 서버 목록, VPN을 확인하고 무엇을 먼저 고쳐야 하는지 알려 줘요.
3. 각 항목에 상태가 표시되고, 앱에서 도울 수 있는 경우 버튼 하나가 나타나요. 맨 아래에는 먼저 할 일을 한 줄로 안내해요.
4. 프로젝트에 내용을 보내려면 **보고서 복사**를 누르세요. 보고서에는 주소, 네트워크 이름, 사이트, 앱 이름이 들어 있지 않아요.

주소를 숨기거나 이중 보호를 사용 중이면 동의하지 않는 한 직접 네트워크 확인을 건너뛰어요.

## 다른 사람에게 물어보기

1. 컴퓨터에서는 오류 카드, 연결 확인 화면 또는 **How it works** (작동 방식)에서 **It did not work? Write to us** (작동하지 않나요? 문의하기)를 누르세요. Android 휴대전화에서는 **아직 연결하지 못했어요** 카드나 **더보기**에서 **안 되나요? 문의하기**를 누르세요.
2. 무엇을 열려 했고 어떤 일이 있었는지 적으세요. 비밀번호, 키, 개인 주소는 빼세요. 메모 아래에 준비된 텍스트를 읽어 보세요.
3. **복사 후 Telegram 열기** (GitHub 계정 필요 없음) 또는 **복사 후 GitHub 열기**를 선택한 다음 채팅이나 새 토론에 텍스트를 붙여넣으세요. 지금 둘 다 차단돼 있으면 **복사만**을 선택하고 나중에 보내세요. 앱이 자동으로 아무것도 보내지 않아요.

## 그래도 해결되지 않음

- **시스템에서 앱을 열 수 없음.** [안전하게 여는 방법](../program/download-warnings.md#if-your-system-warns-about-a-download)을 확인하세요.
- **연결됐지만 아무것도 열리지 않음.** [다섯 가지 원인을 순서대로 확인](connected-but-nothing-opens.ko.md).
- **다른 VPN이 방해함.** [끄거나 삭제하기](turn-off-vpn.ko.md).
- **VPN 요금이 청구됐나요?** [해지 방법](cancel-vpn-subscription.ko.md).
- **프록시가 너무 적음.** [작동하는 무료 프록시 찾기](find-free-proxies.ko.md)를 확인하세요.
- **휴대전화 앱이 작동하지 않음.** [Android](phone-android.ko.md#작동하지-않을-때) 또는 [iPhone](phone-iphone.ko.md#작동하지-않을-때)을 확인하세요.

여전히 문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
