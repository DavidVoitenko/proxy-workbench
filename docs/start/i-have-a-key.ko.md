---
layout: guide
lang: ko
title: "내 서버 연결하기"
description: "VLESS, Shadowsocks, Trojan 등 내 서버 링크를 붙여 넣고 연결하세요."
entrance: expert
order: 30
---

# 내 서버 연결하기

[English](i-have-a-key.md)

처음 시작할 때는 필요하지 않아요. [버튼 하나](connect.ko.md)가 무료 서버를 알아서 찾아요. VPN을 구매했다면 그 VPN 앱을 쓰세요. 이 페이지는 서버를 직접 운영하는 사람용이에요.

서버에서는 `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`로 시작하는 링크를 줘요. `https://`로 시작하는 링크는 서버 여러 개를 한 번에 가져올 수 있어요. 아직 서버가 없나요? [앱이 하나 설정해 줘요](own-server.ko.md).

**필요한 버튼: 확인하고 연결**

## 사용 방법

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. 첫 글자부터 마지막 글자까지 줄 전체를 복사하세요.
2. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **I have my own proxy** (내 프록시가 있어요)를 누르고 줄을 붙여 넣으세요. 이 칸은 서버 링크도 받으며 앱이 무엇을 인식했는지 보여 줘요.
4. **Check and connect** (확인하고 연결)를 누르세요.
5. **You are connected** (연결됨)이 표시되면 이전에 열리지 않던 사이트를 여세요.

<img src="../assets/screenshots/open/own-server-added.webp" alt="붙여 넣은 링크가 있는 입력란과 확인하고 연결 버튼" width="440">

**알아둘 점.** 서버 호스팅 회사는 서버의 트래픽이 어디로 가는지 볼 수 있어요. 이 링크는 내 서버를 여는 열쇠이므로 혼자만 보관하세요.

## 서버 여러 개

- 원하는 만큼 붙여 넣으세요. 앱이 가장 빠른 서버를 쓰고 하나가 실패하면 다음 서버로 넘어가요.
- 내 서버는 항상 무료 서버보다 먼저 사용해요.
- `https://` 링크는 서버가 해당 정보를 보내는 경우 남은 트래픽과 만료일도 보여 줘요.
- 휴대전화로 옮기고 싶나요? [Android](phone-android.ko.md)와 [iPhone](phone-iphone.ko.md)을 확인하세요.

## 작동하지 않을 때

- **앱이 줄을 인식하지 못해요.** 일부가 빠졌어요. 다시 복사하세요.
- **파일이나 사각형 코드 이미지예요.** Android 휴대전화에서는 **더보기**, **내 서버 또는 프록시**, **QR 코드 스캔**을 차례로 누르세요. 컴퓨터에서는 링크를 텍스트로 붙여 넣으세요. 이름이 `.pwopen`으로 끝나는 파일도 같은 곳에서 열어요. 휴대전화에서는 **파일 열기**를, 컴퓨터에서는 **What else fits** (그 외 가능한 방법)를 누른 다음 **Open the file** (파일 열기)을 누르세요.
- **응답하는 서버가 없어요.** 서버가 꺼져 있거나 여기에서 차단됐어요. 호스팅 회사 패널에서 확인하거나 [다시 설정하세요](own-server.ko.md).
- **서버가 연결을 거부했어요.** 링크가 오래됐어요. 서버에서 새 링크를 가져오세요.
- **로그인과 비밀번호가 있는 프록시가 있어요.** [내 프록시](own-proxy.ko.md)를 확인하세요.

잘 안 되나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
