---
layout: guide
lang: ko
title: "Steam Deck: 첫 업데이트와 게이밍 모드 VPN"
description: "VPN 네트워크로 새 Steam Deck을 업데이트하고 SteamOS를 수정하지 않고도 게이밍 모드에서 WireGuard VPN을 유지하세요."
entrance: open
order: 19.5
---

# Steam Deck: 첫 업데이트와 게이밍 모드 VPN

[English](steam-deck.md)

제한된 네트워크에서 새 Steam Deck이 첫 업데이트를 내려받지 못하거나, 게이밍 모드로 돌아갈 때 VPN이 끊기나요?

## 첫 실행 및 업데이트

초기 설정 화면에는 프록시 입력 칸이 없고 일반 Android 핫스팟은 VPN을 거치지 않아요. 이미 VPN이 적용된 네트워크에 Steam Deck을 연결하세요.

- [내 서버가 설정된 공유기](home-router.ko.md) 또는 [Linux 홈 게이트웨이](home-gateway.ko.md)
- **Entire computer** (컴퓨터 전체)를 켜고 핫스팟용 인터넷 공유를 설정한 Windows 컴퓨터의 Proxy Workbench([Xbox](xbox.ko.md) 참고)

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

[Valve 안내](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28)에 따르면 LCD 모델은 배터리 보관 모드로 출고되므로 켜기 전에 전원 어댑터를 잠깐 연결하세요.

## 게이밍 모드에서 VPN 쓰기

데스크톱 모드에서 WireGuard 프로필을 추가하면 읽기 전용 SteamOS 시스템 파일을 바꾸지 않고 NetworkManager 안에 저장돼요([Steam Deck 데스크톱 FAQ](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)).

1. STEAM → 전원 → 데스크톱으로 전환을 누르세요(오른쪽 트랙패드로 마우스를 움직이고 STEAM + X로 키보드를 열 수 있어요).
2. [내 서버](i-have-a-key.ko.md)의 WireGuard `.conf` 파일을 저장해 Steam Deck으로 복사하세요.
3. 시스템 설정 → 연결(또는 네트워크) → + → VPN 연결 가져오기를 열고 `.conf` 파일을 선택해 저장하세요.
4. 새 VPN 연결에서 연결을 클릭하고 브라우저에서 사이트가 열리는지 확인하세요.
5. 데스크톱에서 게이밍 모드로 돌아가기를 두 번 클릭하세요. 모드를 바꾼 뒤에도 VPN이 계속 켜져 있는지 확인하세요. 절전 모드나 재시작 후에도 유지된다고 가정하지 마세요. 끄려면 데스크톱 모드로 돌아가 연결을 해제하세요.

내 서버가 없다면 [Android VPN 공유](share-from-phone.ko.md) 또는 컴퓨터의 **주소**와 **포트**를 사용해 데스크톱 모드 네트워크 설정에서 수동 HTTP/HTTPS 프록시를 설정할 수 있어요. 프록시를 사용하는 앱만 TCP 트래픽을 프록시로 보내요. UDP를 쓰는 온라인 게임에서는 내 주소가 노출될 수 있어요.

## 작동하지 않을 때

- 절전 모드나 업데이트 후 VPN이 사라졌어요. 데스크톱 모드로 전환하고 저장된 WireGuard 프로필을 다시 연결하세요. SteamOS 업데이트는 시스템 수준의 변경 사항을 지우므로 `pacman`으로 VPN 도구를 설치하지 마세요.
- 공유를 중지한 뒤 인터넷이 안 돼요. 데스크톱 모드 네트워크 설정에서 수동 프록시를 끄세요.
- 첫 업데이트가 멈춰 있어요. VPN이 설정된 공유기에 유선 이더넷 어댑터로 연결하거나 더 가까운 서버를 시도하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
