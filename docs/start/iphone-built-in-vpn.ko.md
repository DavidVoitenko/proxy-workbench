---
layout: guide
lang: ko
title: "iPhone 기본 VPN: 가능한 것과 불가능한 것"
description: "iPhone 설정에서 내 IKEv2 서버는 되지만 VLESS, WireGuard, 공개 서버 목록은 안 되는 이유예요."
entrance: open
order: 14.9
---

# iPhone 기본 VPN: 가능한 것과 불가능한 것

[English](iphone-built-in-vpn.md)

App Store에서 앱을 설치하지 않고 Apple의 기본 **설정 → VPN**이나 `.mobileconfig` 프로파일만으로 iPhone에서 VPN을 쓰고 싶을 때 참고하세요.

## VPN Gate

모르는 사람들이 서버를 운영합니다. 방문하는 사이트 주소를 보고 기록할 수 있습니다. L2TP/IPsec은 오래된 암호화 방식과 누구나 아는 공유 키를 사용합니다.

[앱과 App Store 없이 사용하기](https://proxyworkbench.com/iphone.ko.html#builtin) · 마지막 확인 결과 보기

확인 날짜를 보세요. 목록은 자동으로 갱신되지 않습니다. Safari에서 프로파일을 다운로드하고 열어 허용을 탭하세요. 설정에서 다운로드된 프로파일을 여세요. 서명이 없으므로 설치 전에 VPN Gate 연결만 있고 인증서나 기기 관리 항목이 없는지 확인하세요.

일반 → VPN 및 기기 관리 → VPN에서 서버를 선택하고 VPN을 켜세요. 연결이 끊기면 데이터가 VPN을 거치지 않을 수 있습니다. 다른 서버를 직접 선택하세요. 모두 지우려면 Proxy Workbench · VPN Gate를 열고 프로파일 제거를 탭하세요.

[VPN Gate](https://www.vpngate.net/en/)에서 L2TP/IPsec 서버를 고르고 운영자의 이용 조건을 확인하세요. VPN 목록에서 L2TP 구성을 추가하고 서버 주소와 [로그인 정보](https://www.vpngate.net/en/howto_l2tp.aspx)를 입력하세요. 모든 트래픽을 VPN으로 보낼지 선택하고 저장하세요.

## IKEv2

[Apple 기기용 개인 IKEv2 서버 설정](iphone-own-server.ko.md)

**휴대전화 및 기타 기기 → iPhone 및 Apple TV → 내장 VPN**

내 서버가 있다면 내장 VPN을 추천해요. 설정 후에는 이 컴퓨터가 필요 없어요. 본인 서버에서 받은 프로필만 사용하고 설치 전에 주소와 인증서를 확인하세요. 256 KB 이하의 XML 형식 IKEv2 프로필을 선택하세요.

**QR 코드 보기** · 홈 네트워크에서 5분 이내에 한 번만 다운로드. 코드를 다른 사람에게 보여 주지 마세요. 같은 네트워크에서 Safari로 여세요. 경고가 표시되면 주소와 인증서 지문을 대조하세요. 다운로드를 허용한 뒤 8분 이내에 설정 → 프로파일이 다운로드됨 → 설치를 선택하세요.

**다운로드 취소** · [sing-box](iphone-auto-switch.ko.md)

- **가능한 것:** **내 IKEv2 서버**(예: strongSwan)에 직접 입력하거나 `.mobileconfig` 프로파일로 연결할 수 있어요. 최신 암호화(예: AES-256-GCM 및 SHA2-256), 아이디와 비밀번호(EAP), 인증서 또는 공유 비밀키, MOBIKE, 요청 시 연결 규칙을 지원해요. 또한 iPhone은 암호화된 DNS용 `.mobileconfig` 프로파일(`proxy-workbench unblock share --dns`)도 받지만, DNS만으로는 VPN이 아니에요.
- **불가능한 것:** Apple 기본 클라이언트는 `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC`, `WireGuard`를 지원하지 않아요.

1. 이미 내 IKEv2 서버를 운영 중이라면 **설정 → 일반 → VPN 및 기기 관리 → VPN → VPN 구성 추가**를 열고 **IKEv2**를 선택한 뒤 서버, 원격 ID, 로컬 ID와 로그인 정보 또는 인증서를 입력하고 켜세요.
2. IKEv2 서버가 `.mobileconfig` 파일을 제공한다면 **Safari**에서 열고(다른 브라우저는 파일만 저장해요) **허용**을 누른 뒤 8분 안에 **설정 → 프로파일이 다운로드됨 → 설치**를 여세요([Apple](https://support.apple.com/102400)).
3. 컴퓨터 없이 iPhone에서 공개 서버 목록이나 VLESS, Trojan, Shadowsocks, WireGuard 키를 쓰려면 대신 App Store에서 무료 앱 하나를 설치하세요. [내 iPhone에 맞는 방법 하나](iphone.ko.md)와 [iPhone용 무료 앱 다섯 가지](iphone-apps.ko.md)를 보세요.
4. 앱을 설치할 수 없고 같은 Wi-Fi에 컴퓨터가 있다면 한 줄 Wi-Fi 프록시나 암호화된 DNS 프로파일을 사용하세요. [암호화된 DNS와 Wi-Fi 프록시](iphone-dns-proxy.ko.md)를 보세요.

## 작동하지 않을 때

- **기본 IKEv2가 연결 중 상태에서 멈추거나 끊겨요.** 네트워크가 IKEv2(UDP 500/4500)를 막고 있거나 서버가 최신 iOS에서 제거된 구형 암호를 쓰고 있을 수 있어요. [Hiddify 또는 Karing](iphone.ko.md)에서 위장 프로토콜로 바꿔 보세요.
- **다운로드한 `.mobileconfig`가 사라졌어요.** 8분 안에 **설정 → 프로파일이 다운로드됨**에서 설치하세요. 오래된 프로파일은 **설정 → 일반 → VPN 및 기기 관리**에서 지울 수 있어요.
- **iPhone에 어떤 방법이 맞는지 모르겠어요.** [내 iPhone에 맞는 방법 하나](iphone.ko.md)에서 짧은 질문 세 개에 답해 보세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
