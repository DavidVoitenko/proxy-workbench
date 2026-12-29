---
layout: guide
lang: ko
title: "iPhone 홈 화면에 Proxy Workbench 추가하기"
description: "Safari에서 아이콘을 추가하고 국가별 프로필을 가져온 뒤 단축어로 연결하세요. 사이트에 표시되는 국가를 확인하고 오프라인에서도 마지막 결과를 볼 수 있어요."
entrance: open
order: 14.06
---

# iPhone 홈 화면에 Proxy Workbench 추가하기

[English](iphone-home-screen.md)

iPhone이나 iPad의 Safari에서 [Proxy Workbench](https://proxyworkbench.com/my.ko.html)를 열고 **공유 → 홈 화면에 추가**를 누르세요. **웹 앱으로 열기**가 보이면 켜 두세요. **추가**를 누른 다음 인터넷에 연결된 상태에서 새 아이콘을 누르세요.

서버는 저희가 찾아서 확인하고 업데이트해요. VPN은 [SagerNet과 기여자들이 만든 sing-box 앱](https://github.com/SagerNet/sing-box-for-apple)에서 켜요. [GPL 3 이상 라이선스](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE)가 적용돼요. 모르는 사람이 운영하는 무료 서버예요. 운영자는 어떤 사이트에 접속하는지 볼 수 있어요. 비밀번호 입력이나 은행 업무는 피하세요.

## 처음 연결하기

1. **설정하기** 버튼을 누른 다음 [**App Store에서 sing-box 설치**](https://apps.apple.com/app/id6785326793) 버튼을 누르세요. 이미 앱이 있다면 설치는 건너뛰세요.
2. **모든 국가**를 그대로 두거나 **국가 선택** 버튼을 누르세요. **sing-box에 추가** 버튼을 누르고 **열기**를 선택한 다음 가져오기를 승인하세요. sing-box에서 **Import**를 누른 다음 **Create**를 누르세요.
3. 처음에는 sing-box에서 **Install Network Extension**을 누르고 **허용**을 누른 다음 iPhone 암호를 입력하세요. 새 프로필을 선택하고 ▶︎를 누르세요. 설정 페이지에서 **VPN 확인** 버튼을 누르세요.

사이트별로 국가를 선택하거나 광고를 차단하고 싶다면 2단계에서 **모든 국가** 항목을 그대로 두고 **설정을 바꿀 수 있는 프로필** 항목을 선택하세요. 처음에는 선택되어 있지 않아요. 페이지에서 GitHub 목록을 확인한 결과 해당 프로필이 없으면 일반 프로필이 그대로 선택돼요. 체크 표시를 없애면 다시 일반 프로필을 선택할 수 있어요. sing-box에서 [Groups](iphone-auto-switch.ko.md)를 여세요. 이미 두 프로필을 모두 추가했다면 sing-box에서 일반 프로필을 다시 선택하세요.

## 큰 버튼으로 연결하기

1. **단축어** 앱에서 **+** 버튼을 누르고 **sing-box**를 검색하세요. **Start sing-box** 동작을 추가하고 방금 사용한 Proxy Workbench 프로필을 선택하세요.
2. 단축어 이름을 **Proxy Workbench**로 지정하세요. 단축어 앱에서 실행한 다음 sing-box에서 연결 상태를 확인하세요.
3. 저희 웹 앱에서 **한 번에 연결** 항목을 열고 **내 Proxy Workbench 단축어 사용** 옵션을 켜세요. 이제 **연결** 버튼을 누르면 [해당 단축어가 실행돼요](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). iOS에서 확인을 요청할 수 있어요. 옵션을 끄면 **설정하기** 버튼으로 돌아가요. 연결은 sing-box에서 끊으세요.

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift)는 iOS 16 이상에서 사용할 수 있어요. 보이는 동작은 앱과 iOS 버전에 따라 달라요. 이 동작이 없다면 iOS 16.4 이상에서 Apple의 [VPN 설정](https://support.apple.com/en-us/101583) 동작을 사용해 보세요. **연결**과 **sing-box** VPN 구성을 선택하세요. 목록에 없다면 sing-box에서 연결하세요. 가져오기 링크는 프로필만 추가해요.

국가를 바꾸려면 새 프로필을 추가하고 sing-box에서 선택하세요. 단축어에 프로필이 지정되어 있다면 거기서도 새 프로필을 선택하세요.

## 확인 결과 읽는 법

**VPN 확인** 버튼을 누르면 Cloudflare에 내 IP 주소가 어느 국가로 보이는지 물어봐요. 현재 있는 국가와 비교해 보세요. 페이지를 열어 둔 채 다시 확인하면 두 주소도 비교해요. 결과는 참고용이에요. VPN이 현재 있는 국가의 서버를 쓸 수도 있고 프록시도 주소를 바꿀 수 있어요. VPN이 켜졌는지는 iOS와 sing-box에서만 확인할 수 있어요. 더 자세히 알아보려면 [연결 상태를 확인하세요](https://proxyworkbench.com/vpn-check.ko.html).

홈 화면에 추가한 아이콘으로 열고 **홈 화면에 추가** 항목에서 **오프라인용 사본 저장** 옵션을 켜세요. **오프라인에서 사용 가능** 표시가 나올 때까지 기다리세요. 이 페이지, 선택한 프로필 이름, 마지막으로 확인한 국가와 시각, 공개 서버 수가 기기에 저장돼요. IP 주소는 저장되지 않아요. 옵션을 끄면 사본이 삭제돼요. Safari와 홈 화면 아이콘은 설정을 따로 저장할 수 있어요. 오프라인에서는 마지막 확인 결과만 볼 수 있어요.

## 잘 안되나요?

- **같은 국가로 표시되나요?** 지금 계신 국가에 서버가 있을 수 있어요. sing-box에서 프로필과 VPN 스위치를 확인하세요. 다른 국가를 선택하고 **VPN 확인** 버튼을 다시 누르세요.
- **오프라인인가요?** Wi-Fi에 연결하거나 셀룰러 데이터를 켠 뒤 **VPN 확인** 버튼을 누르세요.
- **목록을 업데이트한 지 하루가 넘었나요?** **목록 업데이트** 버튼을 누르고 sing-box에서도 프로필을 업데이트하세요.

1. 가져오지 못하면 **잘 안되나요?** 항목을 열어 주소를 복사하고 sing-box의 새 원격 프로필에 붙여 넣으세요. 이름은 **Proxy Workbench**로 지정하세요.
2. 단축어가 작동하지 않으면 이름과 프로필을 확인하세요. sing-box에서 VPN을 켜 보세요.
3. 국가 목록을 업데이트하고 다른 프로필을 사용해 보세요. [컴퓨터 없이 iPhone에서 VPN 사용하기](iphone-without-computer.ko.md)도 참고하세요.

문제가 해결되지 않았나요? AI에게 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
