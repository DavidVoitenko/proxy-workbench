---
layout: guide
lang: ko
title: "VPN Gate와 무료 공개 서버"
description: "Proxy Workbench에는 VPN Gate 중계 서버가 없으며, 대신 자체 무료 서버 목록에 연결하는 방법을 안내해요."
entrance: open
order: 42
---

# VPN Gate와 무료 공개 서버

[English](vpn-gate.md)

쓰쿠바 대학교 프로젝트인 [VPN Gate](https://www.vpngate.net/) 같은 무료 자원봉사 서버를 찾거나, Proxy Workbench에서 VPN Gate `.ovpn` 파일을 열려는 경우예요.

Proxy Workbench에는 VPN Gate 서버가 포함되지 **않으며** `.ovpn`, SoftEther, L2TP/IPsec, MS-SSTP 프로필을 열 수 없어요. 대신 [실시간 서버 페이지](https://proxyworkbench.com/servers.ko.html)에서 3시간마다 새로 고치는 자체 무료 공개 서버 목록(VLESS, VMess, Shadowsocks, Trojan, Hysteria2 등)을 사용해요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 **Internet** (인터넷)으로 이동해 **Connect** (연결)를 누르세요. **Got it, connect** (알겠어요, 연결)로 무료 서버를 한 번 허용하세요.
2. 일본이나 다른 국가가 필요한가요? **Country** (국가, Android에서는 **국가**)를 누르고 국가 이름이나 `JP`를 입력해 선택하세요([국가 선택](choose-country.ko.md)).
3. 지금 어느 국가가 응답하는지 보려면 [서버 페이지](https://proxyworkbench.com/servers.ko.html)를 확인하세요.
4. 꼭 VPN Gate의 SoftEther, OpenVPN, L2TP/IPsec 중계 서버가 필요하다면 [vpngate.net](https://www.vpngate.net/)에서 직접 받아 해당 프로토콜을 지원하는 클라이언트로 쓰세요.

VPN Gate 자원봉사 서버와 이 앱의 무료 공개 서버는 모두 낯선 사람이 운영하며 내가 어떤 사이트를 여는지 볼 수 있어요. 비밀번호를 입력하거나 온라인 뱅킹을 쓸 때는 절대 사용하지 마세요([안전한가요?](is-it-safe.ko.md)).

## 작동하지 않을 때

- **`.ovpn` 파일이 거부돼요.** Proxy Workbench는 OpenVPN이나 SoftEther를 지원하지 않아요. 내장 무료 서버를 쓰거나 VPN Gate 설정 파일은 권장 클라이언트에서 여세요.
- **원하는 국가에 작동하는 서버가 없어요.** **Search for more** (계속 찾기, Android에서는 **계속 찾기**)를 누르거나 지금 응답하는 가까운 국가를 선택하세요.
- **매일 안정적인 서버가 필요해요.** 무료 공개 서버는 생겼다가 사라져요. [내 서버](own-server.ko.md)를 생각해 보세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
