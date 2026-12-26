---
layout: guide
lang: ko
title: "iPhone VPN 자동 켜기: 낯선 Wi-Fi와 선택한 앱"
description: "단축어와 요청 시 연결로 iPhone에서 VPN을 자동으로 켜는 방법과 구성 프로파일 생성기가 지원하는 기능을 알려드려요."
entrance: open
order: 14.1
---

# iPhone VPN 자동 켜기: 낯선 Wi-Fi와 선택한 앱

[English](iphone-auto-vpn.md)

컴퓨터가 없어도 Apple의 **단축어** 앱([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios))과 [Karing](https://apps.apple.com/app/id6472431552)을 쓰면 선택한 앱을 열거나 집 Wi-Fi를 벗어날 때 iPhone이 VPN을 자동으로 켤 수 있어요. VPN을 계속 켜 두려면 iOS의 **요청 시 연결**([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web))을 쓰세요.

## 선택한 앱을 열 때

Hiddify는 앱 밖에서 터널을 시작하는 단축어 동작이 없으므로 **Karing**을 사용하세요. iOS가 VPN 구성을 저장하도록 먼저 Karing 안에서 한 번 수동으로 연결하세요.

1. **단축어**를 열고 **자동화** 탭으로 이동하세요.
2. <strong>+</strong>를 누르고 **앱**을 선택하세요.
3. 원하는 앱을 고르고 **열릴 때**를 선택한 채 **즉시 실행**을 고른 뒤 **다음**을 누르세요.
4. **새로운 빈 자동화**를 누르고 **Karing**을 검색해 VPN 전환 동작을 추가한 다음 **ON**을 켜짐으로 두세요.
5. **완료**를 누르세요. 앱을 닫을 때 VPN을 끄려면 **닫힐 때**를 선택하고 스위치를 끔으로 둔 두 번째 자동화를 만드세요.

일부 iOS 버전에서는 Karing의 단축어 토글이 상태를 제대로 바꾸지 못할 수 있어요. 그때는 Karing 안에서 방패 버튼을 직접 누르세요.

## 낯선 Wi-Fi에서

단축어는 알 수 없는 모든 Wi-Fi 대신 지정한 네트워크에서 작동하므로 집 네트워크를 지정하세요.

1. **단축어**에서 **자동화 → + → Wi-Fi** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios))를 여세요.
2. 집 네트워크를 선택하고 연결 해제될 때를 고른 뒤 **즉시 실행**을 선택하고 VPN을 켜는 **Karing** 동작을 추가하세요.
3. 집 네트워크에 연결될 때 **Karing**을 끄는 두 번째 자동화를 만드세요.

VPN을 항상 연결된 상태로 두려면 **설정 → VPN**을 열고 **Karing** 옆의 “i”를 누른 다음 **요청 시 연결**을 켜세요(또는 Karing 안의 **Always keep connected**를 켜세요).

VPN이 계속 혼자 켜져서 끄고 싶다면 [모든 VPN 끄기 또는 삭제하기](turn-off-vpn.ko.md)를 보세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
