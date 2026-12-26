---
layout: guide
lang: ko
title: "Xbox에서 VPN 사용하기: 핫스팟, 케이블 또는 공유기"
description: "Xbox에는 프록시 설정이 없어요. Windows 핫스팟, 컴퓨터의 유선 케이블 또는 공유기를 사용하세요."
entrance: open
order: 19
---

# Xbox에서 VPN 사용하기: 핫스팟, 케이블 또는 공유기

[English](xbox.md)

Xbox Series X|S와 Xbox One의 네트워크 메뉴에는 프록시 설정이 없어요. 설정 → 일반 → 네트워크 설정 → 고급 설정에는 IP, DNS, 대체 MAC 주소, 대체 포트, QoS 태그만 있어요. 휴대전화나 컴퓨터의 주소와 포트를 입력할 수 없으므로, 컴퓨터 전체 VPN을 켠 Windows 컴퓨터나 공유기를 사용하세요.

**필요한 것:** Xbox Series X|S 또는 Xbox One, 그리고 Proxy Workbench가 실행 중인 Windows 컴퓨터 또는 내 서버가 있는 공유기예요.

**필요한 버튼: Entire computer (전체 컴퓨터)**

## Windows 컴퓨터의 모바일 핫스팟

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Windows에서 Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (연결)를 누르세요.
2. **All ways and settings** (모든 방법 및 설정)를 열고 **Entire computer** (전체 컴퓨터)를 켜세요. Windows가 권한을 요청하면 **예**를 누르고 **All browsers and apps** (모든 브라우저 및 앱)가 표시될 때까지 기다리세요. [VPN을 거칠 항목 선택](whole-computer.ko.md)을 참고하세요.
3. Windows에서 설정 → 네트워크 및 인터넷 → 모바일 핫스팟을 여세요. 공유할 인터넷 연결을 고르고 Wi-Fi를 선택한 다음 네트워크 이름과 비밀번호를 확인하고 모바일 핫스팟을 켜세요.
4. Xbox에서 Xbox 버튼을 누르고 프로필 및 시스템 → 설정 → 일반 → 네트워크 설정을 열어 해당 Windows Wi-Fi 네트워크에 연결하세요.

일부 Windows 버전에서는 모바일 핫스팟이 VPN 터널 대신 실제 Wi-Fi나 유선 LAN 어댑터를 직접 공유해요. Xbox 스토어나 앱에서 VPN 국가가 보이는지 확인하세요. 여전히 평소 주소나 지역이 보이면 아래의 유선 LAN 케이블 방법이나 공유기를 사용하세요.

<a id="ethernet-cable-from-a-windows-computer"></a>

## Windows 컴퓨터의 유선 LAN 케이블

1. Xbox와 Windows 컴퓨터를 유선 LAN 케이블로 연결하세요. Proxy Workbench에서 **Entire computer** (전체 컴퓨터)를 켜 두세요.
2. Windows에서 Win+R을 누르고 `ncpa.cpl`을 입력한 뒤 Enter를 누르세요. 활성화된 VPN 네트워크 어댑터의 속성을 열고 공유 탭으로 이동한 다음, 다른 네트워크 사용자가 이 컴퓨터의 인터넷 연결을 통해 연결할 수 있도록 허용하고 Xbox와 연결된 이더넷 어댑터를 선택하세요.
3. Xbox에서 프로필 및 시스템 → 설정 → 일반 → 네트워크 설정 → 고급 설정을 여세요. IP 설정과 DNS 설정은 자동으로 두세요.

## 공유기

Xbox에 가장 안정적인 방법이며 컴퓨터를 꺼 두어도 돼요. [내 서버](i-have-a-key.ko.md)가 필요해요. Proxy Workbench에서 **All ways and settings → Connect a phone, a TV, a console or a router** (모든 방법 및 설정 → 휴대전화, TV, 콘솔 또는 공유기 연결) → **Router** (공유기)를 열고 WireGuard 또는 OpenClash용 파일을 저장하세요. [TV, 콘솔 또는 공유기](tv-console-router.ko.md)와 [공유기 설정](../phone/other-devices.md#router)을 참고하세요.

Docker가 설치되고 공유기에 유선 LAN 케이블로 연결된 상시 가동 Linux 컴퓨터가 있다면 [집 전체 VPN](home-gateway.ko.md)도 사용할 수 있어요. 공유기를 바꾸지 않고 Xbox의 IP, 게이트웨이, DNS를 해당 컨테이너로 지정하면 돼요. UDP 기반 온라인 게임과 음성 채팅에는 무료 서버보다 내 서버가 더 좋아요.

## Xbox Cloud Gaming

[Microsoft 요구 사항](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming)에 따르면 클라우드 게임에는 유선 LAN 또는 5 GHz Wi-Fi 환경에서 최소 20 Mbps 다운로드 속도(1080p는 최대 18 Mbps, 1440p는 최대 30 Mbps), 낮은 지연 시간, 낮은 패킷 손실이 필요해요. 컴퓨터에서는 [속도와 주소](check-connection.ko.md)를 확인하고, Android에서는 **더보기 → 게임 및 통화**와 **더보기 → 속도와 주소**를 여세요([Android](phone-android.ko.md)). 무료 서버는 안정적인 스트림을 유지하기 어려우니 [내 서버](i-have-a-key.ko.md)를 사용하세요.

## 작동 확인 방법

Xbox에서 네트워크 연결 테스트를 실행하고 스토어나 동영상 앱을 여세요. VPN 국가가 보여야 해요.

## 무엇이 VPN을 거치며 어떻게 되돌리나요

- Windows 터널이나 공유기를 통하면 스토어, 동영상, 다운로드가 VPN을 사용해요. UDP 기반 온라인 게임과 음성은 공유기에 내 서버를 둘 때 가장 잘 작동해요.
- 끝나면 Windows에서 모바일 핫스팟이나 인터넷 공유를 끄고 Xbox를 집 Wi-Fi에 다시 연결하세요.

## 작동하지 않을 때

- **Xbox에 평소 주소가 보여요.** Windows 모바일 핫스팟이 VPN을 우회했어요. 유선 LAN 케이블 공유나 공유기를 사용하세요.
- **온라인 게임이나 음성 채팅이 안 돼요.** 무료 서버의 UDP나 NAT 문제인 경우가 많아요. 다른 서버나 공유기의 내 서버를 시도하세요.
- **케이블을 뽑은 뒤 인터넷이 안 돼요.** 자동 IP와 DNS로 Xbox를 집 Wi-Fi에 다시 연결하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
