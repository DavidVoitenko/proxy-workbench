---
layout: guide
lang: ko
title: "내 프록시 목록 확인"
description: "목록을 붙여 넣고 어떤 프록시가 필요한 사이트를 여는지 확인하세요."
entrance: proxies
order: 21
---

# 내 프록시 목록 확인

[English](check-my-list.md)

프록시 목록이 있는데 그중 어떤 것이 필요한 사이트를 여는지 알고 싶을 때 사용하세요.

**필요한 버튼: Find (찾기)**

## 방법

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 왼쪽에서 **Sources** (소스)를 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All public lists** (모든 공개 목록)를 끄세요. 이제 공개 목록의 항목이 추가되지 않아요.
3. **More settings** (추가 설정)를 여세요. **Add your own list** (내 목록 추가) 아래에 프록시를 한 줄에 하나씩 붙여 넣으세요. `203.0.113.5:8080` 또는 `socks5://203.0.113.5:1080` 같은 형식이에요. **↑ Choose TXT file** (TXT 파일 선택)을 눌러도 돼요.
4. 왼쪽에서 **Check** (확인)를 선택하세요.
5. 확인할 권한이 있는 사이트 주소를 입력하세요.
6. **Find** (찾기)를 누르세요. 아래 줄에 작동하는 프록시 개수가 표시돼요.
7. **Copy** (복사)를 눌러 가져가거나, 왼쪽에서 **Proxies** (프록시)를 선택해 각 프록시의 속도를 확인하세요.

![소스 페이지: 그룹별 공개 목록과 각각의 스위치](../assets/screenshots/open/sources.webp)

## 사이트를 위조하는 프록시

일부 무료 프록시는 사용자가 입력하는 내용을 읽으려고 실제 사이트 대신 위조된 복사본을 보여 줘요. 앱이 이를 직접 찾아요. 사이트를 연 모든 프록시에 유명한 두 사이트의 인증서를 요청해 확인해요. 가짜 인증서를 보여 주는 프록시는 “Forges websites: shows a false certificate” (사이트를 위조함: 가짜 인증서를 표시)라는 이유와 함께 **Failed** (실패)로 들어가요. 비밀번호가 없는 사이트라도 이런 프록시는 사용하지 마세요.

## 작동하지 않을 때

- **프록시에 로그인 이름과 비밀번호가 있어요.** 이 목록은 로그인 정보를 받지 않아요. 연결하려면 [내 프록시](own-proxy.ko.md)를, 여러 개를 확인하려면 [내 프록시 목록](../proxies/personal.md)을 사용하세요.
- **20개에서 멈췄어요.** **Check** (확인) 페이지에서 **More settings** (추가 설정)를 열고 **Stop after finding** (찾은 후 중지)에 목록의 프록시 개수를 입력하세요.
- **아무것도 찾지 못했어요.** 왼쪽에서 **Proxies** (프록시)를 선택하고 **More settings** (추가 설정)를 연 다음 **Failed** (실패)를 선택해 이유를 확인하세요. 줄에 프로토콜이 없다면 **Sources** (소스)의 **More settings** (추가 설정)를 열고 **Try HTTP, SOCKS4 and SOCKS5 for addresses without a protocol** (프로토콜이 없는 주소에 HTTP, SOCKS4, SOCKS5 시도)에 체크하세요.
- **내 것이 아닌 주소가 섞여 있어요.** 앱은 이전에 수집한 주소를 기억해요.
- **시간 안에 모두 확인하지 못했어요.** 이 빠른 확인은 3분 뒤에 멈춰요. 긴 목록은 **Check** (확인) 페이지의 **More settings** (추가 설정) 아래에 있는 전체 양식을 사용하세요. [설명서](../program/manual.en.md#check)에 자세히 나와 있어요.
- **왼쪽 이름이 달라요.** **Advanced mode** (고급 모드)가 켜져 있어요. 위쪽의 버튼을 눌러 이 페이지에서 설명하는 기본 보기로 돌아가세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
