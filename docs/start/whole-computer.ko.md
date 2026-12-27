---
layout: guide
lang: ko
title: "VPN을 거칠 항목 선택하기"
description: "컴퓨터 전체 또는 브라우저만, 모든 사이트 또는 일부 사이트만 선택하세요."
entrance: open
order: 8
---

# VPN을 거칠 항목 선택하기

[English](whole-computer.md)

처음에는 VPN이 브라우저와 대부분의 프로그램에만 적용돼요. 일부 프로그램은 이를 무시하고 이전처럼 직접 인터넷에 연결돼요. 스위치 하나로 모든 프로그램을 함께 연결할 수 있어요.

**필요한 스위치: Entire computer (전체 컴퓨터)**

## 컴퓨터 전체

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Connect** (연결)를 누르고 **You are connected** (연결됨)가 표시될 때까지 기다리세요.
3. **All ways and settings** (모든 방법 및 설정)를 누르고 **Entire computer** (전체 컴퓨터)를 켜세요. 스위치가 없고 **On, without a server** (켜짐, 서버 없음)가 표시되나요? 지금 앱이 서버 없이 작동하고 있다는 뜻이에요. **Connect through a server** (서버를 통해 연결)를 누른 다음 **Entire computer** (전체 컴퓨터)를 켜세요. 항상 서버를 통해 연결하려면 **All ways and settings → Choose which sites go through the connection** (모든 방법 및 설정 → 연결을 거칠 사이트 선택)을 열고 **Always hide my address** (항상 내 주소 숨기기)에 체크한 다음 **Save** (저장)를 누르고 다시 연결하세요.
4. 시스템이 권한을 요청해요. Mac이나 Linux에서는 비밀번호를 입력하고, Windows에서는 **예**를 누르세요. 이 창은 시스템의 창이며 앱은 비밀번호를 볼 수 없어요.
5. 스위치 아래에 **All browsers and apps** (모든 브라우저 및 앱)가 표시될 때까지 기다리세요.

![Entire computer 스위치와 All browsers and apps 문구가 표시된 All ways and settings 페이지](../assets/screenshots/open/whole-computer.webp)

스위치가 켜져 있는 동안 앱은 서버를 거치는 방식만 사용해요. 끄면 VPN은 다시 브라우저와 대부분의 프로그램에만 적용돼요. 시스템에 별도로 설치되는 것이 없으므로 앱을 다시 시작하면 권한을 다시 물어요.

## 일부 사이트만

1. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Choose which sites go through the connection** (연결을 거칠 사이트 선택)을 누르세요.
2. 세 가지 중 하나를 고르세요:
   - **Everything** (모두).
   - **Only sites from my list** (내 목록의 사이트만). 나머지 사이트는 VPN 없이 직접 열려요.
   - **Everything except** (다음을 제외한 모든 사이트). 은행이나 VPN을 거부하는 사이트에 좋아요.
3. 한 줄에 하나씩 사이트를 입력하세요.
4. **Save** (저장)를 누르세요.

직접 열리는 사이트에서는 항상 내 실제 주소를 봐요.

## 일부 프로그램만

Windows와 Linux에서는 프로그램 목록 작동 방식을 고를 수 있어요:

1. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Choose which sites go through the connection** (연결을 거칠 사이트 선택)을 누르세요.
2. **Programs** (프로그램) 아래에서 둘 중 하나를 고르세요:
   - **These programs without the VPN** (VPN 없이 연결할 프로그램). 이 프로그램만 직접 연결되고 나머지는 모두 VPN을 써요.
   - **Only these programs through the VPN** (이 프로그램만 VPN 사용). DNS를 포함해 나머지는 모두 직접 연결돼요.
3. **Choose a program** (프로그램 선택)으로 프로그램을 추가하세요. 게임 런처나 도우미처럼 다른 프로그램을 실행하는 앱이라면 그 파일도 함께 추가하세요.
4. **Only these programs through the VPN** (이 프로그램만 VPN 사용)을 쓸 때는 **Whole computer, every program (VPN)** (전체 컴퓨터, 모든 프로그램 (VPN))도 켜고 **Save** (저장)를 누르세요. 시스템 프록시는 프로그램을 구분할 수 없기 때문이에요.

**Only these programs through the VPN** (이 프로그램만 VPN 사용)이 켜져 있을 때 응답하는 서버가 없으면 목록에 있는 프로그램만 연결이 끊겨요. **Stay offline if the connection drops** (연결이 끊기면 오프라인 유지)에 체크해 두면 VPN이 재시작되는 동안에도 직접 연결되지 않아요. 앱의 로컬 포트로 직접 보낸 브라우저도 이 모드에서는 VPN을 사용해요. 목록이 비어 있으면 프로그램을 추가할 때까지 **Connect** (연결) 버튼이 꺼져 있어요.

macOS에서는 어떤 프로그램이 연결을 열었는지 시스템이 안정적으로 알려 주지 않으므로 이 선택지가 숨겨져 있어요. 대신 위의 사이트 목록을 사용하세요.

명령줄에서는 `--device`와 하나 이상의 `--only-app` 경로를 전달하세요:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## VPN이 끊기면

VPN이 끊어졌을 때 사이트가 내 실제 주소를 보지 않도록 하려면 **All ways and settings → Choose which sites go through the connection** (모든 방법 및 설정 → 연결을 거칠 사이트 선택)을 열고 **Stay offline if the connection drops** (연결이 끊기면 오프라인 유지)에 체크한 다음 **Save** (저장)를 누르세요. 그러면 VPN이 돌아올 때까지 브라우저의 사이트가 대기해요. VPN을 무시하는 프로그램은 여전히 우회할 수 있으므로 이런 프로그램에는 **Entire computer** (전체 컴퓨터)도 함께 켜세요. 앱을 종료하거나 **Disconnect** (연결 끊기)를 누르면 이 보호가 끝나요.

## 작동하지 않을 때

- **시스템 창을 닫았어요.** 스위치를 다시 켜고 동의하세요.
- **회사나 학교 컴퓨터를 쓰고 있어요.** 허용되지 않을 수 있어요. 스위치는 꺼 두세요. 브라우저는 이 스위치 없이도 작동해요.
- **다른 VPN이 켜져 있어요.** 먼저 다른 VPN을 끄세요.
- **Linux에서 스위치가 보이지 않아요.** 데스크톱에 `pkexec`가 필요해요. `polkit` 패키지(일부 시스템에서는 `pkexec`)를 설치하고 앱을 다시 시작하세요.
- **특정 사이트가 열리지 않아요.** **Everything except** (다음을 제외한 모든 사이트)에 추가하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
