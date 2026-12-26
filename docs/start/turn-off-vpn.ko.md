---
layout: guide
lang: ko
title: "모든 VPN 끄기 또는 삭제하기"
description: "iPhone, Android, Windows, Mac에서 VPN을 끄거나 삭제하고, 인터넷이 끊겼을 때 복구하는 방법이에요."
entrance: both
order: 6
---

# 모든 VPN 끄기 또는 삭제하기

[English](turn-off-vpn.md)

VPN을 끄면 기기에 남아 있고, 삭제하면 완전히 지워져요. 유료 요금제는 어느 쪽이든 계속 결제되므로 [구독 해지 방법](cancel-vpn-subscription.ko.md)을 참고하세요. 직장이나 학교에서 지급한 기기인가요? 먼저 관리 담당자에게 문의하세요.

## iPhone과 iPad

1. **설정 → 일반 → VPN 및 기기 관리**를 여세요.
2. VPN을 끄려면 거기에서 연결을 해제하세요.
3. 삭제하려면 VPN 옆의 “i”를 누른 다음 **VPN 삭제**를 누르고 확인하세요([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. VPN 앱도 삭제하세요. 아이콘을 길게 누르고 **앱 제거**를 선택한 뒤 삭제하세요([Apple](https://support.apple.com/en-us/101550)).

## iPhone에서 VPN이 저절로 켜질 때

- **요청 시 연결.** VPN 옆의 “i”를 누르세요. **요청 시 연결**이 보이면 끄세요.
- **앱.** VPN 앱이 VPN을 다시 추가할 수 있어요. 앱 안에서 자동 연결을 끄거나 앱을 삭제하세요.
- **프로필.** **설정 → 일반 → VPN 및 기기 관리**에서 원하지 않는 프로필을 누르고 **프로필 제거**를 누른 다음 iPhone을 다시 시작하세요. 프로필과 함께 설치된 설정과 앱도 삭제돼요([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. **설정 → 네트워크 및 인터넷 → VPN**을 여세요. 휴대전화마다 이름이 다를 수 있어요. 찾지 못하면 설정에서 “VPN”을 검색하세요.
2. VPN 옆의 톱니바퀴를 누르세요. VPN을 끄세요. **항상 사용 설정 VPN**이 켜져 있다면 함께 끄세요.
3. 삭제하려면 **삭제**(Forget)를 누르세요([Google](https://support.google.com/android/answer/9089766)).
4. 앱과 함께 설치됐나요? **Google Play**에서 프로필 사진, **앱 및 기기 관리**, **관리**를 차례로 누르고 해당 앱을 선택한 뒤 **제거**를 누르세요([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. 끄려면 작업 표시줄의 네트워크 아이콘을 선택하고 VPN 스위치를 끄세요. 같은 VPN 목록이 **설정 → 네트워크 및 인터넷 → VPN**에도 있어요([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. 자체 프로그램이 있는 VPN은 **설정 → 앱 → 설치된 앱**을 열고 찾아서 점 세 개를 누른 뒤 **제거**를 누르세요([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Windows에 수동으로 추가한 연결은 PowerShell에서 지울 수 있어요. `Get-VpnConnection`으로 이름을 확인하고 `Remove-VpnConnection -Name "the name"`으로 삭제하세요([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. **시스템 설정**을 열고 왼쪽에서 **VPN**을 클릭하세요. 스위치를 끄세요.
2. 삭제하려면 옆의 “i”를 클릭한 다음 **구성 제거**를 클릭하세요([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). 같은 페이지에 **요청 시 연결**도 있으니 VPN이 다시 켜지면 함께 끄세요.
3. 프로필은 **시스템 설정 → 일반 → 기기 관리**에서 선택해 제거하세요([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. 앱은 자체 제거 프로그램이 있으면 실행하고, 없으면 **응용 프로그램**에서 휴지통으로 드래그하세요([Apple](https://support.apple.com/en-us/102610)).

## VPN 사용 후 인터넷이 안 될 때

VPN이 프록시나 DNS 설정을 남겨 둘 수 있어요. 먼저 컴퓨터를 다시 시작하고 여기를 확인하세요. 회사 컴퓨터라면 이 설정이 의도적으로 적용된 것일 수 있어요.

- **Windows, 프록시.** **설정 → 네트워크 및 인터넷 → 프록시**에서 **프록시 서버 사용** 옆의 **설정**을 눌러 끄고 **저장**을 누르세요. **설치 스크립트 사용**에도 똑같이 하세요([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **설정 → 네트워크 및 인터넷 → Wi-Fi** 또는 **이더넷**에서 내 네트워크를 열고 **IP 할당** 옆의 **편집**을 눌러 <strong>자동(DHCP)</strong>을 선택한 뒤 **저장**을 누르세요([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). 먼저 기존 값을 적어 두세요.
- **Mac, 프록시.** **시스템 설정 → 네트워크**에서 연결을 선택하고 **세부사항 → 프록시**에서 직접 설정하지 않은 프록시를 끈 다음 **확인**을 누르세요.
- **Mac, DNS.** 같은 **세부사항**에서 **DNS**를 선택하고 직접 추가하지 않은 서버를 고른 뒤 빼기(-) 버튼을 누르세요([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## 사용하던 VPN이 Proxy Workbench였다면

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

- **Disconnect** (연결 끊기)를 누르면 앱이 바꾼 인터넷 설정이 원래대로 돌아가요.
- 오류로 종료된 뒤에는 앱을 다시 실행하세요. 설정이 복구되지 않았다고 나오면 **Details** (세부 정보)를 누른 다음 **Restore the settings** (설정 복구)를 누르세요.
- 컴퓨터 전체에 암호화된 DNS를 켰나요? **Put the previous settings back** (이전 설정으로 되돌리기)을 누르세요.
- 모든 항목을 지우려면 [앱 삭제](remove-the-app.ko.md)를 따르세요.

이 앱은 자신이 바꾼 설정만 되돌려요. 다른 VPN이 남긴 설정은 위 방법대로 직접 제거하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
