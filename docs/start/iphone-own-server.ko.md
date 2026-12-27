---
layout: guide
lang: ko
title: "Apple 기기용 개인 IKEv2 서버 설정"
description: "Apple 기기용 개인 IKEv2 서버 설정 · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Apple 기기용 개인 IKEv2 서버 설정

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

호스팅 관리 화면에서 지문을 대조하세요. 주소와 SSH 키 경로, 서버 공개 키를 바꾸고 변경 내용을 확인한 뒤 설치를 승인하세요.

```sh
proxy-workbench unblock server host-key SERVER_IP
```

**1.** `preview`

```sh
proxy-workbench unblock ikev2 preview --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..."
```

**2.** `install` · strongSwan

```sh
proxy-workbench unblock ikev2 install --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..." --output iphone.mobileconfig
```

## 2. iPhone / iPad · QR

같은 Wi-Fi에서 코드를 스캔하세요. 코드는 다른 사람에게 보여 주지 마세요. VPN 설정에서 연결하세요. 수동으로만 연결하려면 프로필을 만들 때 `--no-always`를 추가하세요.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

IKEv2 서버가 `.mobileconfig` 파일을 제공한다면 **Safari**에서 열고(다른 브라우저는 파일만 저장해요) **허용**을 누른 뒤 8분 안에 **설정 → 프로파일이 다운로드됨 → 설치**를 여세요([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

iPhone의 접근 권한을 취소하려면 VPN 연결을 끊고 프로필을 삭제한 후 마지막 명령을 실행하세요.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[iPhone 기본 VPN: 가능한 것과 불가능한 것](iphone-built-in-vpn.ko.md) · [서버를 자동으로 바꿔 주는 iPhone용 VPN](iphone-auto-switch.ko.md)

문제가 해결되지 않았나요? AI에게 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
