---
layout: guide
lang: ko
title: "파일 하나로 암호화된 DNS와 한 줄 Wi-Fi 프록시"
description: "앱 없는 iPhone을 위해 Proxy Workbench가 이미 제공하는 암호화된 DNS 프로파일과 한 줄 자동 Wi-Fi 프록시예요."
entrance: open
order: 14.6
---

# 파일 하나로 암호화된 DNS와 한 줄 Wi-Fi 프록시

[English](iphone-dns-proxy.md)

두 방법 모두 Proxy Workbench에 이미 있고 같은 Wi-Fi의 컴퓨터를 통해 작동해요. 암호화된 DNS 프로파일은 터미널에서 제공하고, 한 줄 Wi-Fi 프록시는 컴퓨터 프로그램 안에 바로 있어요. 둘 다 집 Wi-Fi 밖에서 쓰는 전체 VPN을 대신하지는 못해요.

## 파일 하나로 암호화된 DNS (iOS 14 이상)

`.mobileconfig` 프로파일은 Cloudflare(`cloudflare`), Google(`google`), Quad9(`quad9`), AdGuard(`adguard`)를 통해 DNS 요청을 암호화해요. VPN은 아니에요. 단순한 차단에서 DNS 질의만 숨기며 IP 주소는 바꾸지 않아요([프록시, VPN, Tor, DNS 차이](vpn-proxy-tor-dns.ko.md)).

1. 컴퓨터 터미널에서 다음 명령을 실행하세요.

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   `cloudflare` 대신 `google`, `quad9`, `adguard`를 넣을 수 있어요.
2. 같은 Wi-Fi에서 iPhone 카메라로 QR 코드를 스캔하고 **Safari**로 페이지를 여세요(다른 브라우저는 프로파일을 설치하지 않아요). 컴퓨터 인증서에 대한 경고는 정상이에요. 주소가 맞을 때만 계속하세요.
3. **Download the setting** (설정 다운로드)과 **허용**을 차례로 누르세요.
4. 8분 안에 **설정 → 프로파일이 다운로드됨**을 열고 **설치**를 누르세요([Apple](https://support.apple.com/102400)).

나중에 프로파일을 삭제하려면 **설정 → 일반 → VPN 및 기기 관리**를 열고 **프로파일 제거**를 누르세요([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). 아직 컴퓨터 프로그램 버튼이나 웹사이트의 `.mobileconfig` 직접 다운로드는 없으며 지금은 터미널에서만 작동해요. 자세한 내용: [컴퓨터에서 휴대전화 연결하기](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## Wi-Fi의 한 줄 프록시

iPhone에 앱을 설치하지 않고 Safari와 대부분의 iPhone 앱을 컴퓨터의 Proxy Workbench 연결로 보내요([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 여기서는 프로그램 버튼 이름을 영어로 쓰고 뜻을 괄호 안에 적었습니다.

1. 컴퓨터에서 **Internet** (인터넷)을 열고 **Connect** (연결)를 누른 뒤 **You are connected** (연결됨)가 표시될 때까지 기다리세요.
2. **All ways and settings → Connect a phone, a TV, a console or a router → iPhone → Without apps, over this Wi-Fi** (모든 방법 및 설정 → 휴대전화, TV, 콘솔 또는 라우터 연결 → iPhone → 앱 없이 이 Wi-Fi로)를 누르세요. (터미널: `proxy-workbench unblock share --wifi`.)
3. iPhone에서 QR 코드를 스캔하고 **Copy the address** (주소 복사)를 누르세요.
4. **설정 → Wi-Fi**를 열고 네트워크 옆의 “i”를 누른 다음 맨 아래의 **프록시 구성**을 열고 **자동**을 선택해 **URL**에 주소를 붙여넣고 **저장**을 누르세요.
5. 휴대전화 페이지로 돌아가 **Check** (확인)를 누르세요.

**제한 사항:** 컴퓨터가 같은 Wi-Fi에서 켜져 있는 동안에만 작동해요(근처에 컴퓨터 없이 쓰는 원격 한 줄 프록시는 없어요). 통화, 게임, 메일, 일부 메신저는 컴퓨터를 거치지 않아요. 사용이 끝나면 **프록시 구성**을 다시 **끔**으로 돌리세요. 그렇지 않으면 컴퓨터가 꺼져 있을 때 사이트가 멈춰요. 자세한 내용: [iPhone 연결: 세 가지 방법](phone-iphone.ko.md#2-앱-없이-이-wi-fi로).

컴퓨터가 무료 서버를 사용한다면 모르는 사람들이 서버를 운영하며 어떤 사이트를 여는지 볼 수 있어요. 비밀번호를 입력하거나 은행을 열지 마세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
