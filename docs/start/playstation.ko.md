---
layout: guide
lang: ko
title: "PlayStation: VPN으로 PS5와 PS4 연결하기"
description: "PlayStation 네트워크 설정에 Android 휴대전화나 컴퓨터의 주소와 포트를 입력하세요."
entrance: open
order: 17
---

# PlayStation: VPN으로 PS5와 PS4 연결하기

[English](playstation.md)

PlayStation에는 VPN 앱을 설치할 수 없지만 프록시는 설정할 수 있어요([Sony 안내서](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). PlayStation은 IPv6 전용 네트워크를 지원하지 않아요.

**준비물:** PS5 또는 PS4, 그리고 같은 홈 네트워크(게스트 Wi-Fi 제외)에 연결된 Android 휴대전화 또는 컴퓨터.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

**필요한 버튼: VPN 공유** (Android)

## Android 휴대전화에서

1. 휴대전화에서 **Workbench VPN**을 서버를 통해 연결하세요(서버 없이 연결하면 공유할 수 없어요. [설치 안내서](phone-android.ko.md)).
2. **더보기 → VPN 공유**를 열고 **공유 켜기**를 누르세요. **주소**와 **포트**(보통 `8899`)가 표시돼요.
3. PlayStation을 같은 Wi-Fi, 휴대전화 핫스팟 또는 LAN 케이블로 같은 공유기에 연결하세요.
4. 프록시 입력 화면을 여세요.
   - PS5: 설정 → 네트워크 → 설정 → 인터넷 연결 설정. 내 네트워크를 선택하고 컨트롤러의 Options 버튼을 누른 뒤 고급 설정, 프록시 서버를 차례로 선택하세요.
   - PS4: 설정 → 네트워크 → 인터넷 연결 설정 → 사용자 지정(프록시 서버가 나올 때까지 IP, DHCP, DNS, MTU는 자동으로 두세요).
5. 프록시 서버를 사용으로 바꾸고 휴대전화나 컴퓨터에 나온 그대로 주소(**주소** 값)와 포트 번호(**포트** 값)를 입력하세요. 로그인 칸은 없어요. 완료를 선택하세요.
6. 인터넷 연결 테스트를 실행하세요. 휴대전화에서 **허용**을 누른 뒤 PlayStation에서 테스트를 다시 실행하세요.

**작동 확인 방법:** 테스트가 통과하고 **허용된 기기** 아래에 콘솔이 나타나며, 스토어가 VPN 국가 기준으로 열려요.

## 컴퓨터에서

1. 컴퓨터에서 Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (연결)를 누르세요.
2. **All ways and settings → Connect a phone, a TV, a console or a router** (모든 방법 및 설정 → 휴대전화, 텔레비전, 게임기 또는 공유기 연결)를 누른 다음 **TV and console** (TV 및 콘솔), **Console, or a TV with a proxy setting** (프록시 설정이 있는 콘솔 또는 TV), **Show the address and the port** (주소 및 포트 보기)를 차례로 누르세요. 해당 페이지에 **Address** (주소)와 **Port** (포트)가 표시돼요(보통 포트 `8888`, `8080`, `3128`). 비밀번호 없는 공용 Wi-Fi에서는 모르는 사람이 같은 네트워크를 쓰므로 앱이 먼저 확인해요.
3. PS5 또는 PS4의 같은 프록시 서버 메뉴에 이 주소와 포트를 입력하고 사용을 선택하세요.
4. PlayStation에서 인터넷 연결 테스트를 실행하세요. 컴퓨터에서 **Yes, allow** (허용)를 누른 뒤 콘솔에서 인터넷 연결 테스트를 다시 실행하세요.

**작동 확인 방법:** 컴퓨터의 콘솔 주소 옆에 **It works through this computer.** (이 컴퓨터를 통해 작동함)가 표시되고, PlayStation 테스트가 통과해요.

## VPN을 거치는 항목과 되돌리는 방법

- PlayStation Store, 동영상 앱, 게임 다운로드는 VPN을 거쳐요(TCP만 지원).
- 온라인 게임은 대부분 UDP를 쓰기 때문에 프록시를 거치지 않아요. 온라인 게임에는 공유기에 둔 [내 서버](i-have-a-key.ko.md)나 유선 Linux 컴퓨터와 내 서버를 이용한 [집 전체 VPN](home-gateway.ko.md)이 필요해요(무료 서버는 스토어, 동영상, 다운로드에 맞으며 친구와 하는 온라인 게임에는 맞지 않아요). [TV, 콘솔 또는 공유기](tv-console-router.ko.md)를 참고하세요.
- Android 휴대전화에서는 허용이 현재 세션 동안만 유지돼요. VPN이나 Wi-Fi가 끊기면 공유가 자동으로 꺼져요. 기기 옆의 **연결 끊기** 또는 **공유 끄기**를 눌러 끌 수 있어요.
- 컴퓨터에서는 다시 시작해도 같은 홈 네트워크의 허용 상태가 유지돼요(최대 8대 동시 연결). 기기 옆의 **Remove** (제거) 또는 **Turn off for all** (모두 끄기)로 끌 수 있어요.
- 공유를 끄거나 컴퓨터가 꺼져 있으면 PlayStation에서 인터넷이 되지 않아요. 같은 프록시 서버 메뉴를 열어 사용 안 함으로 되돌리세요.

## 작동하지 않을 때

- **휴대전화나 컴퓨터가 아무것도 묻지 않아요.** 콘솔이 게스트 Wi-Fi가 아닌 같은 홈 네트워크에 있어야 해요. 컴퓨터 방화벽이 물으면 들어오는 연결을 허용하세요.
- **잘 되다가 멈췄어요.** 공유기가 휴대전화나 컴퓨터에 새 주소를 주었거나 휴대전화 공유가 꺼졌을 수 있어요. 화면의 현재 주소와 포트를 다시 확인해 콘솔에 입력하세요.
- **스토어는 열리는데 온라인 게임은 안 돼요.** UDP 게임 트래픽은 프록시를 거치지 않아요. 온라인 게임에는 내 서버가 연결된 공유기가 필요해요.
- **공유를 끈 뒤 인터넷이 안 돼요.** PlayStation에서 프록시 서버를 사용 안 함으로 다시 바꾸세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
