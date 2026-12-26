---
layout: guide
lang: ko
title: "한 프로그램만 VPN으로 연결하기"
description: "한 프로그램만 VPN을 거치지 않게 하거나, 한 프로그램만 VPN을 거치게 하세요."
entrance: open
order: 9
---

# 한 프로그램만 VPN으로 연결하기

[English](one-program.md)

게임이나 은행 프로그램이 VPN 때문에 실행되지 않나요? 그 프로그램만 직접 인터넷에 연결되게 하세요. 반대로 한 프로그램만 VPN을 쓰게 할 수도 있어요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

## 컴퓨터에서 한 프로그램만 VPN 제외하기

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Choose which sites go through the connection** (연결을 거칠 사이트 선택)을 누르세요.
3. **Programs without the VPN** (VPN 없이 연결할 프로그램) 아래에서 **Choose a program** (프로그램 선택)을 누르고 실행 파일을 고르세요. 바로 저장돼요.
4. 런처에서 실행되는 게임처럼 다른 프로그램을 추가로 띄우나요? 그 프로그램도 함께 추가하세요.

이 프로그램들에서는 사이트가 내 실제 주소를 봐요. **Always hide my address** (항상 내 주소 숨기기)가 켜져 있는 동안은 이 목록이 대기해요. macOS 27을 쓰는 Mac에는 이 버튼이 없어요. 이 버전의 Mac은 프로그램을 구분하지 못해요. 대신 **Everything except** (다음을 제외한 모든 사이트)를 선택하고 사이트를 적어 주세요.

## 컴퓨터에서 한 프로그램만 VPN 사용하기

1. 같은 곳에서 **Only programs that I set up myself** (직접 설정한 프로그램만)를 선택하고 **Save** (저장)를 누르세요.
2. **Connect** (연결)를 누르고 **Details** (세부 정보)를 여세요. **Local address** (로컬 주소)를 복사하세요.
3. 프로그램 설정에서 프록시 항목을 찾아 이 주소를 입력하세요.

그러면 브라우저와 다른 모든 프로그램은 이전처럼 인터넷에 연결돼요.

## Android 휴대전화에서

1. [Workbench VPN](phone-android.ko.md)에서 **더보기**, **VPN을 사용할 앱** 순서로 누르세요.
2. VPN 밖에 둘 앱의 스위치를 끄세요. 최대 50개까지 고를 수 있어요.

## 작동하지 않을 때

- **프로그램이 여전히 VPN을 거쳐요.** 프로그램을 닫고 다시 실행하세요. Linux에서는 보통 `/usr/lib`나 `/opt`에 있는 프로그램 파일 자체를 고르세요. Snap, Flatpak, AppImage는 이 방식으로 작동하지 않아요.
- **줄에 “not found” (찾을 수 없음)가 표시돼요.** 업데이트로 프로그램 위치가 바뀌었어요. 그 줄을 지우고 다시 선택하세요.
- **프로그램에 프록시 입력 칸이 없어요.** 그러면 제외 목록을 함께 쓰는 [**Entire computer** (전체 컴퓨터)](whole-computer.ko.md) 방식이 더 쉬워요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
