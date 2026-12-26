---
layout: guide
lang: ko
title: "Nintendo Switch와 Switch 2를 VPN으로 연결하기"
description: "Switch 네트워크 설정에 Android 휴대전화나 컴퓨터의 주소와 포트를 입력하세요."
entrance: open
order: 18
---

# Nintendo Switch와 Switch 2를 VPN으로 연결하기

[English](nintendo-switch.md)

Nintendo Switch나 Switch 2에는 VPN 앱을 설치할 수 없지만 네트워크 설정에 수동 프록시 항목이 있어요. 프록시는 콘솔의 웹 트래픽을 VPN으로 보내 주는 휴대전화나 컴퓨터 주소예요.

**준비물:** Nintendo Switch 또는 Switch 2, 그리고 같은 집 Wi-Fi나 휴대전화 핫스팟에 연결된(또는 같은 라우터에 유선 연결된) Android 휴대전화나 컴퓨터. 게스트 Wi-Fi는 기기를 분리하므로 작동하지 않아요.

**필요한 버튼: VPN 공유** (Android)

## Android 휴대전화에서

1. 휴대전화의 **Workbench VPN**을 서버로 연결하세요. 서버 없이 우회하는 모드에서는 공유할 수 없어요. 앱 설치 방법: [Android](phone-android.ko.md).
2. 기본 화면에서 **TV에 VPN 공유**(또는 **더보기 → VPN 공유**)를 누르고 **공유 켜기**를 누르세요. 이 페이지를 열어 두세요. 단계 바로 아래에 **주소**와 **포트**가 표시돼요(포트는 보통 `8899`).
3. Switch나 Switch 2를 같은 Wi-Fi, 휴대전화 핫스팟, 또는 LAN 케이블로 같은 라우터에 연결하세요.
4. 프록시 설정을 여세요([Nintendo 안내](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): HOME 메뉴 → 설정 → 인터넷 → 인터넷 설정. Wi-Fi는 등록한 네트워크에서 내 네트워크를 고르고, Switch 2에서 독(dock)으로 LAN을 쓸 때는 저장된 네트워크에서 유선 연결을 고르세요. 설정 변경 → 프록시 설정 → 켜기를 선택하세요.
5. 서버에 휴대전화 주소를, 포트에 포트를 입력하세요. 자동 인증은 끄기로 두세요(로그인과 비밀번호는 비워 두세요). 저장을 고른 뒤 **OK**를 누르세요.
6. 네트워크에 연결하거나 접속 테스트를 실행하세요. 휴대전화가 내 기기인지 물으면 **허용**을 누르세요. 콘솔에서 접속 테스트를 다시 실행하세요.

**작동 확인 방법:** 접속 테스트가 성공하고 휴대전화의 **허용된 기기** 아래에 콘솔 주소가 보이며, Nintendo eShop이나 동영상이 VPN 국가로 열려요.

## 컴퓨터에서

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 여기서는 프로그램 버튼 이름을 영어로 쓰고 뜻을 괄호 안에 적었습니다.

1. 컴퓨터에서 Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (연결)를 누르세요.
2. **All ways and settings → Connect a phone, a TV, a console or a router** (모든 방법 및 설정 → 휴대전화, TV, 콘솔 또는 라우터 연결)를 누른 다음 **TV and console** (TV와 콘솔), **Console, or a TV with a proxy setting** (콘솔 또는 프록시 설정이 있는 TV), **Show the address and the port** (주소와 포트 보기)를 차례로 누르세요. 그 페이지에 **Address** (주소)와 **Port** (포트)가 표시돼요(보통 포트 `8888`, `8080` 또는 `3128`). 비밀번호 없는 공용 Wi-Fi에서는 모르는 사람이 같은 네트워크를 쓰므로 앱이 먼저 물어요.
3. Switch나 Switch 2의 프록시 설정에 그 주소와 포트를 입력하고 자동 인증은 끄기로 둔 채 저장과 **OK**를 차례로 선택하세요.
4. 콘솔에서 접속 테스트를 실행하세요. 컴퓨터에서 **Yes, allow** (예, 허용)를 누른 뒤 접속 테스트를 다시 하세요.

**작동 확인 방법:** 컴퓨터의 콘솔 주소 옆에 **It works through this computer.** (이 컴퓨터를 통해 작동 중)가 표시되고 접속 테스트가 통과돼요.

## 전달되는 항목과 원래대로 돌리는 방법

- Nintendo eShop, 업데이트, 다운로드, 동영상은 VPN을 거쳐요(TCP만 해당).
- 온라인 게임은 주로 UDP를 쓰므로 프록시를 비껴가요. 온라인 게임에는 [내 서버](i-have-a-key.ko.md)가 있는 라우터가 필요해요. [TV, 콘솔 또는 라우터 연결](tv-console-router.ko.md)을 보세요.
- Android 휴대전화에서는 허용이 이번 세션 동안만 유지돼요. VPN이나 Wi-Fi가 끊기면 공유가 자동으로 멈춰요. 끝내려면 기기 옆의 **연결 끊기**나 **공유 끄기**를 누르세요.
- 컴퓨터에서는 같은 집 네트워크에서 다시 시작한 뒤에도 접근이 저장돼요(한 번에 최대 8대). 끝내려면 기기 옆의 **Remove** (삭제)나 **Turn off for all** (모두 끄기)을 누르세요.
- 공유가 멈추거나 컴퓨터가 꺼지면 콘솔 인터넷이 되지 않아요. 프록시 설정을 다시 끄기로 돌리고 저장하세요.

## 작동하지 않을 때

- **휴대전화나 컴퓨터가 묻지 않아요.** 콘솔이 게스트 Wi-Fi가 아닌 같은 집 네트워크에 있어야 해요. 컴퓨터 방화벽이 물으면 들어오는 연결을 허용하세요.
- **되다가 멈췄어요.** 라우터가 휴대전화나 컴퓨터에 새 주소를 줬거나 휴대전화 공유가 멈췄을 수 있어요. 화면을 다시 보고 현재 주소와 포트를 입력하세요.
- **eShop은 열리는데 온라인 게임이 안 돼요.** UDP 게임 트래픽은 프록시를 비껴가요. 온라인 게임에는 내 서버가 있는 라우터가 필요해요.
- **공유를 끈 뒤 인터넷이 안 돼요.** Switch나 Switch 2에서 프록시 설정을 다시 끄기로 돌리고 저장하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
