---
layout: guide
lang: ko
title: "Linux 전체를 하나의 주소로 보내기"
description: "시험 실행과 확인 단계를 거쳐 Linux 시스템 전체를 프록시나 서버 주소 하나로 통과시키세요."
entrance: expert
order: 36
---

# Linux 전체를 하나의 주소로 보내기

[English](linux-whole-system.md)

브라우저 프록시 설정만으로는 터미널 도구, 백그라운드 서비스, 여러 Linux 앱이 그대로 직접 연결돼요. 준비된 명령과 확인 단계를 이용해 Linux 컴퓨터 전체를 주소 하나로 보낼 수 있어요.

전체 보호(`--device --kill-switch`)는 root 권한으로 실행되며 Linux 커널 5.12 이상이 필요해요(자동 시작에는 `systemd` 필요). 사용자마다 키가 따로 저장되므로 모든 단계에서 `sudo`를 그대로 붙이세요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. root용 Mihomo 구성 요소를 설치하세요: `sudo proxy-workbench unblock install`.
2. 주소를 저장하세요(`socks5://user:pass@host:port`, `http://...` 같은 프록시 또는 `vless://...`, `wireguard://...` 같은 서버 링크): `sudo proxy-workbench unblock add`를 실행하고 주소를 붙여 넣은 뒤 Ctrl+D를 누르세요. 스킴 없는 일반 `host:port` 프록시는 `--kind socks5` 또는 `--kind http`를 추가하세요.
3. 연결이 끊겨도 자동으로 원상 복구되도록 먼저 5분 시험 모드로 시작하세요.

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   SSH 환경에서는 앱이 SSH 포트를 찾아 열린 상태로 유지해요. 포트를 찾지 못하면 `--open-port 22`를 추가하세요. 확인이 끝나면 `--try-minutes 5`를 빼세요(공개 서버는 `--own` 대신 `--auto --agree` 사용).
4. 두 번째 터미널에서 상태와 외부에 보이는 출구 주소를 확인하세요.

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. `Ctrl+C` 또는 `sudo proxy-workbench unblock down`으로 연결을 끊으세요. Linux 부팅 시 자동으로 시작하려면 아래를 실행하세요.

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

그래픽 창이 있는 Linux 데스크톱에서는 대신 **Internet → All ways and settings → Entire computer** (인터넷 → 모든 방법 및 설정 → 전체 컴퓨터)를 켜세요(`polkit`/`pkexec` 필요, [VPN을 통과시킬 대상 선택하기](whole-computer.ko.md) 참고).

## 작동하지 않을 때

- **다른 VPN(WireGuard, Tailscale)이 켜져 있어요.** 기존 터널을 유지하려고 `--device`가 실행을 거부해요. 먼저 다른 VPN을 끄거나 직접 SSH로 접속하세요.
- **root에 키가 없다고 나와요.** `sudo` 없이 `add`를 실행하면 일반 사용자 계정에 키가 저장돼요. `sudo proxy-workbench unblock add`를 다시 실행하세요.
- **외부에서 들어오는 서비스 포트를 열어 두어야 해요.** `--open-port PORT`를 추가하세요(호스트 자체의 TCP만 해당하며 Docker 컨테이너는 킬 스위치로 계속 차단돼요).
- **자세한 내용.** [화면 없는 Linux 서버](../vpn/linux-server.md)를 보세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
