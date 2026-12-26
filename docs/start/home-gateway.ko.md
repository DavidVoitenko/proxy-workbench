---
layout: guide
lang: ko
title: "집 전체 VPN: 게임기, TV, iPhone"
description: "Linux Docker 컨테이너 하나로 게이트웨이와 DNS만 바꿔 PlayStation, Xbox, Switch, Apple TV, TV, 휴대전화를 연결하세요."
entrance: open
order: 34
---

# 집 전체 VPN: 게임기, TV, iPhone

[English](home-gateway.md)

## 내 환경에 맞을까요?

**필요한 것:**

- 항상 켜져 있고 **이더넷 케이블**로 공유기에 연결된 Linux 컴퓨터(64비트 OS가 설치된 Raspberry Pi, 미니 컴퓨터 또는 `macvlan`으로 Docker를 실행하는 NAS).
- Linux 커널 **4.11 이상**, `/dev/net/tun`, 그리고 `nf_tables`(기본 차단 모드에 필요). 많은 구형 Synology 모델을 포함한 오래된 NAS는 재부팅 후 `/dev/net/tun`이 없거나 커널 4.4를 써서 조건을 충족하지 못해요. 먼저 Linux 컴퓨터에서 확인하세요:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  커널 버전이 `4.11` 이상이어야 하고 두 경로가 모두 있어야 해요.
- Linux 컴퓨터의 Wi-Fi는 이 모드에서 작동하지 않으며(`macvlan`은 유선 카드가 필요), Windows와 Mac의 Docker는 컨테이너에 홈 네트워크의 고유 주소를 줄 수 없어요.

**다른 방법이 더 나은 경우:**

항상 켜진 유선 Linux 컴퓨터가 없다면 이 안내는 맞지 않아요. Xbox, Apple TV, 대부분의 Samsung 및 LG TV에는 프록시 입력란이 없어서 게이트웨이를 쓰면 공유기를 건드리지 않고 트래픽이 VPN을 거쳐요. Linux 서버가 없을 때는 다른 방법이 있어요:

- [Xbox](xbox.ko.md): Windows 모바일 핫스팟, Windows 컴퓨터의 이더넷 케이블 또는 공유기.
- [PlayStation](playstation.ko.md) 및 [Nintendo Switch](nintendo-switch.ko.md): Android 휴대전화나 컴퓨터의 프록시.
- [Android TV 및 Google TV](android-tv.ko.md): TV에 Workbench VPN을 직접 설치.
- Samsung, LG, Apple TV: HDMI 케이블, 전체 화면 미러링 또는 공유기([TV, 게임기 또는 공유기](tv-console-router.ko.md)).

그 Linux 컴퓨터에서 컨테이너 하나를 실행하고, 기기에서는 **IP**, **게이트웨이**, **DNS**만 바꾸면 돼요. 게임기나 TV에는 아무것도 설치하지 않고 공유기도 그대로 두어요.

> **솔직한 제한:** 무료 서버는 모르는 사람이 운영하므로 운영자가 집에서 어떤 사이트를 여는지 볼 수 있어요(주소 숨기기를 켜지 않는 한 은행, 결제 서비스, 판매자 계정, 공공 서비스 등 [우리 목록의 사이트](../vpn/finance-domain-sources.md)는 직접 연결돼요). 무료 서버는 스토어, 동영상, 다운로드에는 맞지만 친구와 하는 온라인 게임에는 **맞지 않아요**. 온라인 플레이에는 느리고 UDP를 전달하지 않는 경우가 많아요. 온라인 게임이나 매일 집에서 쓰려면 [내 서버](i-have-a-key.ko.md)가 더 좋아요.

### DNS만 바꿀 수 있는 경우

DNS는 기기에 사이트 주소를 알려 주고, 경로는 게이트웨이가 정해요. DNS가 컨테이너 주소를 돌려주더라도 연결 시작 부분의 사이트 이름(SNI)이 숨겨져 있을 수 있어요. 브라우저는 공용 서버와 연결 하나를 맺고 여러 사이트를 요청할 수 있어요. 게이트웨이는 암호화된 요청 안의 이름을 읽을 수 없고, 자체 DNS를 쓰는 앱은 직접 연결될 수 있어요.

여기에는 DNS 전용 모드가 없어요. 이미 DNS를 바꿨다면 이전 값으로 되돌리세요. [내 서버로 공유기를 사용할 수 있어요](home-router.ko.md). 프록시, 사용자 이름, 비밀번호 입력란이 있는 앱은 [Home Assistant](home-assistant-vpn.ko.md)를 확인하세요.

### Starlink를 쓰는 경우

공유기에 이더넷 포트가 있거나 호환 어댑터가 필요해요. 컴퓨터를 케이블로 연결하세요. TV가 같은 홈 네트워크에서 그 컴퓨터에 연결할 수 있어야 해요. 격리된 게스트 네트워크에서는 TV가 확인 페이지를 열지 못할 수 있어요. 아래 설명대로 자신의 네트워크 주소를 쓰세요. 공유기는 일반 모드로 두세요. Bypass를 켜거나 인터넷에 포트를 열 필요는 없어요.

## 설정

1. 유선 Linux 컴퓨터(Raspberry Pi, 미니 컴퓨터 또는 호환 NAS)의 폴더에 [compose.gateway.yml](../../compose.gateway.yml)을 내려받으세요.
2. 같은 위치에 유선 네트워크 카드, 홈 서브넷, 공유기 주소, 컨테이너용 빈 주소를 적은 `.env` 파일을 만드세요(값은 작은따옴표로 감싸세요):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   이 컴퓨터에서 `ip route` 명령을 실행하면 이 숫자들을 볼 수 있어요. `default via 192.168.1.1 dev eth0` 줄에서 공유기는 `via` 뒤에, 카드는 `dev` 뒤에 있어요. `PW_NET_CARD`는 Wi-Fi가 아니라 케이블로 공유기에 연결된 유선 이더넷 인터페이스여야 해요. 컨테이너에는 아무도 쓰지 않는 주소를 고르며 서브넷 끝쪽이 좋아요.

   키나 구독이 있나요? `PW_VPN_KEY='...'`에 넣고 `PW_VPN_STRANGERS`를 지우세요.
3. 컨테이너를 시작하세요: `docker compose -f compose.gateway.yml up -d`.
4. `docker compose -f compose.gateway.yml ps`에 `healthy`가 표시될 때까지 기다리세요.
5. 모든 기기용 정확한 숫자와 단계, 현재 사용 중인 서버의 국가와 지연 시간을 출력하세요:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. PlayStation, Xbox, Switch, Apple TV, TV(Android TV, Google TV, Samsung 또는 LG), iPhone, Android, Windows 기기에서 네트워크 설정을 열고 IP와 DNS를 **수동**(또는 **고정**)으로 선택한 뒤 위 명령이 보여 준 네 가지 값을 모두 입력하세요. 기기 IP 주소, 서브넷 마스크(또는 접두사 길이), 게이트웨이(공유기), DNS예요. iPhone에서는 먼저 **IP 구성**에서 **저장**을 누른 다음 **DNS 구성**을 열어 기존 항목을 삭제하고 DNS 주소를 추가한 뒤 **저장**을 누르세요.

## TV에서 설정하기

모델과 연식에 따라 메뉴 이름이 조금 다를 수 있어요. `steps` 명령이 출력한 네 숫자(기기 IP, 서브넷 마스크 또는 접두사 길이, 게이트웨이, DNS)를 입력하세요. **게이트웨이**와 **DNS**에는 모두 컨테이너 주소를 넣어요.

- **Android TV / Google TV:** TV에서 APK 파일을 설치할 수 있다면 Linux 컴퓨터 없이 [TV에 Workbench VPN을 직접 설치](android-tv.ko.md)하는 편이 간단해요. 대신 홈 게이트웨이를 쓰려면 **설정 → 네트워크 및 인터넷 → Wi-Fi 또는 이더넷 네트워크 → IP 설정 → 고정**을 여세요. 기기 IP, 게이트웨이, 접두사 길이(예: `24`), DNS 1을 입력하세요.
- **Samsung (Tizen):** **설정 → 일반(또는 연결) → 네트워크 → 네트워크 상태 → IP 설정**을 여세요. **IP 설정**을 **수동 입력**으로 바꾸고(별도로 표시되면 **DNS 설정**도 **수동 입력**으로 변경), IP 주소, 서브넷 마스크, 게이트웨이, DNS 서버를 입력하세요.
- **LG (webOS):** **설정(톱니바퀴 아이콘) → 전체 설정 → 일반 → 네트워크**(구형 webOS: **전체 설정 → 네트워크**)를 여세요. **유선 연결(이더넷)** 또는 **Wi-Fi 연결 → 기타 Wi-Fi 설정 → 고급 Wi-Fi 설정 → 편집**을 선택하세요. **자동 설정**을 끄고 IP 주소, 서브넷 마스크, 게이트웨이, DNS 서버를 입력한 뒤 **연결**을 누르세요.
- **Roku:** 여기서는 게이트웨이를 쓸 수 없어요. [Roku 네트워크 설정](https://support.roku.com/en-us/article/connect-to-wifi)에서는 유선/Wi-Fi, 네트워크, 비밀번호만 묻고 게이트웨이와 DNS 입력란이 없어요. 내 서버가 있는 공유기나 [Windows 핫스팟](tv-samsung-lg.ko.md#through-a-windows-computer)을 쓰세요.

## 게임기가 정말 VPN을 거치고 있나요?

**브라우저가 있는 기기에서**(TV, 휴대전화, 컴퓨터) `http://`와 컨테이너 주소를 여세요(예: `http://192.168.1.250`). 몇 초 뒤 페이지에 다음 중 하나가 표시돼요:

- *이 기기는 VPN을 거치고 있어요*, 그리고 국가와 지연 시간.
- *이 기기는 VPN을 거치지 않고 있어요*, 그리고 입력할 값.
- *지금 작동하는 서버가 없어요*, 그리고 기기가 차단됐는지 직접 연결되는지 여부.

이 페이지는 표시만 해요. 누를 버튼은 없으며 컨테이너 사용이 허용된 기기에서만 열려요.

초록색 “VPN is working” 체크 표시는 브라우저가 주소와 이름 모두로 게이트웨이의 내부 페이지에 닿고 게이트웨이가 VPN에 연결됐을 때 나타나요. 브라우저 설정만 확인하므로 모든 앱이나 IPv6를 검증할 수는 없어요. 결과를 공유할 때는 체크 표시와 세 단계가 있는 상자만 잘라 내세요. 기기 주소는 그 바깥에 남아요.

**브라우저가 없는 게임기에서는** 지난 10분 동안 각 기기가 어떤 경로로 나갔는지 컨테이너에 물어보세요:

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Now: the VPN works, delay 48 ms.

Devices of the last 10 minutes:

  Device         Through the VPN   Directly    Refused
  192.168.1.50   5 s ago           -           -
  192.168.1.70   -                 1 min ago   -   (always directly)
  192.168.1.99   -                 -           2 min ago
```

게임기 주소는 네트워크 설정에 있어요. 게임기에서 스토어를 열고 다시 확인하면 **Through the VPN** 아래의 시각이 방금 전으로 바뀌어 있어야 해요. **Refused**는 암호화되지 않은 연결을 뜻할 수도 있어요. 무료 서버에서는 서버 운영자가 읽을 수 있기 때문에 컨테이너가 이를 막아요. 이 목록은 컨테이너 메모리에 10분 동안만 남고 사이트 이름은 저장하지 않아요.

## 기기마다 다른 규칙 적용하기

모든 설정은 `.env` 파일에 넣어요. 기기는 주소로 지정하고 여러 개는 쉼표로 구분해요. 따라서 해당 기기에 **고정 주소**를 주세요. 기기에서 직접 입력하거나 공유기에서 예약하면 돼요. 바꾼 뒤에는 `docker compose -f compose.gateway.yml up -d`를 실행하세요.

### VPN이 끊겨도 TV는 계속 연결

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

서버가 작동하는 동안에는 TV도 다른 기기처럼 VPN을 거쳐요. 작동하는 서버가 없으면 TV는 직접 인터넷에 연결되고 다른 모든 기기는 계속 차단돼요. 전환에는 최대 1분 정도 걸리고, 서버가 돌아오면 TV도 다시 VPN을 거쳐요. 직접 연결되는 동안 사이트에는 실제 주소가 보이고 내 지역에서 차단된 사이트는 열리지 않아요.

`PW_VPN_DEVICES`에도 들어 있는 기기는 계속 차단돼요. 그 목록은 “VPN을 통해서만”을 뜻해요. 컨테이너 자체를 끄면 컨테이너를 쓰는 기기는 모두 인터넷이 되지 않아요.

### 어린이 모드

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

이 기기들에서는 공개된 [Steven Black 목록](https://github.com/StevenBlack/hosts)에 있는 약 48,000개의 성인 사이트와 하위 주소를 차단해요. 목록은 VPN으로 내려받아 일주일에 한 번 갱신해요. 갱신이 안 되면 기존 목록이 계속 적용돼요. 처음 시작할 때처럼 목록이 전혀 없으면 목록을 받을 때까지 이 기기들은 **인터넷이 되지 않아요**.

**이 기능은 보조 수단이며 완벽한 보장은 아니에요.** 목록에 있는 이름만 알기 때문에 새 사이트나 검색 엔진, 메신저, 소셜 네트워크의 이미지는 통과해요. 아이는 모바일 인터넷, 기기의 다른 VPN이나 프록시, 네트워크 설정의 다른 주소나 게이트웨이, 공유기에서 켜진 IPv6, 사이트 이름을 숨기는 브라우저로 우회할 수 있어요. 컨테이너는 DNS가 하나뿐이라 한 기기만 DNS 가족 필터를 켤 수도 없어요. 휴대전화, 게임기, TV의 자녀 보호 기능도 함께 설정하세요.

### 광고 줄이기

```sh
PW_VPN_BLOCK_ADS='yes'
```

모든 기기에서 데스크톱 앱의 **Block ads and trackers** (광고 및 추적기 차단) 스위치와 같은 목록으로 광고와 추적기 이름을 차단해요. 광고 차단기를 설치할 수 없는 TV에서 유용해요. YouTube처럼 동영상과 같은 주소에서 오는 광고는 그대로 남아요. 어떤 앱이 작동하지 않으면 이 줄을 지우세요.

### 게임

```sh
PW_VPN_UDP='yes'
```

게임과 음성에는 UDP가 필요한데 무료 서버 중 다수는 UDP를 전달하지 않아요. 이 설정을 켜면 연결 후 작동하는 서버를 최대 8개까지 시험해 보고 지연 시간이 가장 짧은 UDP 지원 서버를 유지해요. 약 30초가 걸리고 그 사이 다운로드가 끊길 수 있어요. 누군가 게임하는 동안에는 서버를 바꾸지 않아요. `devices`와 `steps`에서 지연 시간을 볼 수 있어요.

## IPv6 확인하기

컨테이너는 IPv4만 처리해요. 공유기가 IPv6를 나누어 주면 기기가 공유기의 IPv6 주소와 IPv6 DNS를 그대로 써서 VPN 서버가 작동하지 않을 때도 트래픽 일부가 VPN을 지나치지 않고 공유기를 통해 바로 나가요.

- **알아채는 방법:** 기기 네트워크 세부 정보에 IPv6 주소나 IPv6 DNS(콜론 `:`이 있는 긴 주소)가 보이거나, IP 확인 사이트에 VPN 국가 대신 원래 주소나 국가가 나오거나, VPN 서버가 응답하지 않는데도 사이트가 계속 열려요.
- **고치는 방법:** 먼저 공유기 설정에서 IPv6를 끄세요(대부분의 TV, 게임기, 휴대전화에는 별도의 IPv6 스위치가 없어요). Windows에서는 네트워크 어댑터 속성에서 **인터넷 프로토콜 버전 6**(TCP/IPv6)을 끌 수도 있어요.

## 서버가 멈출 때와 원래대로 돌리기

기기가 사용하는 동안 컨테이너는 계속 실행돼야 해요. 기본 차단 모드에서는 컨테이너가 켜진 첫 순간부터(부팅되는 1~2초를 제외하고) 차단이 작동해요. VPN 서버가 응답하지 않으면 해당 기기의 **IPv4** 트래픽은 직접 나가지 않고 멈춰요. 공유기나 기기에서 IPv6를 끄면 아무것도 직접 나가지 않아요.

기기를 일반 인터넷으로 되돌리려면 IP와 DNS 설정을 **자동**으로 되돌리세요(LG에서는 **자동 설정**을 다시 켜세요).

TV만 직접 연결할까요, 아니면 모두 직접 연결할까요? [VPN이 끊겨도 TV는 계속 연결](#vpn이-끊겨도-tv는-계속-연결)을 확인하세요. `PW_VPN_WHEN_DOWN='direct'`를 쓰면 모든 기기가 직접 연결돼요.

모든 설정과 내부 작동 방식: [Docker 배포](../automation/docker.md#home-gateway).

잘 안 되나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
