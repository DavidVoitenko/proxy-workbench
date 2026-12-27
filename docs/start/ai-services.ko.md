---
layout: guide
lang: ko
title: "ChatGPT와 다른 AI 서비스가 열리지 않아요"
description: "필요한 서비스를 선택하면 실제로 접속을 허용하는 경로를 찾아 연결해 드립니다."
entrance: open
order: 6
---

# ChatGPT와 다른 AI 서비스가 열리지 않아요

[English](ai-services.md)

AI 서비스는 페이지가 열리더라도 국가나 주소를 거부할 수 있어요. 앱은 각 서비스의 기준에 따라 확인하므로 “이 국가에서는 사용할 수 없습니다” 같은 안내 페이지는 열린 것으로 보지 않아요. ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney, Mistral을 지원해요.

**필요한 버튼: Find a way and connect (경로 찾아 연결)**

## 컴퓨터에서

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **For AI services: ChatGPT, Claude, Gemini** (AI 서비스용: ChatGPT, Claude, Gemini)를 누르세요.
3. 필요한 서비스만 선택하고 **Check from here** (여기서 확인)를 누르세요. 모든 항목이 **works** (작동해요)로 표시되면 네트워크 문제가 아니에요.
4. **Find a way and connect** (경로 찾아 연결)를 누르세요. 앱은 먼저 내 서버를 시도하고, 낯선 사람의 서버를 쓰기 전에는 동의를 구해요.
5. **You are connected** (연결됨) 또는 **On, without a server** (켜짐, 서버 없음)가 표시되면 서비스를 열고 평소처럼 로그인하세요.

공개 서버 사용에 동의하면 앱은 서버 목록 옆의 `opens.json` 파일도 읽어요(최대 3시간에 한 번만 확인하고, 24시간이 지난 파일은 무시해요). ChatGPT, Claude, Gemini, Copilot 아래에 접속을 허용하는 국가 수가 표시돼요. 예를 들어 **Opens in 53 of 55 countries** (55개국 중 53개국에서 열림)처럼 나와요. 선택한 국가가 서비스 중 하나를 거부하면 다른 국가를 제안하고 전환할 수 있는 버튼을 보여 줘요. 검색할 때는 선택한 모든 서비스가 열린 국가를 먼저 시도하고, 아직 확인되지 않은 국가를 그다음에, 거부된 국가를 마지막에 시도해요. 모든 서버는 사용 전에 다시 확인하며, 직접 선택한 국가가 항상 우선해요.

<img src="../assets/screenshots/open/ai-services.webp" alt="확인 결과가 표시된 AI 서비스 목록" width="440">

## Android 휴대전화에서

1. [Workbench VPN](phone-android.ko.md)에서 **더보기**를 누른 다음 **AI 서비스용**을 누르세요.
2. 필요한 서비스를 선택하세요. 앱이 모두 접속할 수 있는 서버를 찾아 연결해요.

## 결과의 의미

- **작동해요.** 서비스가 이 주소를 허용해요. 앱은 로그인하지 않으므로 계정 제한은 확인할 수 없어요.
- **이 주소의 국가에서는 쓸 수 없어요.** 다른 국가의 서버가 필요해요.
- **이 주소를 받아 주지 않아요.** 국가는 괜찮지만 서비스가 바로 이 주소를 차단했어요. 다른 주소는 될 수 있어요.
- **서비스 자체에 문제가 있어요.** 잠시 기다린 뒤 다시 시도하세요.
- **확실하지 않아요.** 브라우저에서 서비스를 직접 열어 확인하세요.

**알아둘 점.** 다른 국가로 연결해도 서비스 약관은 바뀌지 않으며 계정이 제한될 수 있어요. OpenAI와 Anthropic은 지원 국가 목록을 공개하고 있어요: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## 작동하지 않을 때

- **“앱에 있는 경로로는 이 사이트들을 열지 못했어요.”** 선택하는 서비스 수를 줄이고 다시 시도하세요. 거부한 서비스 이름이 메시지에 나와요.
- **앱은 “작동해요”라고 하는데 브라우저가 사람인지 확인해요.** 브라우저에서 직접 확인하세요. 앱은 대신 확인하지 않아요.
- **잘 되다가 멈췄어요.** 서비스가 해당 주소를 차단했어요. **Find a way and connect** (경로 찾아 연결)를 다시 누르세요.
- **자주 이런 일이 생겨요.** 이런 서비스는 많은 무료 주소를 차단해요. 주소가 바뀌지 않는 [내 프록시](own-proxy.ko.md)가 더 안정적이에요.
- **터미널을 선호하시나요.** Python 패키지에서는 `proxy-workbench unblock check`로 여기서 바로 확인할 수 있고(최신 `opens.json`이 저장되어 있으면 같은 국가 수와 제안도 보여 줘요), `proxy-workbench unblock up --auto --for chatgpt --system-proxy`로 경로를 찾아 브라우저에 연결해요. 모든 서비스를 확인하려면 `ai`를 쓰세요. Windows 설치 프로그램에서는 명령어가 `proxy-workbench-cli`예요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
