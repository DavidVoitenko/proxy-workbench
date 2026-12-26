---
layout: guide
lang: ko
title: "Mac의 Safari를 Proxy Workbench로 연결하기"
description: "브라우저 확장 프로그램 없이 macOS 시스템 프록시 설정으로 Safari를 Proxy Workbench에 연결해요."
entrance: open
order: 41
---

# Mac의 Safari를 Proxy Workbench로 연결하기

[English](safari-mac.md)

Mac에서 Safari를 쓰고 있는데 Proxy Workbench 확장 프로그램은 Chrome과 Firefox에서만 작동하므로 Safari도 Proxy Workbench를 거치게 하고 싶은 경우예요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Mac에서 Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택한 다음 **Connect** (연결)를 누르세요.
2. **You are connected** (연결됨) 또는 **On, without a server** (켜짐, 서버 없음)가 표시될 때까지 기다리세요. 기본 **Browser and most programs** (브라우저 및 대부분의 프로그램) 모드에서는 Proxy Workbench가 활성 네트워크 서비스에 macOS HTTP 및 HTTPS 프록시를 설정하므로 Safari가 자동으로 이 설정을 써요([Apple 프록시 설정](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. macOS가 네트워크 프록시 설정을 바꾸려고 관리자 비밀번호를 물으면 시스템 창에서 확인해 주세요.
4. Safari를 열고 사이트에 어떤 주소가 보이는지 확인하세요([속도와 주소 확인](check-connection.ko.md)). 앱에 **On, without a server** (켜짐, 서버 없음)가 표시될 때는 사이트에 여전히 내 실제 주소가 보여요.
5. 다 썼으면 앱에서나 Mac 시계 옆 메뉴 막대에서 **Disconnect** (연결 끊기)를 누르세요. Proxy Workbench가 이전 macOS 프록시 설정을 되돌려요.

낯선 사람의 무료 서버를 거치는 동안에는 비밀번호를 입력하거나 은행 사이트를 열지 마세요([안전한가요?](is-it-safe.ko.md)).

## 작동하지 않을 때

- **Safari가 프록시를 무시하거나 예전 국가를 보여 줘요.** **시스템 설정 → Apple 계정 → iCloud → 비공개 릴레이**에서 [iCloud 비공개 릴레이](https://support.apple.com/en-us/102602)를 확인하고 Proxy Workbench를 쓰는 동안 일시 중지하거나, [**Entire computer** (전체 컴퓨터)](whole-computer.ko.md)를 켜세요.
- **macOS에 적용된 설정을 확인하고 싶어요.** Safari에서 **Safari → 설정 → 고급 → 프록시 → 설정 변경**을 여세요([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **다른 VPN이 이미 켜져 있어요.** 다른 VPN을 끄거나 [탐색하는 동안 다른 VPN 켜 두기](../vpn/connection-control.md#keep-another-vpn-on-while-browsing)를 따르세요.
- **오류로 종료된 뒤 인터넷이 안 돼요.** Proxy Workbench를 다시 열어 설정을 복구하거나 [VPN 사용 후 인터넷 고치기](fix-internet.ko.md)를 보세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
