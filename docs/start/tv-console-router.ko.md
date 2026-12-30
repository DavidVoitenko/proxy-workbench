---
layout: guide
lang: ko
title: "TV, 콘솔 또는 공유기"
description: "텔레비전, PlayStation, Switch, Xbox, Apple TV 또는 집 전체에 VPN을 연결하세요."
entrance: open
order: 16
---

# TV, 콘솔 또는 공유기

[English](tv-console-router.md)

콘솔이나 TV에는 VPN을 항상 설치할 수는 없어요. 프록시는 웹 트래픽을 VPN으로 전달하는 휴대전화나 컴퓨터의 주소예요. 컴퓨터, Android 휴대전화 또는 공유기를 이용할 수 있어요. 내 기기를 찾아보세요.

| 기기 | 도움이 되는 방법 | 컴퓨터를 계속 켜 두어야 하나요? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.ko.md), [Nintendo Switch 및 Switch 2](nintendo-switch.ko.md), 프록시 설정이 있는 TV | Android 휴대전화나 컴퓨터의 주소와 포트 | 예 (또는 휴대전화) |
| [Android 10 미만 휴대전화](#old-phone) | 컴퓨터의 주소와 포트 | 예 |
| [Android TV, Google TV, 셋톱박스, Fire TV](android-tv.ko.md) | TV에 직접 설치하는 우리 앱 | 아니요 |
| [Xbox (Series X, Series S, One)](xbox.ko.md) | Windows 핫스팟, Windows의 유선 LAN 케이블, 공유기 또는 [유선 Linux 게이트웨이](home-gateway.ko.md) | 예, 또는 공유기 / Linux |
| [Apple TV (tvOS)](apple-tv.ko.md) | 무료 App Store 앱(tvOS 17+), [유선 Linux 게이트웨이](home-gateway.ko.md), 공유기, AirPlay 미러링 또는 HDMI | 아니요 (앱/공유기) / Linux |
| [Android가 없는 TV (Samsung, LG)](tv-samsung-lg.ko.md) | HDMI 케이블, 전체 화면 미러링, 공유기 또는 [유선 Linux 게이트웨이](home-gateway.ko.md) (프록시는 드문 모델에서만 가능) | 예, 또는 공유기 / Linux |
| 집 안의 모든 기기 | 공유기와 내 서버, 또는 [유선 Linux 게이트웨이](home-gateway.ko.md) | 아니요 (공유기) / Linux |

기기별 짧은 안내: [PlayStation](playstation.ko.md) · [Nintendo Switch](nintendo-switch.ko.md) · [Xbox](xbox.ko.md) · [Apple TV](apple-tv.ko.md) · [Android TV, Fire TV, Apple TV, Samsung 및 LG](android-tv.ko.md) · [집 전체 VPN](home-gateway.ko.md) · [내 TV에 맞는 방법](tv-brands.ko.md) · [Fire TV Stick](fire-tv.ko.md) · [Samsung 및 LG](tv-samsung-lg.ko.md).

## PlayStation, Nintendo Switch, 프록시 설정이 있는 TV (컴퓨터에서)

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (연결)를 누르세요.
2. **All ways and settings → Connect a phone, a TV, a console or a router** (모든 방법 및 설정 → 휴대전화, TV, 콘솔 또는 공유기 연결)를 누른 다음 **TV and console** (TV 및 콘솔), **Console, or a TV with a proxy setting** (프록시 설정이 있는 콘솔 또는 TV)을 차례로 누르세요.
3. **Show the address and the port** (주소와 포트 보기)를 누르세요. 해당 페이지에 **Address** (주소)와 **Port** (포트)가 표시돼요(보통 포트 `8888`, `8080` 또는 `3128`). 비밀번호 없는 공용 Wi-Fi에서는 다른 사람들과 네트워크를 함께 쓰기 때문에 앱이 먼저 확인해요.
4. 콘솔이나 TV에서 네트워크 설정을 열고 집 네트워크를 선택한 다음 프록시 서버를 켜고 이 주소와 포트를 입력하세요. 이름과 비밀번호는 비워 두세요.
5. 콘솔에서 인터넷 연결 테스트를 시작하세요. 처음에는 실패할 수 있어요. 컴퓨터가 내 기기가 맞는지 물어보면 **Yes, allow** (허용)를 누르세요.
6. 콘솔에서 테스트를 한 번 더 시작하세요.

컴퓨터에 기기 옆으로 **It works through this computer.** (이 컴퓨터를 통해 작동 중입니다.)가 표시돼요. 최대 8대의 기기를 동시에 연결할 수 있으며, 재시작 후에도 같은 집 네트워크에서는 허용 상태가 유지돼요. 중지하려면 기기 옆의 **Remove** (제거) 또는 **Turn off for all** (모두 끄기)을 누르세요. 기기는 인터넷에만 접속할 수 있고, 컴퓨터 자체나 다른 집 네트워크 기기에는 접근하지 못해요.

스토어, 동영상, 다운로드가 컴퓨터를 거쳐 가요. 온라인 게임은 대부분 프록시를 우회하므로 공유기가 필요해요. 컴퓨터를 끌 때는 콘솔에서도 프록시를 끄세요. 그렇지 않으면 콘솔에서 인터넷이 되지 않아요.

<a id="old-phone"></a>

## Android 10 미만 휴대전화

1. 위의 컴퓨터 단계 1~3을 따라 **Address** (주소)와 **Port** (포트)를 확인하세요.
2. 휴대전화에서 **설정 → Wi-Fi** (또는 **네트워크 및 인터넷 → Wi-Fi**)를 여세요. 집 Wi-Fi 네트워크를 길게 누르거나 설정 아이콘을 눌러 **네트워크 수정**을 선택하세요.
3. **고급 옵션**을 열고 **프록시**를 **수동**으로 바꾼 다음 컴퓨터에 표시된 **주소**와 **포트**를 입력하고 **저장**을 누르세요.
4. 휴대전화 브라우저에서 페이지를 여세요. 처음에는 실패할 수 있어요. 컴퓨터에서 **Yes, allow** (허용)를 누른 다음 휴대전화에서 페이지를 새로 고침하세요.

일부 앱은 Wi-Fi 프록시를 무시하고 컴퓨터를 거치지 않아요. 컴퓨터를 끄거나 외출할 때는 같은 Wi-Fi 설정에서 **프록시**를 다시 **없음**으로 돌리세요. 그렇지 않으면 해당 네트워크에서 인터넷이 되지 않아요.

## Android 휴대전화에서

Android TV, Google TV 또는 TV 박스에는 Workbench VPN을 TV에 직접 설치하세요. 같은 Wi-Fi나 휴대전화 핫스팟에 연결된 PlayStation, Switch, 프록시 메뉴가 있는 TV 또는 태블릿에는 휴대전화의 VPN을 공유할 수 있어요([일반 핫스팟이 VPN을 건너뛰는 이유](android-hotspot-vpn.ko.md)):

1. 휴대전화에서 서버를 통해 Workbench VPN을 연결하세요. 서버 없이 직접 연결하는 모드에서는 공유할 수 없어요.
2. 메인 화면에서 **TV에 VPN 공유**를 누르거나(**더보기 → VPN 공유**에서도 열 수 있어요) **공유 켜기**를 누르세요. 페이지에 **주소**와 **포트**가 표시돼요(보통 포트 `8899`).
3. TV, 콘솔 또는 태블릿에서 네트워크 설정을 열고 같은 Wi-Fi나 핫스팟에 연결한 다음 수동 프록시를 선택해 이 주소와 포트를 입력하세요. 아이디와 비밀번호는 비워 두세요.
4. 기기가 연결되면 휴대전화에서 내 기기가 맞는지 물어봐요. **허용**을 누르세요. 기기가 **허용된 기기** 아래에 표시되며 이번 세션 동안만 허용돼요.

TV나 콘솔에서 프록시 설정을 사용하면 스토어, 동영상, 다운로드가 휴대전화를 거쳐 가요(TCP만 지원). 온라인 게임과 기기 프록시를 무시하는 앱은 거치지 않아요. VPN이나 Wi-Fi가 끊기면 공유가 자동으로 멈추며, 언제든 허용된 기기 옆의 **연결 끊기**나 **공유 끄기**를 누를 수 있어요. 사용 후에는 TV나 콘솔에서 프록시를 꺼야 다시 인터넷이 돼요.

## QR 코드로 모든 기기에 VPN 공유하기

1. Android 휴대전화에서 서버를 통해 VPN에 연결한 뒤 **VPN 공유**를 열고 공유를 켜세요. 화면에 QR 코드와 로컬 주소 및 포트가 표시돼요.
2. 다른 기기를 같은 Wi-Fi나 휴대전화 핫스팟에 연결하세요.
3. 휴대전화나 태블릿이라면 카메라로 QR 코드를 비추세요. 해당 기기에 맞는 안내와 주소 및 포트 복사 버튼이 있는 페이지가 열려요. 컴퓨터, TV, 콘솔에는 카메라가 없으므로 휴대전화 화면에 보이는 주소와 포트를 직접 입력하세요.
   - **iPhone 및 iPad:** 페이지에 표시된 `/proxy.pac` 주소를 이용해 **설정 → Wi-Fi → i → 프록시 구성 → 자동** 단계를 따르거나 수동 프록시를 설정하세요.
   - **다른 Android 휴대전화:** 필요하면 첫 번째 휴대전화에서 Workbench VPN을 직접 다운로드한 다음 **이 휴대전화로 연결**을 눌러 이 휴대전화를 서버로 추가하고 연결하세요. 첫 번째 휴대전화의 현재 서버가 UDP를 지원하면 통화와 온라인 게임도 함께 작동해요. 수동 Wi-Fi 프록시 설정 방법도 표시돼요.
   - **Windows, macOS 및 Linux:** 시스템 프록시 설정에서 자동 설정 스크립트 주소(`/proxy.pac`)를 사용하거나 수동 프록시를 설정하세요.
   - **ChromeOS, TV 및 콘솔 브라우저:** 주소와 포트를 직접 입력하고 아이디와 비밀번호는 비워 두세요.
4. 다른 기기가 실제로 프록시를 사용할 때 첫 번째 휴대전화에서 내 기기가 맞는지 물어봐요. 설정 페이지나 `/proxy.pac`을 여는 것만으로는 묻지 않아요. 이번 세션 동안 한 번 **허용**을 누르세요.

`/proxy.pac` 파일은 공개 사이트를 직접 연결로 되돌리지 않고 휴대전화로 보내며, 집 네트워크 주소만 직접 연결해요. 프록시를 통하면 브라우저, 동영상, 다운로드가 휴대전화를 거치지만 대부분의 온라인 게임과 일부 앱은 프록시를 무시하고 우회해요. Workbench VPN이 설치된 다른 Android 휴대전화는 모든 앱을 첫 번째 휴대전화로 보내며, 서버가 UDP를 지원하면 UDP 통화와 게임도 포함돼요. 공유가 끝나면 다른 기기에서도 프록시를 꺼야 다시 인터넷이 돼요.

## Apple TV, Samsung, LG 또는 Xbox

- **Xbox (Series X|S, One):** 프록시 설정이 없어요. **Entire computer** (전체 컴퓨터)를 켠 Windows 모바일 핫스팟, Windows 인터넷 연결 공유를 쓰는 유선 LAN 케이블 또는 공유기를 사용하세요. [Xbox](xbox.ko.md)를 참고하세요.
- **Apple TV (tvOS):** 일반 모델의 Wi-Fi 설정에는 수동 프록시 메뉴가 없어요(MDM을 통한 구성 프로필만 가능). 무료 App Store 앱(tvOS 17+), Linux 홈 게이트웨이, AirPlay 미러링, HDMI 또는 공유기 방법은 [Apple TV VPN 연결](apple-tv.ko.md)을 참고하세요.
- **Samsung (Tizen) 및 LG (webOS):** 일반 모델에는 보통 프록시 메뉴가 없어요(IP와 DNS만 있음). 컴퓨터를 HDMI 케이블로 연결해 전체 화면을 미러링하세요.
- 동영상 플레이어 안의 캐스트나 AirPlay 버튼은 도움이 되지 않아요. TV가 VPN을 거치지 않고 영상을 직접 불러오기 때문이에요. 대신 전체 화면을 미러링하세요(일부 유료 서비스는 미러링을 금지해요).

## 숙련자용: 공유기

공유기에는 [내 서버](i-have-a-key.ko.md)가 필요해요. 무료 서버는 자주 멈추기 때문에 집 전체 인터넷이 끊길 수 있어요. **All ways and settings → Connect a phone, a TV, a console or a router → Router** (모든 방법 및 설정 → 휴대전화, TV, 콘솔 또는 공유기 연결 → 공유기)에서 WireGuard 또는 OpenClash용 공유기 파일을 만들고 사용 방법을 확인할 수 있어요.

## 작동하지 않을 때

- **휴대전화나 컴퓨터가 묻지 않아요.** 콘솔이 같은 집 네트워크에 있어야 해요. 게스트 네트워크는 기기를 서로 분리해요. 컴퓨터 방화벽이 들어오는 연결을 물으면 허용하세요.
- **잘 되다가 멈췄어요.** 공유기가 컴퓨터나 휴대전화에 다른 주소를 주었거나 휴대전화 공유가 멈췄을 수 있어요. 페이지에 현재 주소가 보이니 콘솔에 다시 입력하세요.
- **중지한 후 인터넷이 안 돼요.** 콘솔이나 TV의 네트워크 설정에서 프록시를 끄세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
