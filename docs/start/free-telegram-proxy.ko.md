---
layout: guide
lang: ko
title: "작동하는 무료 Telegram 프록시"
description: "외부 서버 없는 로컬 브리지, 3시간마다 확인하는 최신 무료 SOCKS5 프록시, 또는 버튼 하나 VPN으로 Telegram을 연결하세요."
entrance: open
order: 7.5
---

# 작동하는 무료 Telegram 프록시

[English](free-telegram-proxy.md)

Proxy Workbench에서는 세 가지 방법을 쓸 수 있어요. 외부 서버 없이 컴퓨터에서 쓰는 로컬 브리지, [서버 페이지](https://proxyworkbench.com/servers.ko.html#links-proxies)나 앱에서 받는 확인된 무료 SOCKS5 프록시, 또는 버튼 하나 VPN이에요.

**필요한 버튼: Telegram용으로 켜기**

## 1. 컴퓨터에서 쓰는 로컬 브리지 (외부 서버 없음)

다른 사람 서버를 거치지 않고 컴퓨터에서 메시지를 주고받을 때 가장 좋아요:

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 **Internet** (인터넷)을 선택하세요.
2. **All ways and settings → Free ways: without a server, Telegram → Telegram** (모든 방법 및 설정 → 무료 방법: 서버 없이, Telegram → Telegram)을 여세요.
3. **Turn on for Telegram** (Telegram용으로 켜기)을 누른 다음 **Open in Telegram** (Telegram에서 열기)을 누르세요.
4. Telegram에서 **Connect Proxy** (프록시 연결, `127.0.0.1`)를 누르세요. 채팅하는 동안 Proxy Workbench를 켜 두세요.

자세한 단계와 나중에 끄는 방법: [Telegram 다시 연결하기](telegram.ko.md).

## 2. 확인된 무료 SOCKS5 프록시

- **실시간 페이지에서:** [servers.ko.html](https://proxyworkbench.com/servers.ko.html#links-proxies)을 열고 `proxies/socks5.txt`를 복사하세요(GitHub가 3시간마다 확인해 업데이트해요. GitHub가 열리지 않으면 **미러** 링크를 쓰세요). Telegram 프록시 설정에 주소를 붙여 넣으세요.
- **컴퓨터 앱에서:** **Check → More settings** (확인 → 추가 설정)을 선택하고, **What do you need?** (무엇이 필요한가요?)에서 **Telegram web page** (Telegram 웹 페이지)를 고른 다음 **Find** (찾기)를 누르세요. **Copy** (복사)를 눌러 작동하는 주소 목록을 복사하거나, **Gateway** (게이트웨이, `127.0.0.1:8899`)를 켜고 **Open in Telegram Desktop** (Telegram Desktop에서 열기)을 누르세요. [무료 프록시 찾기](find-free-proxies.ko.md)와 [내 프로그램용 주소 하나](one-address.ko.md)를 확인하세요.
- **Android 휴대전화에서:** **Workbench VPN**에서 **더보기 → 무료 프록시 → 프록시 찾기**를 열고 **SOCKS5**로 필터링한 뒤 주소를 복사해 Telegram 프록시 설정에 붙여 넣으세요.

## 무료 Telegram 프록시에 대해 솔직히 알아둘 점

- **음성 및 영상 통화:** **Telegram web page** (Telegram 웹 페이지) 확인은 공개 웹 페이지만 검사하고 통화는 확인하지 않아요. 대부분의 무료 SOCKS5 프록시와 로컬 게이트웨이는 UDP를 전달하지 않아요. 통화를 하려면 버튼 하나로 연결하고 [**Entire computer** (컴퓨터 전체)](whole-computer.ko.md)를 켜세요(또는 Android에서 UDP가 되는 서버로 **Workbench VPN**을 쓰세요).
- **짧은 수명:** 무료 프록시는 금방 멈춰요. 쓰기 바로 전에 다시 확인하세요.
- **안전:** 무료 프록시는 모르는 사람들이 운영해요. Proxy Workbench는 Telegram 로그인 코드나 비밀번호를 절대 묻지 않아요([Telegram FAQ](https://telegram.org/faq)). 메시지는 평소처럼 Telegram이 직접 암호화해요.
- **내 프록시:** 내 SOCKS5 또는 MTProto 목록이 있다면 [개인 SOCKS5 및 MTProto 설정 옮기기](../gateway/telegram-profile.md)를 확인하세요.

잘 안 되나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
