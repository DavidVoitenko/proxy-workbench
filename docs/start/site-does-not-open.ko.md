---
layout: guide
lang: ko
title: "사이트나 메신저가 열리지 않을 때"
description: "주소를 입력해 무엇이 가로막는지 확인하고, 해결에 도움이 되는 버튼 하나를 받아 보세요."
entrance: both
order: 2
---

# 사이트나 메신저가 열리지 않을 때

[English](site-does-not-open.md)

주소를 입력하세요. 앱이 무엇이 가로막는지 찾아내고 도움이 되는 버튼 하나를 보여 줘요.

**필요한 버튼: Find out why a site does not open (사이트가 열리지 않는 이유 확인)**

## 방법

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download). Android 휴대전화에서는 [Workbench VPN](phone-android.ko.md)을 열고 **더보기**를 누른 다음 <strong>사이트가 열리지 않나요?</strong>를 누르세요. 사이트 주소를 입력하고 **확인**을 누르면 앱이 할 일을 알려 줘요.
2. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Find out why a site does not open** (사이트가 열리지 않는 이유 확인)을 누르세요.
3. `example.org`처럼 사이트 주소를 입력하세요. 메신저라면 웹사이트 주소(`whatsapp.com`, `signal.org`, `discord.com`)를 입력하세요. Telegram에는 [전용 버튼](telegram.ko.md)이 있어요.
4. **Find out** (확인)을 누르세요. 잠시 기다리면 **Your network blocks this site** (네트워크에서 이 사이트를 차단함)처럼 쉬운 말로 원인이 표시돼요.
5. 그 아래에 있는 큰 초록색 버튼(예: **Open through a server** (서버를 통해 열기))을 누르세요.
6. 사이트 페이지를 새로 고침하세요.

<img src="../assets/screenshots/open/why-result.webp" alt="사이트가 열리지 않는 이유와 도움이 되는 초록색 버튼" width="440">

## 표시될 수 있는 버튼

- **Open through a server** (서버를 통해 열기). 이 네트워크에서 사이트가 차단됐어요. 앱이 연결해 사이트를 열어 줘요.
- **Other ways** (다른 방법) 아래의 **Open a site without a server** (서버 없이 사이트 열기). 앱이 중간 서버 없이 차단을 우회하는 무료 방법을 찾아요. 이 경우 사이트는 내 실제 주소를 볼 수 있어요.
- **Change IP address** (IP 주소 변경), 또는 서버가 없다면 **Ways without my own server** (내 서버 없이 쓰는 방법). 네트워크는 괜찮아요. 사이트 자체가 접속을 거부하고 있어서 다른 주소가 도움이 될 수 있어요.

**알아둘 점.** 사이트를 확인하기 위해 앱이 내 컴퓨터에서 해당 사이트에 요청을 보내므로, 다른 방문과 마찬가지로 네트워크가 이 요청을 볼 수 있어요.

## 작동하지 않을 때

- **“The site opens from here” (여기에서 사이트가 열림).** 네트워크에서 차단하지 않아요. 페이지를 새로 고침하거나 브라우저 확장 프로그램을 꺼 보세요.
- **웹사이트는 열리는데 메신저는 안 열려요.** 메신저는 다른 주소도 사용해요. [**Connect** (연결)](connect.ko.md)를 누르세요.
- **“This is a guess” (추정 결과).** 일부 확인이 응답을 받지 못했어요. 1분 기다렸다가 **Find out** (확인)을 다시 누르세요.
- **은행처럼 일부 사이트만 열려요.** [허용된 사이트만 열려요](allowed-sites-only.ko.md)를 읽어 보세요.
- **AI 서비스가 접속을 거부해요.** [ChatGPT와 다른 AI 서비스](ai-services.ko.md)를 확인하세요.
- **다른 문제예요.** [작동하지 않아요: 이제 어떻게 하죠?](it-does-not-work.ko.md)를 읽어 보세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
