---
layout: guide
lang: ko
title: "구형 iPhone: 내 iOS 버전에 설치되는 무료 앱"
description: "iOS 버전별 무료 App Store 앱 표와 iOS 12, 13, 14를 쓰는 iPhone에서 연결하는 방법이에요."
entrance: open
order: 14.2
---

# 구형 iPhone: 내 iOS 버전에 설치되는 무료 앱

[English](iphone-old.md)

**설정 → 일반 → 정보** ([Apple](https://support.apple.com/109065))에서 iOS 버전을 확인하세요. iOS 15 이상에서는 주요 무료 App Store 앱 5가지가 모두 바로 설치돼요. iOS 12–14에서는 [Fair VPN](https://apps.apple.com/app/id1533873488), [OneClick](https://apps.apple.com/app/id1545555197)을 쓰거나, iPhone에 앱 없이 집 Wi-Fi의 컴퓨터를 통해 연결하세요.

| iOS 버전 | 무료 앱 (개발자) | 알아둘 점 |
| --- | --- | --- |
| iOS 15.5 이상 | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) 및 모든 iOS 15.0 앱 | [서버 페이지](https://proxyworkbench.com/servers.ko.html)에 한 번 눌러 추가하는 **Hiddify** 버튼이 있어요 |
| iOS 15.0 이상 | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC), [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.), [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | [서버 페이지](https://proxyworkbench.com/servers.ko.html)의 구독 링크를 붙여넣으세요. [다섯 가지 앱 비교표](iphone-apps.ko.md)를 보세요 |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD), [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick은 Shadowsocks, Trojan, VMess를 지원해요. [암호화된 DNS 프로파일](iphone-dns-proxy.ko.md)도 작동해요([Apple](https://support.apple.com/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.), [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1은 암호화된 DNS와 WARP를 제공하지만 엄격한 네트워크에서는 차단될 수 있어요 |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | VLESS, VMess, Trojan, Shadowsocks를 지원해요 |

최소 iOS 버전과 무료 여부는 App Store(`itunes.apple.com/lookup`)로 확인했어요.

## iOS 12–14에서 할 일

1. [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) 또는 [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+)을 설치하세요. 앱 이용 가능 여부는 Apple 계정의 국가에 따라 달라요.
2. [서버 페이지](https://proxyworkbench.com/servers.ko.html)를 열고 현재 있는 국가를 제외한 국가의 링크를 복사하거나 내 서버 키를 붙여넣으세요. 구형 앱은 최신 프로토콜(REALITY, Hysteria2 등)을 건너뛸 수 있으니 일반 VLESS, VMess, Trojan, Shadowsocks 항목이나 내 서버를 선택하세요.
3. iPhone에 설치되는 앱이 없다면 컴퓨터에서 **Without apps, over this Wi-Fi** (앱 없이 이 Wi-Fi로)를 쓰거나([안내](phone-iphone.ko.md#2-앱-없이-이-wi-fi로)) Linux [홈 게이트웨이](home-gateway.ko.md)를 쓰세요. 둘 다 Wi-Fi가 되는 모든 iOS 버전에서 작동해요.

이 앱들은 다른 사람이 만들며 이 프로젝트가 관리하지 않아요. 유료 가짜 앱을 설치하지 않도록 App Store에서 개발자 이름을 확인하세요.

무료 서버는 모르는 사람들이 운영하며 어떤 사이트를 여는지 볼 수 있어요. 비밀번호를 입력하거나 은행을 열지 마세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
