---
layout: guide
lang: ko
title: "내 프록시로 연결하기"
description: "판매자가 보낸 내용을 붙여 넣으세요. 앱이 사이트에서 프록시를 확인하고 연결합니다."
entrance: open
order: 10
---

# 내 프록시로 연결하기

[English](own-proxy.md)

프록시를 구매해서 컴퓨터나 휴대전화를 VPN처럼 연결하고 싶나요? 형식을 다시 적을 필요 없어요. 앱이 한 줄 형식, 표, “Login: … Password: …”가 적힌 메일, Telegram 링크를 모두 읽어요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

**필요한 버튼: Check and connect (확인하고 연결)**

## 컴퓨터에서

1. 판매자가 보낸 내용을 모두 복사하세요.
2. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **I have my own proxy** (내 프록시가 있음)를 누르고 복사한 내용을 입력 칸에 붙여 넣으세요.
4. **Check and connect** (확인하고 연결)를 누르세요. 앱이 프록시 종류를 알아내고 사이트가 열리는지 확인한 뒤 연결해요.
5. **You are connected** (연결됨)이 표시되면 국가를 확인하세요. 판매자 메시지에 적힌 국가와 사이트가 인식하는 국가가 다르면 앱이 알려 줘요.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="입력 칸의 판매자 메시지와 아래의 확인하고 연결 버튼" width="440">

## 휴대전화에서

- **Android:** [Workbench VPN](phone-android.ko.md)에서 **더보기**, **내 서버 또는 프록시** 순서로 누르세요. 내용을 붙여 넣고 **확인하고 연결**을 누르세요.
- **iPhone:** 컴퓨터에 프록시를 추가한 다음 [코드로 넘겨주세요](phone-iphone.ko.md#3-내-프록시로).

## 주소 하나 또는 여러 개

- **프록시가 여러 개예요.** 한 줄에 하나씩 모두 붙여 넣으세요. 앱이 가장 빠른 프록시를 쓰고, 하나가 실패하면 다음으로 넘어가요. 내 프록시가 모두 응답하지 않으면 무료 서버를 쓰기 전에 먼저 물어봐요.
- **항상 같은 주소를 쓰고 싶어요.** **All ways and settings → For experienced people → My servers** (모든 방법 및 설정 → 고급 사용자용 → 내 서버)를 열고 프록시 옆의 **Use** (사용)를 누르세요. 그러면 앱이 그 프록시만 계속 써요.
- **연결마다 새 주소를 쓰고 싶어요.** 그건 브라우저가 아니라 프로그램용이에요. [내 프로그램용 주소 하나](one-address.ko.md)를 보세요.
- **긴 목록을 원하는 사이트에서 확인하고 싶어요.** [내 목록 확인하기](check-my-list.ko.md)를 보세요.

**알아둘 점.** 판매자는 내가 어떤 사이트를 여는지 볼 수 있어요. 일반 프록시는 암호화하지 않으므로 인터넷 제공업체와 Wi-Fi 관리자도 볼 수 있어요.

## 작동하지 않을 때

- **“Wrong login or password” (로그인 또는 비밀번호 오류).** 다시 복사하세요. 일부 판매자는 사이트 계정에 등록해 둔 인터넷 주소에서만 접속을 허용해요.
- **프록시가 응답하지 않아요.** 계정에서 결제가 끝났고 켜져 있는지 확인하세요.
- **앱이 프록시 종류를 물어요.** 판매자 메시지에서 HTTP, HTTPS 또는 SOCKS5를 찾아 선택하세요.
- **SOCKS4.** VPN은 이 구형 방식을 쓸 수 없어요. 판매자에게 SOCKS5를 요청하세요.
- **사이트가 주소를 거부해요.** 많은 사람이 같은 프록시를 쓰고 있어요. 다른 주소를 요청하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
