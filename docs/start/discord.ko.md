---
layout: guide
lang: ko
title: "Discord: 음성 및 화면 공유"
description: "UDP를 지원하는 VPN으로 Discord 음성 오류를 해결하고 Discord만 VPN을 거치게 설정하세요."
entrance: open
order: 33
---

# Discord: 음성 및 화면 공유

[English](discord.md)

Discord 채팅이 열리지 않거나, 음성이 RTC Connecting 또는 No Route에서 멈추거나, 화면 공유가 실패할 때 사용하세요.

[Discord 음성 연결 오류 안내](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors)에 따르면 Discord 음성은 UDP가 필요하며 UDP를 지원하는 VPN에서만 작동해요. 브라우저 전용 프록시는 Discord의 음성 트래픽을 전달하지 못해요.

## Discord만 VPN을 거치게 하기 (Windows와 Linux)

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 **Internet** (인터넷)을 선택하세요. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Choose which sites go through the connection** (연결을 거칠 사이트 선택)을 누르세요.
2. 다른 프로그램이 실제 주소를 사용해도 괜찮을 때만 계속하세요. **Programs** (프로그램) 아래에서 **Only these programs through the VPN** (이 프로그램만 VPN 사용)을 선택하고 **Choose a program** (프로그램 선택)을 눌러 Discord를 고르세요(업데이트로 버전 폴더 안에 들어 있다면 그 안의 Discord 실행 파일을 고르세요).
3. 앱이 프로그램별로 경로를 나누고 UDP를 전달할 수 있도록 **Whole computer, every program (VPN)** (전체 컴퓨터, 모든 프로그램 (VPN))을 켜세요.
4. **Save** (저장)를 누른 다음 **Connect** (연결)를 누르세요 ([VPN을 거칠 항목 선택](whole-computer.ko.md)).

Mac에 프로그램 선택 기능이 없다면 음성 통화에는 **Entire computer** (전체 컴퓨터)를 켜고, 웹 채팅에는 **Only sites from my list** (내 목록의 사이트만)를 사용하세요.

## Android 휴대전화에서

1. [Workbench VPN](phone-android.ko.md)을 열고 **용도: 모두**를 누른 다음 **통화**를 선택하세요(또는 **더보기** → **게임 및 통화**를 여세요).
2. **연결**을 누르세요. 다른 앱에 실제 주소가 보여도 괜찮다면 **더보기** → **VPN을 사용할 앱**에서 다른 앱을 끄세요.
3. 뒤로 돌아가 안내가 나오면 **다시 연결**을 누르세요. Android에서 VPN 없는 연결을 차단하면 다른 앱은 인터넷에 연결할 수 없어요.

무료 서버는 UDP를 끊거나 통화 도중 연결이 끊어지는 경우가 많아요. 긴 음성 채팅과 화면 공유에는 [내 서버](own-server.ko.md)가 더 안정적이에요. 무료 공개 서버에서는 Discord 비밀번호를 입력하지 마세요 ([안전한가요?](is-it-safe.ko.md)).

## 작동하지 않을 때

- 음성이 RTC Connecting 또는 No Route에서 멈춰요. **Entire computer** (전체 컴퓨터)가 켜져 있는지 확인한 다음 **Another server** (다른 서버)를 눌러 UDP를 전달하는 서버를 찾으세요.
- 업데이트 뒤 Discord가 안 돼요. 업데이트로 프로그램 파일 위치가 바뀔 수 있어요. 기존 줄을 지우고 새 Discord 파일을 다시 선택하세요.
- 브라우저에서만 음성이 돼요. [Discord 지원 문서](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors)의 안내대로 방화벽이나 백신의 Discord 규칙을 확인하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
