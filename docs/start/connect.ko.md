---
layout: guide
lang: ko
title: "버튼 하나로 차단된 사이트 열기"
description: "연결을 누르세요. 앱이 무료로 계정 없이 작동하는 방법을 찾아요."
entrance: open
order: 1
---

# 버튼 하나로 차단된 사이트 열기

[English](connect.md)

컴퓨터용 무료 VPN이에요. 버튼 하나만 누르면 앱이 작동하는 방법을 찾아요. 계정이나 별도 설정은 필요 없어요.

**필요한 버튼: Connect (연결)**

## 방법

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Connect** (연결)를 누르세요. 처음 연결할 때 무료 서버에 관해 물어봐요. 무료 서버는 낯선 사람이 운영하며 내가 여는 사이트를 볼 수 있어요. 일반 사이트와 동영상에는 괜찮지만 비밀번호와 은행에는 쓰지 마세요. **Got it, connect** (알겠어요, 연결)를 누르거나, 다른 사람의 서버를 빼려면 **Only without other people’s servers** (다른 사람의 서버 없이만)를 누르세요.
3. 잠시 기다리세요. 보통 1분이 걸리지 않아요.
4. **You are connected** (연결됨) 또는 **On, without a server** (켜짐, 서버 없음)가 표시되면 전에 열리지 않던 사이트를 여세요.
5. 다 썼나요? **Disconnect** (연결 끊기)를 누르세요.

![앱이 연결된 화면: 큰 원형 버튼, 국가, 속도](../assets/screenshots/open/connected.webp)

> **알아둘 점.** 앱이 무료 프록시나 서버 없는 방식으로 연결되면 인터넷 제공업체는 여전히 내가 어떤 사이트를 여는지 볼 수 있어요.

## 작동하지 않을 때

- **“Not yet” (아직 연결되지 않음).** 인터넷은 되지만 이 네트워크가 앱이 찾은 방법을 모두 막았어요. **Try again** (다시 시도)을 누르세요.
- **그래도 안 돼요.** 앱을 열어 둔 채 다른 Wi-Fi나 휴대전화 핫스팟에 연결하세요. 1시간 반 동안 앱이 새 네트워크를 알아채고 스스로 다시 찾아요. 아무 일도 없으면 **Try again** (다시 시도)을 누르세요.
- **“This network wants a sign-in or a payment first.” (이 네트워크는 먼저 로그인이나 결제가 필요해요.)** 브라우저에서 아무 사이트나 열어 로그인이나 결제를 마치세요. 검색은 자동으로 이어져요.
- **아무것도 통하지 않아요.** 나중에 다시 시도하거나 다른 네트워크를 쓰세요. 무료 서버는 생겼다가 사라져요. 프록시를 샀다면 [내 프록시로 연결](own-proxy.ko.md)하세요.
- **사이트 하나만 계속 안 열려요.** **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Find out why a site does not open** (사이트가 열리지 않는 이유 확인)을 눌러 [주소를 입력하세요](site-does-not-open.ko.md).
- **프로그램 하나만 VPN을 안 거쳐요.** [**Entire computer** (전체 컴퓨터)](whole-computer.ko.md)를 켜세요.
- **은행이 작동을 거부해요.** 이용하는 동안 **Disconnect** (연결 끊기)를 누르거나 [은행만 VPN 밖으로 보내세요](whole-computer.ko.md#only-some-sites).
- **오류로 꺼진 뒤 인터넷이 끊겼어요.** 앱을 다시 실행하세요. [자세히 보기](it-does-not-work.ko.md#인터넷이-완전히-끊김)

## 여기서 할 수 있는 다른 기능

- **국가 선택.** **Country** (국가)를 누르세요. 처음에는 **The fastest one** (가장 빠름)으로 되어 있어요. 연결 중일 때는 국가 이름이 적힌 카드를 누르세요.
- **서버가 끊겨도 그대로 두기.** 앱이 스스로 다음 서버로 바꿔요. 내 서버나 프록시가 하나도 응답하지 않으면 낯선 사람의 서버로 바꾸기 전에 먼저 물어봐요. 답할 때까지는 어떤 사이트도 열리지 않아요.
- **창 닫기.** 연결은 유지돼요. 끊으려면 Proxy Workbench를 다시 여세요. Mac에서는 시계 옆 메뉴에서도 끊을 수 있어요.
- **컴퓨터 다시 시작.** **All ways and settings → Choose which sites go through the connection** (모든 방법 및 설정 → 연결을 거칠 사이트 선택)에서 **Connect when the computer starts** (컴퓨터 시작 시 연결)에 체크하면 앱이 시작되면서 다시 연결해요. **Entire computer** (전체 컴퓨터)가 켜져 있으면 매번 시스템이 권한을 묻기 때문에 직접 **Connect** (연결)를 눌러야 해요.
- **꼭 열려야 하는 사이트 지정.** **All ways and settings** (모든 방법 및 설정), **Set which sites must open** (열려야 하는 사이트 설정), **Which sites must open?** (어떤 사이트가 열려야 하나요?) 순서로 누르세요. 최대 여덟 개를 입력하고 **Save** (저장)를 누르세요. 앱이 그 사이트를 모두 여는 방식으로만 연결해요.
- **항상 내 주소 숨기기.** <a id="always-hide"></a>일부 방식은 서버 없이 사이트를 열어서 사이트에 내 실제 주소가 보여요. **All ways and settings** (모든 방법 및 설정), **Choose which sites go through the connection** (연결을 거칠 사이트 선택) 순서로 누르고 **Always hide my address** (항상 내 주소 숨기기)에 체크한 다음 **Save** (저장)를 누르세요. 그러면 앱이 이런 방식을 건너뛰어요. 브라우저 통화와 일부 프로그램은 여전히 VPN을 우회할 수 있으니 [**Entire computer** (전체 컴퓨터)](whole-computer.ko.md)도 함께 켜세요.

<a id="one-command"></a>

## 명령어 한 줄로 설치

먼저 Proxy Workbench를 종료하세요. 실행 전에 스크립트를 읽어 보려면 `|` 앞부분만 실행하세요.

**macOS와 Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 이상**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

스크립트는 내 컴퓨터에 맞는 최신 버전을 받아 GitHub의 SHA-256과 비교해요. 게시자를 확인하지는 않아요. Mac에서는 `~/Applications`를 확인하고 [첫 실행 경고 안내](../program/download-warnings.md)를 읽어 보세요. Linux는 메뉴 항목과 `~/.local/bin/proxy-workbench`를 만들어요. Windows는 현재 계정용 설치 프로그램을 실행해요.

- **미리 보기:** `| sh` 대신 `| PW_DRY_RUN=1 sh`를 넣으세요. PowerShell에서는 먼저 `$env:PW_DRY_RUN='1'`을 실행하세요.
- **버전 선택:** 같은 방식으로 `PW_DRY_RUN` 대신 `PW_VERSION`을 쓰고 `1` 대신 `4.2.0` 같은 번호를 넣으세요.
- **데이터를 남기고 앱 삭제:** `| sh` 대신 `| sh -s -- --uninstall`을 넣으세요. 새 PowerShell 창에서 `$env:PW_UNINSTALL='1'`을 실행한 뒤 위의 Windows 명령어를 실행하세요. 창을 닫으면 설정이 풀려요. 앱이 먼저 시스템 설정을 되돌려요. 되돌리지 못하면 앱이 그대로 남고 스크립트가 [할 일](remove-the-app.ko.md)을 알려 줘요.

Linux와 macOS에서는 스크립트가 성공을 알리기 전에 새 앱을 한 번 실행해 봐요. 시스템에서 실행할 수 없으면 이유와 해결 방법을 알려 줘요. 앱이 [스스로 업데이트](../program/auto-update.md)한 뒤에도 이 명령어는 계속 작동해요. 이 스크립트나 공식 릴리스에서 오지 않은 파일은 건드리지 않아요.

## 고급 사용자용

- **Tor.** **All ways and settings** (모든 방법 및 설정), **For experienced people** (고급 사용자용), **Tor** 순서로 누르세요. 앱이 안내하면 **Download Tor** (Tor 다운로드)를 누른 다음 **Turn on** (켜기)을 누르고 첫 페이지로 돌아가 **Connect** (연결)를 누르세요. Tor는 느리고 인터넷 제공업체가 Tor 사용 사실은 알 수 있지만 어떤 사이트를 여는지는 알 수 없어요.
- **Cloudflare WARP.** Cloudflare 회사를 통해 연결하는 또 다른 무료 방법이에요. **All ways and settings** (모든 방법 및 설정), **For experienced people** (고급 사용자용), **Cloudflare WARP** 순서로 누르세요. **I accept the Cloudflare terms** (Cloudflare 약관에 동의)에 체크하고 **Get a key** (키 받기)를 누른 다음 **Connect** (연결)를 다시 누르세요.
- **더 보기.** [내 서버 연결하기](i-have-a-key.ko.md) 또는 [인터넷 공유하기](help-relatives.ko.md).

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
