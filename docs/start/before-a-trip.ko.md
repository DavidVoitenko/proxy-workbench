---
layout: guide
lang: ko
title: "여행 전 준비하기"
description: "평소 인터넷이 잘 될 때 앱, 예비 서버, 오프라인 파일을 미리 저장해 두세요."
entrance: open
order: 35
---

# 여행 전 준비하기

[English](before-a-trip.md)

다운로드 페이지나 평소 쓰던 서버가 막힐 수 있는 곳으로 여행을 떠나기 전에 앱과 작동하는 서버를 미리 준비해 두고 싶을 때 사용해요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. 평소 인터넷이 될 때 컴퓨터와 Android 휴대전화의 Proxy Workbench를 업데이트하세요. [다운로드 페이지](https://proxyworkbench.com/download.ko.html)에서 설치 파일을 받아 USB나 휴대전화에 저장하고 [체크섬을 비교하세요](../program/download-warnings.md).
2. **Internet → Country** (인터넷 → 국가)를 열고(Android에서는 **국가**) 필요할 만한 국가 몇 곳을 확인하세요. 작동하는 서버에 별표를 눌러 두면 앱이 먼저 시도해요([국가 선택하기](choose-country.ko.md)).
3. 일반 Wi-Fi에서 예비 서버를 모아 두세요. **All ways and settings → Find out why a site does not open** (모든 방법 및 설정 → 사이트가 열리지 않는 이유 알아보기)을 열고 **Prepare** (준비하기)를 누르세요(Android에서는 **제한된 네트워크** 섹션에서 **준비하기**를 누르세요). 앱이 작동하는 서버를 미리 저장해 둬요([허용된 사이트만 열릴 때](allowed-sites-only.ko.md)).
4. 내 서버가 있다면 **I have my own proxy** (내 프록시가 있어요)에서 추가하고 연결되는지 확인하세요([내 서버 연결하기](i-have-a-key.ko.md)). 무료 서버는 자주 바뀌며 비밀번호나 은행 업무에는 안전하지 않아요.
5. **All ways and settings → Share the app → GitHub does not open? → Give it without internet → Make a file** (모든 방법 및 설정 → 앱 공유 → GitHub가 열리지 않나요? → 인터넷 없이 전달하기 → 파일 만들기)에서 오프라인 `.pwopen` 백업 파일을 만들고 비밀번호는 종이에 따로 적어 두세요([인터넷 없이 앱 전달하기](without-internet.ko.md)).
6. 카페나 호텔 Wi-Fi에서 자동 보호를 원하면 **All ways and settings → Unfamiliar networks** (모든 방법 및 설정 → 낯선 네트워크)를 열고 **Turn the VPN on in networks I have not marked as mine** (내가 내 네트워크로 표시하지 않은 네트워크에서 VPN 켜기)을 켜세요. 여행 전에 현지 규칙도 확인하세요([내 지역에서 VPN이 합법인가요?](is-vpn-legal.ko.md)).

Proxy Workbench는 아직 특정 국가용 원클릭 여행 팩을 만들어 주지 않으므로 이 단계로 필요한 항목을 직접 모아 둬요.

## 작동하지 않을 때

- **예비 서버가 비었거나 오래됐어요.** 떠나기 전 일반 Wi-Fi에서 **Prepare** (준비하기)를 다시 실행하고, 무료 서버를 쓸 계획이면 한 번 허용해 주세요.
- **도착 후 다운로드 페이지가 열리지 않아요.** USB나 `.pwopen` 파일로 설치하거나, 다른 기기에서 Wi-Fi로 앱을 전달하세요([인터넷 없이 앱 전달하기](without-internet.ko.md)).
- **여행지에서 VPN 사용을 제한해요.** 먼저 현지 법률을 확인하고 필요한 곳에서는 앱을 꺼 두세요([내 지역에서 VPN이 합법인가요?](is-vpn-legal.ko.md)).

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
