---
layout: guide
lang: ko
title: "Home Assistant를 VPN 프록시로 쓰기"
description: "로컬 Home Assistant 앱을 만들어 HTTP 또는 SOCKS5 프록시 설정이 있는 기기를 내 VLESS 서버에 연결하세요."
entrance: open
order: 34.2
---

# Home Assistant를 VPN 프록시로 쓰기

[English](home-assistant-vpn.md)

64비트 Intel, AMD 또는 ARM 컴퓨터에서 Supervisor와 함께 실행되는 Home Assistant OS에서 사용할 수 있어요. 기기나 앱에 프록시, 사용자 이름, 비밀번호 입력란이 있어야 해요. 이 프록시로 보낸 요청만 프록시를 거쳐요. 다른 앱, DNS, UDP는 직접 연결될 수 있어요. TV에 게이트웨이와 DNS 입력란만 있다면 [유선 Linux 게이트웨이](home-gateway.ko.md)를 쓰세요.

이 로컬 앱은 게이트웨이와 같은 컨테이너 이미지를 써요. Supervisor가 내부 네트워크를 제공하며 Home Assistant의 경로와 DNS는 그대로 둬요. [모니터링 패널](../automation/home-assistant.md)은 별도의 앱이에요.

## 로컬에 설치하기

1. Proxy Workbench가 설치된 컴퓨터에서 파일을 쓸 수 있는 폴더를 열고 다음 명령을 실행하세요. 새 폴더 이름을 고르세요.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. `.dockerignore`를 포함해 폴더 전체를 Home Assistant의 `/addons/pw_home`으로 복사하세요(예: 로컬 Samba 공유). 이 폴더에 키를 넣지 마세요.
3. **설정 → 앱 → 앱 스토어**(이전의 **애드온**)를 여세요. 메뉴에서 업데이트를 확인하고 로컬 앱 아래에서 **Proxy Workbench Home**을 찾아 **설치**를 선택하세요. 빌드하려면 해당 버전의 게시된 이미지가 필요해요. [Supervisor 안내](https://developers.home-assistant.io/docs/apps/tutorial/)를 참고하세요.
4. **구성**을 여세요. `server`에 TLS 또는 Reality가 포함된 개인 VLESS 링크 하나를 붙여 넣으세요. `password`에는 공백 없는 12~255자의 출력 가능한 ASCII 문자로 새 무작위 비밀번호를 지정하세요. 설정과 백업에 두 비밀 정보가 모두 들어 있으므로 접근을 보호하세요.
5. 신뢰할 수 있는 홈 네트워크에서만 `7890/tcp`의 호스트 포트가 비어 있으면 `7890`으로 설정하세요. `enabled`를 켜고 저장한 뒤 **시작**을 누르세요. 앱은 수동으로 시작해요. 시작할 때마다 VPN 구성 요소를 새 임시 폴더에 내려받아요.

## 앱 하나를 연결하고 확인하기

클라이언트에서 HTTP 프록시 또는 SOCKS5를 선택하세요. Home Assistant의 로컬 주소, 선택한 포트, 사용자 이름 `workbench`, 새 비밀번호를 입력하세요. SOCKS5에서 지원한다면 원격 DNS를 선택하세요. 비밀번호는 암호화되지 않은 상태로 로컬 네트워크를 지나가요. 인터넷에서 이 포트를 열지 마세요. 클라이언트에서 직접 연결로 자동 전환하는 설정을 끄세요.

해당 앱에서 [주소를 확인하세요](check-connection.ko.md). Home Assistant 앱을 중지하고 새 페이지를 열어 보세요. 페이지가 열리면 클라이언트가 직접 연결로 바뀌는지 확인하세요.

## 되돌리기

클라이언트의 이전 프록시 설정을 복원하세요. 앱을 중지하고 `enabled`를 끈 다음 호스트 포트를 지우고 저장하세요. 더 이상 필요 없으면 비밀 정보를 지우거나 앱을 삭제하세요.

잘 안 되나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
