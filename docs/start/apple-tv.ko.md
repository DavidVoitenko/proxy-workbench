---
layout: guide
lang: ko
title: "VPN으로 Apple TV 사용하기"
description: "tvOS 17 이상 Apple TV에서 무료 App Store 앱으로 내 서버 VPN을 설정하거나, 앱 설치 없이 Linux 홈 게이트웨이를 사용하세요."
entrance: open
order: 20.8
---

# VPN으로 Apple TV 사용하기

[English](apple-tv.md)

저희 앱은 Apple TV에서 실행되지 않아요. 크게 두 가지 방법이 있어요. Apple TV(tvOS 17 이상)에 무료 타사 VPN 앱을 설치해 내 서버나 공개 목록을 추가하거나, Apple TV에 아무것도 설치하지 않고 유선 Linux 컴퓨터에서 [홈 게이트웨이](home-gateway.ko.md)를 실행하면 돼요.

## 1. Apple TV용 무료 App Store 앱 (tvOS 17 이상)

[tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes)부터 Apple TV HD와 Apple TV 4K는 네이티브 VPN 앱을 지원해요. 다음 클라이언트 앱들은 App Store에서 무료이며 인앱 결제가 없어요(미국 스토어 기준 확인, 본 프로젝트 외부에서 제작되며 사용 가능 여부는 Apple 계정 국가에 따라 달라져요):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), 개발자 Supernova Nebula LLC, tvOS 17.0 이상).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), 개발자 Flyfrog LLC, tvOS 17.6 이상).

단계:

1. Apple TV에서 App Store를 열고 **Karing** 또는 **Happ - Proxy Utility for TV**를 설치하세요. 유사 앱을 설치하지 않도록 개발자 이름을 확인하세요.
2. [내 서버](i-have-a-key.ko.md) 링크를 준비하거나 [서버 페이지](https://proxyworkbench.com/servers.ko.html)에서 국가 목록 링크를 복사하세요.
3. 앱의 가져오기 화면 안내(휴대전화 또는 웹 주소)에 따라 Apple TV에 링크를 추가하세요.
4. 연결을 시작하고 tvOS VPN 권한 요청을 허용하세요.

공개 목록의 무료 서버는 낯선 사람이 운영하며 어떤 사이트가 열리는지 볼 수 있어요. 민감한 계정이나 은행 서비스에는 로그인하지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)).

## 2. Linux 홈 게이트웨이 (Apple TV에 앱 설치 없음)

구형 모델을 포함한 모든 Apple TV에서 공유기 설정을 바꾸지 않고 쓸 수 있어요. 공유기에 이더넷 케이블로 연결되고 Docker가 실행 중인 상시 가동 Linux 컴퓨터가 필요해요. 먼저 [내 환경에 맞는지](home-gateway.ko.md#내-환경에-맞을까요) 확인하세요.

1. 컨테이너를 시작하고 [집 전체 VPN](home-gateway.ko.md#설정) 안내의 `steps` 명령을 실행하세요.
2. Apple TV에서 **설정 → 네트워크**를 열고 **Wi-Fi** 또는 **이더넷** 연결을 선택하세요.
3. **IP 구성**을 열고 **수동**을 선택한 다음 `steps`가 보여 준 기기 IP 주소, 서브넷 마스크, 라우터(컨테이너 주소)를 입력하세요.
4. **DNS 구성**을 열고 **수동**을 선택한 다음 컨테이너 주소를 입력하세요.
5. 트래픽이 IPv4 전용 게이트웨이를 우회하지 않도록 공유기 설정에서 IPv6를 끄세요([IPv6 확인](home-gateway.ko.md#ipv6-확인하기)).

Apple TV를 일반 인터넷으로 되돌리려면 **IP 구성**과 **DNS 구성**을 다시 **자동**으로 바꾸세요.

## 다른 방법

- **AirPlay 전체 화면 미러링:** Mac, iPhone, iPad에서 VPN을 켜고 전체 화면을 Apple TV로 미러링하세요([Apple AirPlay](https://support.apple.com/en-us/102661)). 동영상 플레이어 안의 AirPlay 버튼은 Apple TV가 영상을 직접 받기 때문에 VPN을 건너뛰어요.
- **HDMI 케이블 또는 공유기:** 컴퓨터를 HDMI로 연결하거나 [내 서버로 공유기](tv-console-router.ko.md#for-experienced-people-a-router)를 설정하세요.

일반 가정용 Apple TV 모델의 Wi-Fi 설정에는 수동 프록시 메뉴가 없어요. tvOS의 수동 프록시는 MDM 구성 프로필이 필요해요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
