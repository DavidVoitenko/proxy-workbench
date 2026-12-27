---
layout: guide
lang: ko
title: "게임용 무료 VPN: PC, Android, 콘솔"
description: "PC, Android, 콘솔에서 게임이나 서버가 막혔을 때 Proxy Workbench를 쓰는 방법과 핑, UDP, 게임 규칙에 대한 솔직한 한계를 알아보세요."
entrance: open
order: 67
---

# 게임용 무료 VPN: PC, Android, 콘솔

[English](free-vpn-for-games.md)

Proxy Workbench는 Windows, macOS, Linux, Android에서 계정 없이 무료로 차단된 게임이나 매칭 서버를 여는 데 도움이 돼요. VPN이 핑을 낮추는 경우는 드물고, 주로 네트워크에서 게임이나 서버가 막혔을 때 도움이 돼요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ko.html">Proxy Workbench 다운로드</a></p>

## 게임 연결하는 방법

1. [다운로드 페이지](https://proxyworkbench.com/download.ko.html)에서 컴퓨터용 Proxy Workbench 또는 Android용 **Workbench VPN**을 내려받아 실행하세요.
2. **Connect** (연결, Android에서는 **연결**)를 누르고 **On, without a server** (켜짐, 서버 없음)가 아니라 서버를 사용하는지 확인하세요(필요하면 국가를 고르거나 **Always hide my address** (항상 내 주소 숨기기)를 켜세요).
3. 컴퓨터에서는 게임 런처와 UDP 트래픽도 서버를 거치도록 [**Entire computer** (전체 컴퓨터)](whole-computer.ko.md)를 켜세요. Windows와 Linux에서는 **Only these programs through the VPN** (이 프로그램만 VPN 사용)도 선택할 수 있어요([자세히 보기](one-program.ko.md)).
4. Android에서는 **용도: 모두 → 게임**을 누른 뒤 **더보기 → 게임 및 통화 → 게임 서버 찾기**를 열어 지연이 낮은 UDP 서버를 찾으세요([Android 안내서](phone-android.ko.md)). 원하면 **게임만 VPN 사용**을 켤 수 있어요.
5. **Country** (국가, Android에서는 **국가**)에서 가까운 국가를 선택해 게임을 실행하고, 경기 중에는 서버를 바꾸지 마세요.

게임별 안내서: [Roblox](roblox.ko.md), [PUBG Mobile 및 Free Fire](pubg-free-fire.ko.md), [Minecraft](minecraft.ko.md). 무료 서버는 낯선 사람 소유이므로 비밀번호나 결제 정보를 입력하지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)).

## 무료 VPN이 핑을 낮춰 주나요?

보통 아니에요. 다른 서버를 거치면 거리가 늘어나서 핑이 비슷하거나 더 높아지는 경우가 많아요. 네트워크가 게임이나 매칭 서버를 차단할 때 도움이 돼요. 차단되지 않은 게임은 보통 VPN 없이 하는 편이 지연이 더 낮아요.

## VPN을 쓰면 게임 계정이 제한될 수 있나요?

일부 게임은 제한 우회를 금지하거나 공용 VPN 주소로 인한 잦은 IP, 지역 변경을 문제 삼을 수 있어요. 먼저 게임 약관을 확인하고 경기 중 국가 변경을 피하며, 본인 책임하에 VPN을 사용하세요.

## PlayStation, Xbox, Nintendo Switch는 어떻게 연결하나요?

콘솔에서는 Proxy Workbench를 직접 실행할 수 없어요. Windows, Mac, Linux 컴퓨터나 Android 휴대전화(**더보기 → VPN 공유**)에서 VPN을 공유하거나 라우터를 사용하세요([콘솔 안내서](tv-console-router.ko.md), [PlayStation](playstation.ko.md), [Nintendo Switch](nintendo-switch.ko.md), [Xbox](xbox.ko.md)).

## 작동하지 않을 때

- **"여기서는 통화와 게임이 작동하지 않을 수 있어요."** 해당 서버가 UDP를 안정적으로 전달하지 못해요. **게임 서버 찾기**(Android)를 누르거나 가까운 다른 국가를 선택하세요.
- **앱에 On, without a server (켜짐, 서버 없음)가 표시돼요.** 서버 없는 방식을 건너뛰도록 **Country** (국가)에서 국가를 선택하거나 **Always hide my address** (항상 내 주소 숨기기)에 체크하세요.
- **긴 경기 도중 연결이 끊겨요.** 무료 공개 서버는 자주 바뀌어요. 랭크 게임에는 [내 서버](own-server.ko.md)가 더 안정적이에요.
- **차단되지 않은 게임의 지연이 높아요.** **Disconnect** (연결 끊기)를 누르고 백그라운드 다운로드를 닫으세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
