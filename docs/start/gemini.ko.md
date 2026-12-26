---
layout: guide
lang: ko
title: "VPN을 켜도 Gemini가 열리지 않아요"
description: "서버 주소, 브라우저 쿠키, Google 계정 국가를 단계별로 확인하세요."
entrance: open
order: 28
---

# VPN을 켜도 Gemini가 열리지 않아요

[English](gemini.md)

VPN을 연결했는데도 Google Gemini에서 내 국가에서는 지원하지 않는다고 나오거나 열리지 않아요.

## 단계별로 확인할 항목

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. 컴퓨터에서는 **All ways and settings** (모든 방법 및 설정)을 연 다음 **For AI services: ChatGPT, Claude, Gemini** (AI 서비스용: ChatGPT, Claude, Gemini)에서 Gemini를 체크하고 **Find a way and connect** (방법을 찾아 연결)를 누르세요([ChatGPT와 다른 AI 서비스](ai-services.ko.md)). Android에서는 **더보기** → **AI 서비스용**을 열고 Gemini를 고르세요.
2. [연결 확인 페이지](https://proxyworkbench.com/vpn-check.ko.html)에서 사이트에 보이는 국가를 확인하고 Google의 [Gemini 지원 국가 목록](https://support.google.com/gemini/answer/13594961)과 비교하세요.
3. 저장된 쿠키 없이 확인하려면 새 시크릿 창에서 `gemini.google.com`을 여세요.
4. Google 계정 국가, 나이 조건, 결제 프로필을 확인하세요. Google은 IP 주소뿐 아니라 계정 연결 국가와 직장, 학교, Family Link 규칙도 확인해요. 영구적으로 이사해서 표시된 국가가 잘못됐다면 [Google 국가 연결 변경 양식](https://policies.google.com/country-association-form)을 확인하세요.
5. Gemini 모바일 앱을 쓴다면 지원 국가 목록이 웹과 다를 수 있으며 Google Play 국가에도 영향을 받을 수 있어요.

무료 공개 서버는 Google에서 자주 차단되거나 확인을 요구해요. 모르는 사람이 운영하는 서버를 통해 Google 비밀번호를 입력하지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)). 평소 로그인해서 쓰려면 [내 서버](own-server.ko.md)나 [내 프록시](own-proxy.ko.md)를 사용하세요.

## 작동하지 않을 때

- 서버가 거부돼요. **Another server** (다른 서버)를 시도하거나 **For AI services** (AI 서비스용)에서 다른 국가를 고르세요.
- 직장, 학교 또는 관리 계정이에요. 위치나 VPN과 관계없이 관리자가 Gemini를 꺼 두었을 수 있어요.
- Google에서 사람인지 확인하라고 해요. 브라우저에서 직접 확인을 완료하세요. Proxy Workbench는 이 과정을 대신 처리하지 않아요.

잘 안 되나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
