---
layout: guide
lang: ko
title: "Windows 7: 새 컴퓨터의 VPN 공유받기"
description: "집에 있는 새 컴퓨터에서 실행 중인 Proxy Workbench를 통해 Windows 7 PC의 브라우저를 연결해요."
entrance: open
order: 40
---

# Windows 7: 새 컴퓨터의 VPN 공유받기

[English](windows-7.md)

Proxy Workbench는 Windows 7에서 실행되지 않아요. 그래서 오래된 Windows 7 컴퓨터는 같은 집 네트워크에 있는 새 컴퓨터의 VPN을 빌려 쓸 수 있어요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. 같은 집 네트워크에 있는 새 Windows, macOS 또는 Linux 컴퓨터에서 Proxy Workbench를 열고 **Internet** (인터넷)으로 이동해 **Connect** (연결)를 누르세요.
2. **All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Console, or a TV with a proxy setting** (모든 방법 및 설정 → 휴대전화, TV, 콘솔 또는 라우터 연결 → TV 및 콘솔 → 콘솔 또는 프록시 설정이 있는 TV)을 연 다음 **Show the address and the port** (주소와 포트 보기)를 누르세요. **Address** (주소)와 **Port** (포트, 보통 `8888`, `8080`, `3128`)를 적어 두세요.
3. Windows 7 PC를 같은 집 공유기(게스트 네트워크가 아닌 Wi-Fi 또는 유선)에 연결하세요.
4. Windows 7에서 **제어판 → 네트워크 및 인터넷 → 인터넷 옵션 → 연결 → LAN 설정**을 여세요.
5. **사용자 LAN에 프록시 서버 사용**에 체크하고 새 컴퓨터의 **주소**와 **포트**를 입력한 다음 **로컬 주소에 프록시 서버 사용 안 함**에 체크하고 **확인**을 두 번 누르세요.
6. Windows 7에서 아무 웹 페이지나 열어 보세요(처음에는 실패할 수 있어요). 그런 다음 새 컴퓨터에서 **Yes, allow** (예, 허용)를 누르고 페이지를 새로 고치세요.

[Microsoft는 2020년 1월 Windows 7 보안 업데이트를 종료했어요](https://learn.microsoft.com/en-us/lifecycle/products/windows-7). Windows 7에서는 온라인 뱅킹, 이메일 비밀번호, 민감한 계정을 쓰지 말고, 낯선 사람의 무료 서버로 로그인 정보도 보내지 마세요([안전한가요?](is-it-safe.ko.md)).

일부 프로그램은 Windows LAN 프록시 설정을 무시해요. Firefox에서는 **시스템 프록시 설정 사용**을 선택하거나 같은 주소와 포트를 직접 입력하세요. 새 컴퓨터를 끄거나 공유를 멈추면 Windows 7에서 인터넷이 다시 되도록 **사용자 LAN에 프록시 서버 사용** 체크를 해제하세요.

## 작동하지 않을 때

- **새 컴퓨터가 허용 여부를 묻지 않아요.** 두 PC가 게스트 네트워크가 아닌 같은 네트워크에 연결되어 있는지 확인하세요. 새 PC의 방화벽이 들어오는 연결을 물으면 허용하세요.
- **잘 되다가 다시 시작한 뒤 멈췄어요.** 공유기가 새 컴퓨터에 다른 주소를 주었을 수 있어요. 앱 화면에서 주소를 확인하고 Windows 7의 주소를 업데이트하세요.
- **공유를 멈춘 뒤 인터넷이 안 돼요.** Windows 7의 **LAN 설정**에서 **사용자 LAN에 프록시 서버 사용** 체크를 해제하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
