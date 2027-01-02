---
layout: guide
lang: ko
title: "다른 VPN 앱에서 옮겨 오기"
description: "호환되는 서버 링크, 구독, 사이트 예외 목록을 Proxy Workbench로 가져오세요."
entrance: both
order: 4.5
---

# 다른 VPN 앱에서 옮겨 오기

[English](move-from-another-app.md)

다른 VPN이나 프록시 앱에서 Proxy Workbench로 바꾸면서 연결을 끊지 않고 서버와 사이트 목록을 함께 옮기고 싶을 때 사용해요.

**옮길 수 있는 것:** 링크(`vless://`, `vmess://`, Outline 포함 `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, AmneziaVPN의 `vpn://`), `https://` 구독, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, WireGuard/AmneziaWG `.conf`, Base64 목록, `.pwopen`.

**옮길 수 없는 것:** OpenVPN(`.ovpn`), IKEv2, SoftEther, 이메일과 비밀번호로만 로그인하는 폐쇄형 유료 VPN 앱. 제공업체가 계정 패널에서 WireGuard `.conf` 파일을 준다면 대신 그 파일을 가져올 수 있어요.

1. 기존 앱(Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard, AmneziaVPN 등)에서 서버 링크나 구독 URL을 복사하거나 설정 파일을 내보내세요. 키는 비공개로 보관하세요.
2. 두 앱이 서로 충돌하지 않도록 기존 VPN 앱의 연결을 끊고 종료하세요([어떤 VPN이든 끄거나 삭제하는 방법](turn-off-vpn.ko.md)).
3. Proxy Workbench를 열고 **인터넷**으로 이동해 **내 프록시가 있음**을 누르세요.
4. 링크나 `https://` 구독을 붙여 넣거나 **사용할 수 있는 다른 형식 → 파일 열기**를 눌러 `.conf`, YAML, JSON 파일을 불러오세요. Android에서는 **더보기 → 내 서버 또는 프록시**를 연 뒤 붙여 넣기, **QR 코드 스캔** 또는 **파일 열기**를 사용하세요.
5. **확인하고 연결**을 누르세요. 직접 연결 예외 사이트(예: 은행)가 있었다면 **모든 방법 및 설정 → 연결을 거칠 사이트 선택 → 다음을 제외한 모든 사이트**에 추가하세요([VPN을 통과시킬 대상 선택하기](whole-computer.ko.md)).

## 작동하지 않을 때

- **앱이 파일을 인식하지 못해요.** `.ovpn`, IKEv2, SoftEther 설정은 우리 엔진에서 지원하지 않아요. 제공업체가 VLESS, Shadowsocks, WireGuard 내보내기를 지원하는지 확인하세요.
- **어떤 서버도 응답하지 않아요.** 기존 VPN이 완전히 꺼졌는지, 키가 만료되지 않았는지 확인하세요([내 서버 연결하기](i-have-a-key.ko.md)).
- **Proxy Workbench 자체를 다른 컴퓨터로 옮기고 있어요.** 대신 [새 컴퓨터로 옮기기](new-computer.ko.md)를 보세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
