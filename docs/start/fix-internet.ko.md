---
layout: guide
lang: ko
title: "VPN 사용 후 인터넷 복구"
description: "Windows, macOS, Linux에서 끄거나 삭제한 VPN이 남긴 설정을 찾고, 동의하에 복원하며, Windows VPN 오류 코드를 확인하세요."
entrance: both
order: 6.5
---

# VPN 사용 후 인터넷 복구

[English](fix-internet.md)

VPN을 끄거나 삭제했는데 사이트가 안 열려요. 다른 프로그램이 프록시나 DNS 주소를 남겨 두었을 수 있어요. 먼저 VPN 앱을 끄거나 지우는 방법은 [VPN 끄기 또는 삭제하기](turn-off-vpn.ko.md)를 보세요.

**필요한 카드: Fix internet after a VPN (VPN 사용 후 인터넷 복구)**

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

## 1. 변경 없이 검사하기

**Fix internet after a VPN** (VPN 사용 후 인터넷 복구) 카드를 열고 **Inspect** (검사)를 누르세요. 검사는 내 컴퓨터 안에서만 진행되며 아무것도 바꾸지 않고 어떤 사이트도 열지 않아요.

확인하는 항목:
- Windows, macOS, Linux의 시스템 프록시 및 자동 프록시 선택(PAC 또는 WPAD).
- DNS 서비스가 응답하지 않는데 `127.0.0.1`이나 쓸 수 없는 주소를 가리키는 DNS 주소.
- VPN 앱이 남긴 기본 경로와 네트워크 어댑터.
- 알려진 VPN 및 프록시 도구의 백그라운드 서비스.
- 프록시 환경 변수(`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Windows 서비스 프록시(WinHTTP)와 Windows DNS 규칙(NRPT).
- 프록시를 다시 켤 수 있는 시작 프로그램과 예약 작업.

항목 옆에 보이는 앱 이름은 단서일 뿐이에요. 실제 원인은 다를 수 있어요.

## 2. 동의하에 복구하고 되돌리기

검사가 끝나면 안전하게 바꿀 수 있는 항목 목록이 나와요. 아무것도 자동으로 선택되지 않아요.

1. 목록을 읽고 원하는 단계에만 체크하세요.
2. **Apply selected** (선택한 항목 적용)를 누르세요. 앱은 각 단계 전에 이전 값을 `~/.proxy-workbench/repair/undo.json`에 저장해요.
3. 설정을 되돌리려면 **Inspect** (검사)를 누르고 저장된 단계에 체크한 뒤 **Undo** (실행 취소)를 누르세요.

검사를 다시 실행해도 저장된 백업은 깨지지 않아요. 백업 뒤 다른 도구가 설정을 바꿨다면 앱은 설정과 백업을 모두 그대로 둬요.

**회사나 관리되는 컴퓨터.** 그룹 정책, MDM 프로필, NRPT 규칙이 있으면 카드는 검사 전용으로 바뀌어요. 관리자에게 문의하세요.

**Proxy Workbench 자체.** 앱의 자체 연결, 보호 또는 복구가 켜져 있으면 자체 복원 과정과 충돌하지 않도록 검사만 해요. Proxy Workbench가 설정한 모든 것을 지우려면 [앱 삭제](remove-the-app.ko.md)를 보세요.

## 3. 프록시가 스스로 다시 켜질 때

일부 프로그램은 로그인할 때나 정해진 시간마다 시스템 프록시를 다시 켜요. 검사에서는 다음을 찾아내요.
- **Windows:** 이름이나 명령에 VPN 또는 프록시 설정 변경(`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty`, `reg add`)이 들어 있는 시작 프로그램과 활성 예약 작업.
- **macOS:** `~/Library/LaunchAgents`에 있는 활성 plist 파일.
- **Linux:** `~/.config/autostart`에 있는 활성 `.desktop` 파일.

프록시 변경으로 표시된 항목은 명령어가 프록시 설정을 바꾸는 것처럼 보인다는 뜻이에요. 시작 프로그램, 작업 스케줄러, 로그인 항목 또는 데스크톱 자동 시작 설정을 열어 해당 이름을 찾고, 그 프로그램 안에서 자동 프록시 설정을 끄세요.

## 4. WSL 2와 Docker

두 설정은 따로 제공되며 체크했을 때만 적용돼요.

- **WSL 2 (Windows 11 빌드 22621 이상):** `~/.wslconfig`의 `[wsl2]` 아래에 `dnsTunneling=true`와 `autoProxy=true`를 추가하며, 주석, 줄 바꿈, 다른 섹션은 그대로 둬요. 적용하거나 되돌린 뒤 작업을 저장하고 WSL을 다시 시작하세요.
- **Docker:** `http://host.docker.internal:<port>`를 가리키는 `docker run --env-file`용 `~/.proxy-workbench/repair/docker-proxy.list`를 만들어요. 앱은 Docker 자격 증명을 절대 열지 않아요. Linux Engine에서는 `--add-host=host.docker.internal:host-gateway`를 추가하세요. `DOCKER_HOST`, `DOCKER_CONTEXT`, `DOCKER_CONFIG`를 설정했다면 Docker에서 직접 확인하세요.

## 5. Windows VPN 오류 코드

복구 카드의 **Windows VPN error code** (Windows VPN 오류 코드) 칸에 코드를 입력하거나 다음 오프라인 명령어를 실행하세요.

```sh
proxy-workbench diagnose vpn-error 809
```

지원하는 코드:

- **628:** 서버가 연결을 끊었어요. **설정 → 네트워크 및 인터넷 → VPN**을 여세요. 연결을 선택하고 제공업체에 주소와 VPN 유형을 확인한 뒤 다시 시도하세요.
- **691:** 로그인이 거부됐어요. VPN에서 연결 → **고급 옵션** → **로그인 정보 지우기**를 선택하세요. 정보를 다시 입력하세요. 계속되면 관리자에게 접근 권한을 확인하세요.
- **720:** 네트워크 프로토콜 협상에 실패했어요. Win+R을 누르고 `ncpa.cpl`을 입력해 VPN 속성 → **네트워킹**을 여세요. 제공업체가 요구하는 IPv4 또는 IPv6 프로토콜이 켜져 있는지 확인하세요.
- **789:** L2TP/IPsec 보안 협상에 실패했어요. VPN 속성 → **보안** → **고급 설정**을 여세요. 관리자와 함께 인증 방식, 인증서 또는 사전 공유 키를 확인하세요.
- **806:** 서버가 응답했지만 터널 연결에 실패했어요. PPTP라면 관리자에게 GRE(프로토콜 47) 확인을 요청하세요. 제공업체가 지원하면 VPN 설정에서 다른 유형을 선택하세요.
- **809:** VPN 서버가 제때 응답하지 않았어요. VPN → **고급 옵션** → **편집**을 열고 주소를 확인하세요. IPsec이라면 관리자에게 UDP 포트 500과 4500 확인을 요청하세요.
- **868:** DNS가 서버 이름을 찾지 못했어요. VPN → **고급 옵션** → **편집**을 열고 이름을 확인하세요. 맞다면 복구 카드에서 **Inspect** (검사)를 눌러 DNS를 확인하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
