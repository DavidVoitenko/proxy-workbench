---
layout: guide
lang: ko
title: "대학 VPN과 Proxy Workbench 함께 쓰기"
description: "학습 사이트용 캠퍼스 VPN은 켜 두고, 다른 사이트는 브라우저에서 Proxy Workbench로 여세요."
entrance: open
order: 38
---

# 대학 VPN과 Proxy Workbench 함께 쓰기

[English](university-vpn.md)

캠퍼스 포털과 도서관 학술지를 위해 대학 VPN을 켜 두면서, 두 VPN이 서로 충돌하지 않게 다른 사이트는 Proxy Workbench로 열고 싶은 경우예요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. 먼저 대학의 네트워크 규정을 확인하세요([회사에서 Proxy Workbench를 써도 되나요?](use-at-work.ko.md)). 평소처럼 대학 VPN에 연결하세요.
2. Proxy Workbench를 열고 **Internet → All ways and settings → Choose which sites go through the connection** (인터넷 → 모든 방법 및 설정 → 연결을 거칠 사이트 선택)으로 이동하세요.
3. **Browser and most programs** (브라우저 및 대부분의 프로그램)를 고르고 **Entire computer** (전체 컴퓨터)는 꺼 두세요. 그래야 Proxy Workbench가 시스템 프록시만 쓰고 대학 터널을 건드리지 않아요.
4. **Everything except** (다음을 제외한 모든 사이트)를 선택하고 대학 도메인(포털, 메일, 도서관)을 한 줄에 하나씩 입력한 다음 **Save** (저장)를 누르세요. 이 사이트들은 대학 VPN을 바로 거쳐요.
5. **Internet** (인터넷)으로 돌아가 **Connect** (연결)를 누르세요. **Entire computer** (전체 컴퓨터)를 시도했다가 충돌이 나면 **Connect the browser only** (브라우저만 연결)를 누르세요. 다른 VPN 경고 배너가 뜨면 **Name the work sites** (업무 사이트 지정)를 눌러 목록을 확인하세요.

사이트 예외를 쓰는 동안에는 **Always hide my address** (항상 내 주소 숨기기)를 꺼 두세요. 이 옵션을 켜면 예외 목록이 무시돼요.

대학 계정, 시험, 내부 자료는 절대 낯선 사람의 무료 서버로 보내지 마세요([안전한가요?](is-it-safe.ko.md)). Windows와 Linux에서는 **Programs without the VPN** (VPN 없이 연결할 프로그램) 아래에서 데스크톱 앱을 예외로 지정할 수도 있어요([VPN으로 프로그램 하나만 연결하기](one-program.ko.md)). macOS에서는 위의 사이트 목록을 쓰세요.

## 작동하지 않을 때

- **캠퍼스 포털이 다시 로그인하라고 하거나 주소를 거부해요.** **Everything except** (다음을 제외한 모든 사이트)에 대학 하위 도메인을 모두 추가하고 저장한 뒤 페이지를 새로 고치세요.
- **대학 VPN이 로컬 프록시 변경을 막아요.** 캠퍼스 IT 지원팀에 문의하세요. 관리되는 네트워크 정책을 강제로 우회하려 하지 마세요.
- **여전히 충돌해요.** [탐색하는 동안 다른 VPN 켜 두기](../vpn/connection-control.md#keep-another-vpn-on-while-browsing)를 따르거나 [연결됐는데 아무것도 열리지 않을 때](connected-but-nothing-opens.ko.md)를 확인하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
