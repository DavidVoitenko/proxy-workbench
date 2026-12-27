---
layout: guide
lang: ko
title: "스크립트, AI 에이전트 또는 n8n 연결하기"
description: "로컬 주소에서 작동하는 프록시를 받아오고 더 많은 기능을 연결하는 알맞은 방법을 고르세요."
entrance: proxies
order: 23
---

# 스크립트, AI 에이전트 또는 n8n 연결하기

[English](api-mcp-n8n.md)

이 페이지는 스크립트를 작성하거나 자동화를 만드는 분을 위한 안내예요. 스크립트가 내 컴퓨터에 있는 앱에 요청해서 작동하는 프록시를 받아요. 외부 네트워크에는 아무것도 열리지 않아요.

먼저 [무료 프록시 찾기](find-free-proxies.ko.md) 또는 [내 목록 확인하기](check-my-list.ko.md)를 진행하세요. 무료 프록시는 낯선 사람이 운영하므로 비밀번호나 개인 데이터를 보내지 마세요.

**필요한 버튼: Copy (복사)**

## 사용 방법

1. Proxy Workbench를 열고 왼쪽에서 **Gateway** (게이트웨이)를 선택하세요.
2. **More settings** (추가 설정)를 여세요. 페이지 아래쪽에서 **API for your programs:** (프로그램용 API:) 줄을 찾고 **Copy** (복사)를 누르세요.
3. 복사한 주소를 브라우저에 붙여 넣으세요. 작동하는 프록시 하나가 보여요. 페이지를 새로 고침하면 다른 프록시를 받아요.
4. 스크립트에서도 같은 주소를 사용하세요:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: Copy 버튼이 있는 API for your programs 줄 -->

## 더 많은 기능이 필요할 때

- **프로그램에서 확인을 시작하고 결과 읽기.** 위쪽의 **Advanced mode** (고급 모드)를 켜고 **API Keys** (API 키)를 연 다음 **Issue the first key** (첫 키 발급)를 누르세요. 비밀 값은 한 번만 표시돼요. 그다음 [API 안내](../automation/api.md)를 따라 하세요.
- **AI 에이전트.** 로컬 MCP 서버가 작동 중인 프록시 수와 확인 진행 상황을 알려 줘요. 더 허용하기 전까지는 읽기만 가능해요. [MCP 안내](../automation/mcp-status.md)
- **n8n.** 직접 운영하는 n8n 서버에 커뮤니티 노드 `n8n-nodes-proxy-workbench`를 설치하세요. [n8n 안내](../automation/n8n.md)

## 작동하지 않을 때

- **브라우저에 프록시 대신 오류가 나와요.** 지금 사용 가능한 SOCKS5 프록시가 없을 수 있어요. 주소에서 `socks5`를 `all`로 바꾸거나 다시 검색하세요.
- **브라우저가 주소를 열지 못해요.** Proxy Workbench가 같은 컴퓨터에서 실행 중이어야 해요. 앱에 표시된 포트와 비교해 보세요.
- **API가 403을 반환해요.** 키에 필요한 권한이 없어요. 해당 권한이 있는 새 키를 발급하세요.
- **Docker를 사용 중이에요.** 컨테이너 안에서 `127.0.0.1`은 컨테이너 자신을 가리켜요. [Docker 안내](../automation/docker.md)를 확인하세요.
- **왼쪽 메뉴 이름이 달라요.** **Advanced mode** (고급 모드)가 켜져 있어요. 위쪽의 해당 버튼을 눌러 이 페이지에서 설명하는 기본 화면으로 돌아가세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
