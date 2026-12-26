---
layout: guide
lang: ko
title: "Telegram 다시 연결하기"
description: "앱이 실행되는 동안 서버와 계정 없이 Telegram 메시지를 켜세요."
entrance: open
order: 7
---

# Telegram 다시 연결하기

[English](telegram.md)

컴퓨터에서는 서버가 필요 없어요. 앱이 `127.0.0.1`에서 로컬 웹 프록시(MTProto/SOCKS5)를 시작해 다른 사람의 서버 없이 TLS WebSocket으로 공식 웹 진입점(`web.telegram.org`, [Telegram MTProto 전송 방식](https://core.telegram.org/mtproto/mtproto-transports))에 연결해요. 서버 없는 우회가 켜져 있으면 웹 진입점을 그 경로로 보내고, VPN이 연결된 상태에서 웹 주소가 실패하면 실행 중인 VPN으로 전환해요. 인터넷 제공업체는 해당 주소를 볼 수 있어요. 메시지는 평소처럼 Telegram이 직접 암호화해요. 이 방법은 메시지용이에요. 통화는 [버튼 하나로 연결](connect.ko.md)하고 [**Entire computer** (전체 컴퓨터)](whole-computer.ko.md)를 켜세요. 확인된 SOCKS5 프록시가 필요하다면 [작동하는 무료 Telegram 프록시](free-telegram-proxy.ko.md)를 확인하세요.

**필요한 버튼: Turn on for Telegram (Telegram용으로 켜기)**

## 컴퓨터에서

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Free ways: without a server, Telegram** (무료 방법: 서버 없이, Telegram), **Telegram** 순서로 누르세요.
3. **Turn on for Telegram** (Telegram용으로 켜기)을 누르세요. 버튼이 **Open in Telegram** (Telegram에서 열기)으로 바뀌면 다시 누르세요.
4. Telegram에 `127.0.0.1` 주소의 프록시 서버 창이 나타나요. 내 컴퓨터 자신을 가리키는 주소예요. **프록시 연결**을 누르세요.
5. 몇 초 뒤에 대화가 업데이트되기 시작해요.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram이 켜지고 Open in Telegram 버튼이 보이는 화면" width="440">

**알아둘 점.** Proxy Workbench는 Telegram 계정의 인증 코드나 비밀번호를 절대 묻지 않아요.

Telegram을 쓰는 동안 앱을 계속 켜 두세요. 브라우저의 앱 페이지는 닫아도 돼요. 앱을 종료하기 전까지 계속 작동해요(Mac에서는 시계 옆 메뉴에서, Windows에서는 시작 메뉴의 **Quit Proxy Workbench**로 종료). 앱을 다시 실행할 때마다 여기에서 한 번 더 켜 주세요. 이 방법은 이 컴퓨터의 Telegram에만 적용돼요.

## Android 휴대전화에서

1. [Workbench VPN](phone-android.ko.md)을 열고 **연결**을 누르세요.
2. **연결됨**이 표시될 때까지 기다리고 아래 줄을 확인하세요. 국가 이름이 나오나요? 그렇다면 Telegram이 서버를 통해 연결돼요. Telegram을 여세요.
3. **서버 없음**이라고 나오나요? 다른 사이트는 열려도 Telegram은 막힐 수 있어요. **국가**를 눌러 국가를 선택하고 다시 연결하세요. 그러면 앱이 서버만 사용해요.

iPhone에서는 [이 세 가지 방법](phone-iphone.ko.md) 중 하나를 사용하세요.

## 더 이상 필요 없을 때

Telegram에서 **설정 → 고급 → 연결 유형**을 열고 **프록시 비활성화**를 선택하세요. 이 단계를 잊고 Proxy Workbench를 삭제하면 Telegram이 계속 프록시를 찾다가 연결되지 않아요.

## 작동하지 않을 때

- **Telegram이 계속 연결 중이에요.** 앱에서 **Turn off** (끄기)를 누른 다음 **Turn on for Telegram** (Telegram용으로 켜기)과 **Open in Telegram** (Telegram에서 열기)을 다시 누르세요.
- **앱을 닫거나 컴퓨터를 다시 시작한 뒤 Telegram이 멈췄어요.** 앱을 실행해 같은 메뉴를 열고 **Turn on for Telegram** (Telegram용으로 켜기)을 다시 누르세요. Telegram이 자동으로 다시 연결돼요. 또는 위 설명대로 프록시를 끄세요.
- **아무것도 통하지 않아요.** 네트워크가 Telegram 웹사이트까지 차단하고 있을 수 있어요. 그러면 [버튼 하나로 연결](connect.ko.md)하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
