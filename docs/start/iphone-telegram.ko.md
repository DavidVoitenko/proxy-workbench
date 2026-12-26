---
layout: guide
lang: ko
title: "Telegram Mini App으로 iPhone 무료 VPN 쓰기"
description: "한 번 눌러 쓰는 iPhone 페이지가 Safari와 Telegram 안에서 어떻게 작동하는지, 왜 VPN 앱보다 Safari가 먼저 열리는지, Telegram이 막혔을 때 대처법을 알려 드려요."
entrance: open
order: 14.8
---

# Telegram Mini App으로 iPhone 무료 VPN 쓰기

[English](iphone-telegram.md)

Telegram 자체는 iPhone에서 VPN을 켤 수 없어요. Apple이 설치된 앱에만 허용하기 때문이에요. 게다가 Telegram은 일반 `http`와 `https` 링크만 열도록 허용하므로 Telegram Mini App이 다른 앱을 직접 실행할 수도 없어요.

우리 [iPhone VPN 페이지](https://proxyworkbench.com/iphone.ko.html)는 별도 서버나 봇 백엔드 없이 Safari에서 바로 열 수도 있고, Telegram Mini App으로도 작동해요.

## 연결 방법

1. [iPhone VPN 페이지](https://proxyworkbench.com/iphone.ko.html)를 여세요(또는 공개된 뒤 Telegram 안의 프로젝트 봇에서 여세요).
2. **Karing**, **Hiddify** 또는 **Happ**를 고르고 아직 없다면 App Store에서 설치하세요.
3. 국가를 선택하거나(본인 국가는 피하세요) **All countries** (모든 국가)로 두세요.
4. **Add to Karing** (Karing에 추가, 또는 선택한 앱)을 누르세요.
   - **Safari**에서는 브라우저가 곧바로 앱을 열지 물어요.
   - **Telegram**에서는 버튼 하나가 있는 Safari가 먼저 열려요. 거기서 **Open** (열기)을 누른 다음 확인 창에서 승인하세요.
5. 앱에서 구독 추가를 확인하고 연결을 누르세요. 처음에는 iPhone이 VPN 구성 허용을 묻는데, **허용**을 누르고 암호를 입력하세요.

앱별 자세한 단계별 스크린샷과 문제 해결은 [컴퓨터 없이 iPhone에서 무료 VPN 쓰기](iphone-without-computer.ko.md), [무료 앱 다섯 가지 표](iphone-apps.ko.md), [iPhone 방법 선택기](iphone.ko.md)를 보세요.

## 안전과 개인정보 보호

- 무료 서버는 낯선 사람이 운영하며 어떤 사이트를 여는지 볼 수 있어요. 그 서버를 통해 비밀번호를 입력하거나 은행 앱을 열지 마세요.
- **앱은 다른 사람들이 만들어요.** App Store에서 개발자 이름을 확인하세요(Karing은 Supernova Nebula LLC, Hiddify는 Holistic Resilience, Happ은 Flyfrog LLC).
- **Telegram에서 아무것도 읽지 않아요.** 이 페이지는 `telegram.org`의 외부 스크립트를 불러오지 않아요. Telegram 안에서 열릴 때 페이지 주소에 포함된 Telegram 실행 데이터(이름, 계정 ID, 언어)를 즉시 지우며, 읽지도 않고 프로젝트로 보내지도 않아요. 다만 페이지와 서버 목록을 불러올 때 다른 웹사이트처럼 GitHub가 내 IP 주소를 볼 수 있어요.

## Telegram이 열리지 않나요?

Telegram 자체가 차단돼 있으면 Mini App을 불러올 수 없어요. Safari에서 바로 [iPhone VPN 페이지](https://proxyworkbench.com/iphone.ko.html)를 열거나, 무료 SOCKS5 프록시와 컴퓨터 로컬 브리지가 안내된 [작동하는 무료 Telegram 프록시](free-telegram-proxy.ko.md)를 보세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
