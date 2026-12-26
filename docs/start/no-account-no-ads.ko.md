---
layout: guide
lang: ko
title: "가입, 광고, 신분증 없는 VPN"
description: "Proxy Workbench는 계정이 필요 없고 광고가 없으며 여권, 이메일, 전화번호를 요구하지 않습니다. 연결 단계와 확인할 점을 알아보세요."
entrance: open
order: 4.2
---

# 가입, 광고, 신분증 없는 VPN

[English](no-account-no-ads.md)

Proxy Workbench와 **Workbench VPN**은 가입이 필요 없고 광고를 보여 주지 않으며 신분증, 이메일, 전화번호, 은행 카드, 연령 확인을 요구하지 않아요. 앱을 다운로드해 열고 **Connect** (연결)를 누르기만 하면 돼요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ko.html">Proxy Workbench 다운로드</a></p>

## 가입 없이 연결하는 방법

1. [다운로드 페이지](https://proxyworkbench.com/download.ko.html)에서 컴퓨터용 Proxy Workbench 또는 Android용 **Workbench VPN**을 내려받으세요. Windows와 Mac에서는 먼저 SHA-256 체크섬을 확인하세요([다운로드 경고](../program/download-warnings.md#if-your-system-warns-about-a-download)).
2. 앱을 바로 여세요. 가입 화면, 이메일 입력란, 결제 단계가 없어요.
3. **Connect** (연결, Android에서는 **연결**)를 누르세요. 무료 서버에 대한 첫 안내를 읽고 **Got it, connect** (알겠어요, 연결)를 누르거나 건너뛰려면 **Only without other people’s servers** (다른 사람의 서버 없이만)를 선택하세요.
4. **You are connected** (연결됨, Android에서는 **연결됨**)가 나올 때까지 기다리세요. 다 쓰면 **Disconnect** (연결 끊기)를 누르세요.

iPhone이나 iPad는 [컴퓨터 없이 iPhone에서 무료 VPN 사용하기](iphone-without-computer.ko.md)를 확인하세요. 데스크톱 프로그램을 설치하지 않고 브라우저에서만 쓰려면 [브라우저 확장 프로그램](extension.ko.md)을 보세요.

## 여기서는 이렇게 작동해요

- **계정 없음.** 사용자 프로필, 로그인, 자체 서버가 없어요.
- **광고 및 추적 없음.** 배너, 광고 네트워크, 사용 통계, 자동 오류 보고서가 없어요. 앱이 접속하는 모든 주소는 [개인정보 처리방침](../privacy.md)에 나와 있어요.
- **서류 없음.** 여권, 신분증, 전화번호, 이메일, 결제 수단을 절대 요구하지 않아요.
- **공개 코드와 검증된 파일.** 소스 코드가 공개되어 있으며(컴퓨터용 [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE), Android용 [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE)) SHA-256 릴리스 체크섬을 제공해요.

## 무료 VPN에서 확인해야 할 것

- **왜 무료인가요?** 서버에는 비용이 들어요. 앱이 광고, 방문 기록 판매, 유료 요금제로 수익을 내는지 확인하세요. Proxy Workbench는 유료 서버군을 운영하는 대신 제3자 서버의 공개 목록을 읽어요.
- **앱 권한.** Android의 **Workbench VPN**은 VPN 권한, QR 코드용 카메라 권한, 자체 업데이트 권한만 요청해요([권한 안내서](android-permissions.ko.md)).
- **깔끔한 종료와 소유권.** [VPN을 깔끔하게 끄거나 제거](turn-off-vpn.ko.md)할 수 있고, 신뢰가 필요할 때 언제든 [내 서버](own-server.ko.md)로 바꿀 수 있는 오픈 소스 도구를 선택하세요.

## 광고나 계정 없이 왜 무료인가요?

Proxy Workbench는 제3자 서버와 프록시의 공개 목록이나 내 키로 연결해 주는 오픈 소스 프로그램이에요. 구독도, 광고 네트워크도, 운영해야 할 사용자 계정도 없어요.

## 가입하지 않으면 보이지 않게 되나요?

아니요. 무료 서버를 운영하는 사람은 여전히 내 IP 주소와 내가 여는 사이트 이름을 볼 수 있어요. 낯선 사람의 서버에서는 비밀번호를 입력하거나 온라인 뱅킹을 열거나 문서를 보내지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)).

## 휴대전화에서도 계정 없이 쓸 수 있나요?

네. Android 10 이상에서 다운로드 페이지의 **Workbench VPN**을 설치하면 프로필을 만들지 않고 탭 한 번으로 연결할 수 있어요([Android 안내서](phone-android.ko.md)).

## 작동하지 않을 때

- **시스템이 서명되지 않은 다운로드라고 경고해요.** 열기 전에 다운로드 페이지의 SHA-256을 비교하세요([자세히 보기](../program/download-warnings.md#if-your-system-warns-about-a-download)).
- **응답하는 무료 서버가 없어요.** **Try again** (다시 시도)을 누르거나 다른 국가를 시도하거나 [작동하지 않을 때](it-does-not-work.ko.md)를 읽으세요.
- **은행 업무나 계정 로그인이 필요해요.** 무료 서버는 낯선 사람 소유예요. 대신 [내 서버](own-server.ko.md)를 사용하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
