---
layout: guide
lang: ko
title: "내 VPN 서버용 공유기 파일 만들기"
description: "6개 공유기 계열용 WireGuard 프로필이나 OpenClash용 VLESS 프로필을 만드세요. 오프라인으로 파일을 확인하고 되돌릴 방법을 남겨 두세요."
entrance: open
order: 34.1
---

# 내 VPN 서버용 공유기 파일 만들기

[English](home-router.md)

[내 서버](own-server.ko.md)와 공유기 전용 클라이언트 프로필이 필요해요. 같은 WireGuard 클라이언트를 휴대전화에서 동시에 쓰지 마세요. 무료 공개 목록을 공유기에 넣지 마세요. 이 명령은 로컬 파일 하나를 받으며 서버 소유자가 누구인지는 확인할 수 없어요.

## 파일 준비하기

1. **먼저 컴퓨터에 백업을 저장하세요.** 현재 DNS, 경로, 기기 규칙, VPN 설정을 기록해 두세요. 테스트하는 동안 공유기에 유선으로 연결하세요. 새 프로필 이름을 쓰세요.
2. Proxy Workbench가 설치된 Linux 또는 macOS에서 개인 프로필을 비공개 로컬 폴더에 `input.conf`로 저장하세요. 크기 제한은 16KiB예요. 일반 파일을 쓰고 명령줄에 키를 넣지 마세요.
3. 아래 첫 번째 열에서 이름을 고르세요. 예를 들어 Keenetic에서는 다음을 실행하세요.

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. 가져오기 전에 `router-kit/steps.txt`를 여세요. 프로그램은 오프라인으로 프로필을 확인하고 권한 `0600`으로 가져오기 파일을 만들며 공유기는 건드리지 않아요. 매번 새 폴더를 고르세요. 폴더와 백업은 비공개로 보관하세요.

WireGuard에는 인터페이스 하나, 피어 하나, IPv4 주소 하나, `AllowedIPs = 0.0.0.0/0`이 있는 표준 클라이언트 파일이 필요해요. IPv6 주소를 넣으면 `::/0`도 함께 넣으세요. IPv4 전용 프로필에도 IPv6 트래픽이 터널을 우회하지 않도록 `::/0`을 적을 수 있어요. 스크립트, 검색 도메인, AmneziaWG, 겹치는 경로는 거부돼요. 프로그램은 깔끔한 `home.conf`를 만든 뒤 다시 검사해요. 가져오기 전에 해당 모델이 IPv6, DNS, 추가 필드를 지원하는지 확인하세요.

VLESS는 [OpenClash](https://github.com/vernesong/OpenClash)와 호환되는 Mihomo 코어를 쓰는 `openwrt`용이에요. 입력 파일에 TLS 인증서 확인이 켜진 VLESS 링크나 Reality 링크 하나를 저장하세요. 명령은 `home.yaml`을 만들어요. OpenClash에서 **Config Manage → Upload**를 쓰세요. 켜기 전에 라우팅과 DNS 설정을 확인하세요. 이는 OpenWrt용 별도 패키지이며 표의 다른 대상은 이 명령에서 VLESS를 받지 않아요.

## WireGuard 가져오기 위치

사용 중인 모델의 제조사 안내서를 따르세요. 적힌 클라이언트나 가져오기 옵션이 없다면 여기서 멈추세요.

| 이름 | 가져오기 및 라우팅 |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) 및 [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). Network → Interfaces에서 `pwhome` 이름의 WireGuard VPN 인터페이스를 추가하세요. Load configuration을 쓰세요. 방화벽 영역, 포워딩, Route Allowed IPs를 확인하세요. 기본 경로는 집 전체에 영향을 줄 수 있어요. |
| `keenetic` | WireGuard가 있는 [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html). Other connections → WireGuard에서 Import from a file을 선택하세요. [터널을 통한 인터넷 접속](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html)과 연결 우선순위를 확인하세요. |
| `mikrotik` | `wg-import config-file`이 있는 [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/). Files에 `home.conf`를 올린 뒤 `steps.txt`의 가져오기 명령을 실행하세요. 가져온 뒤 올린 파일은 지우세요. 인터페이스 주소, 경로, 방화벽, srcnat를 확인하세요. 가져오기만 해서는 TV가 VPN을 거치지 않아요. |
| `asus-merlin` | WireGuard Client가 있는 [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog). VPN → VPN Client에서 WireGuard를 고르고 파일을 가져온 뒤 VPN Director에서 기기 규칙을 설정하세요. |
| `gl-inet` | [GL.iNet 펌웨어 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). VPN → WireGuard Client에서 프로필을 수동으로 추가하고 파일을 올리세요. VPN Dashboard에서 프로필과 기기를 고르세요. |
| `fritzbox` | [WireGuard 제공업체 가져오기가 있는 FRITZ!OS](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). Internet → Permit Access → VPN (WireGuard)에서 네트워크 연결을 추가하세요. 원격 쪽의 기존 구성을 선택하고 파일을 가져오세요. 어떤 기기가 사용할지 확인하세요. |

## 확인 및 되돌리기

켜기 전에 DNS, IPv6, 터널이 끊겼을 때 트래픽을 차단하는 옵션을 확인하세요. 그렇지 않으면 공유기가 트래픽을 직접 보낼 수 있어요. 가능하면 기기 하나부터 시작하세요. [주소를 확인하고](check-connection.ko.md) VPN 서버 연결을 끊었을 때 새 페이지가 열리지 않는지 확인하세요.

되돌리려면 새로 만든 기기 규칙을 지우고 새 프로필을 끄고 삭제한 뒤 원래 경로, 방화벽, DNS를 복원하세요. OpenWrt에서는 `ifdown pwhome`으로 해당 이름으로 만든 인터페이스만 중지해요. OpenClash는 중지하고 이전 파일과 모드로 되돌리세요. MikroTik에서는 끄기 전에 인터페이스 이름을 확인하세요. 전체 백업을 복원하면 나중 변경 사항도 함께 되돌아가고 공유기가 재부팅돼요. 먼저 `steps.txt`의 개별 단계를 읽어 보세요.

잘 안 되나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
