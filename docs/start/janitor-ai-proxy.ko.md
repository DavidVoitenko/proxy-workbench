---
layout: guide
lang: ko
title: "Janitor AI 프록시: 네트워크 프록시가 아니라 모델 주소예요"
description: "IP:port 프록시가 Janitor AI Proxy 탭에 맞지 않는 이유와 대신 입력해야 할 내용을 알아보세요."
entrance: open
order: 6.5
---

# Janitor AI 프록시: 네트워크 프록시가 아니라 모델 주소예요

[English](janitor-ai-proxy.md)

“Janitor AI 프록시”를 찾아 `IP:port` 주소를 얻었거나, Proxy Workbench의 `127.0.0.1` 주소를 Janitor AI의 **Proxy** 탭에 붙여 넣었다가 오류가 난 경우예요.

Janitor AI(**API Settings → Proxy**)에서 **Proxy**라는 말은 HTTP나 SOCKS5 네트워크 프록시가 아니라 **OpenAI 호환 AI 모델 API 주소**(예: OpenRouter 같은 모델 서비스의 `https://` URL)를 뜻해요.

1. 네트워크 접속과 모델 URL을 분리해서 생각하세요. Janitor AI 웹사이트 자체가 내 네트워크에서 열리지 않는다면 먼저 Proxy Workbench에서 [버튼 하나로 연결](connect.ko.md)해 브라우저를 연결하세요. Janitor AI 설정에는 `127.0.0.1`이나 네트워크 프록시를 넣지 **마세요**.
2. OpenAI 호환 채팅 완료 API를 제공하는 공식 AI 모델 제공업체(예: [OpenRouter](https://openrouter.ai/) 또는 신뢰하는 다른 서비스)를 골라 계정에서 API 키를 만드세요. 이 키는 비공개로 보관하세요.
3. 제공업체 모델 목록에서 **Model Name** (모델 ID)을 한 글자도 바꾸지 말고 그대로 복사하세요.
4. Janitor AI 채팅에서 메뉴 → **API Settings → Proxy**를 열고 구성을 추가해 아래 내용을 채우세요.
   - **Model Name**: 3단계에서 복사한 정확한 모델 ID.
   - **Proxy URL** (API URL): 제공업체의 채팅 완료 엔드포인트(OpenRouter의 경우: `https://openrouter.ai/api/v1/chat/completions`, 뒤에 다른 문자를 붙이지 마세요).
   - **API Key**: 2단계에서 만든 API 키.
5. **Save Settings**를 누르고 **브라우저 탭을 새로고침**(`F5`)하세요. 새로고침하지 않으면 Janitor AI가 새 설정을 무시할 수 있어요.

## 작동하지 않을 때

- **오류 `401` 또는 `403`.** 앞뒤 공백 없이 API 키를 다시 붙여 넣고, 제공업체 계정에서 활성화돼 있는지 확인하세요.
- **오류 `404` 또는 모델을 찾을 수 없음.** URL이 `/chat/completions`로 끝나는지(OpenRouter 기준) 그리고 모델 ID가 제공업체 페이지와 완전히 일치하는지 확인하세요.
- **오류 `429` (요청 한도 초과).** 무료 모델 등급은 요청 제한이 엄격해요. 잠시 기다리거나 다른 모델 ID를 고르세요.
- **Janitor AI 사이트 자체가 열리지 않아요.** [ChatGPT 및 다른 AI 서비스](ai-services.ko.md)나 [사이트나 메신저가 열리지 않을 때](site-does-not-open.ko.md)를 보세요. 신뢰할 수 없는 무료 프록시로 유료 API 키를 절대 보내지 마세요([안전한가요?](is-it-safe.ko.md)).

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
