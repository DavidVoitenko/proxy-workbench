---
layout: guide
lang: ko
title: "언론인을 위한 안내"
description: "VPN이 무엇을 보호하고 무엇을 숨기지 못하며, 언제 대신 Tor Browser를 써야 하는지 알아보세요."
entrance: open
order: 4.3
---

# 언론인을 위한 안내

[English](for-journalists.md)

민감한 취재원이나 차단된 사이트를 다루고 있어 VPN이 무엇을 보호하고 무엇을 드러내며, 언제 Tor가 필요한지 알아야 할 때 읽어 보세요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. 모든 VPN의 한계를 알아 두세요. VPN은 신뢰 대상을 인터넷 제공업체에서 서버 운영자로 옮길 뿐이에요. 취재원, 초안, 계정, 비밀번호에는 낯선 사람의 무료 서버를 절대 쓰지 마세요([안전한가요?](is-it-safe.ko.md)). 인터넷 제공업체는 여전히 VPN 사용 사실을 알아챌 수 있고, 로그인한 사이트는 계정을 그대로 알아요.
2. 일상 작업에는 내 서버나 2단계 경유를 쓰세요. 가급적 [내 서버](own-server.ko.md)를 쓰세요. 어느 한 서버도 내 주소와 방문 사이트를 동시에 보지 않게 하려면 **이중** 또는 **봉인** 보호(데스크톱: **Internet → All ways and settings → Protection: usual, sealed, double or Tor** (인터넷 → 모든 방법 및 설정 → 보호: 일반, 봉인 또는 이중), Android: **더보기 → 보호**, 자세한 내용: [이중 보호](../vpn/double-protection.md))를 선택하고 킬 스위치가 있는 **Entire computer** (전체 컴퓨터)를 켜세요([VPN을 거칠 항목 선택](whole-computer.ko.md)).
3. 신원이나 취재원을 보호하려면 Tor Browser를 쓰세요. 일반 브라우저는 VPN이나 앱의 **Through Tor** (Tor 경유) 경로를 써도 쿠키와 지문이 노출돼요. 공식 [Tor Browser](https://www.torproject.org/download/)를 내려받고 [Tor Browser 설명서](https://tb-manual.torproject.org/)를 읽어 보세요. 빠른 방법이 실패할 때 Proxy Workbench도 브리지를 쓰는 **Through Tor** (Tor 경유)를 쓸 수 있지만([Tor와 WARP](../vpn/tor-and-warp.md)), 네트워크에서 Tor 사용 사실을 알아챌 수는 있어요.
4. VPN 아이콘 자체가 위험하면 휴대전화에서 덜 드러나게 하세요. Android에서 **더보기 → 눈에 띄지 않는 앱**을 열면 중립적인 아이콘과 이름(계산기, 메모, 날씨, 시계), 앱 잠금, **모두 지우기**를 쓸 수 있어요. 그래도 Android 시스템 설정에는 실제 이름이 보이고 연결 중에는 상태 표시줄에 VPN 아이콘이 표시돼요.
5. 다운로드가 막혔을 때는 오프라인으로 앱을 공유하세요. 로컬 Wi-Fi나 USB 메모리의 암호화된 `.pwopen` 파일 절차를 따르세요([인터넷 없이 앱 전달하기](without-internet.ko.md)).

## 문제가 생겼을 때

민감한 데이터 전송을 멈추세요. 게시물과 별표가 계정 이름 옆에 공개되므로 GitHub에는 민감한 내용을 공개로 올리지 마세요. 낯선 사람의 서버에서 로그인 정보를 입력했거나 [인증서 경고](certificate-error.ko.md)를 봤다면 [안전한가요?](is-it-safe.ko.md)의 복구 단계를 따르세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
