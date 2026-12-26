---
layout: guide
lang: ko
title: "앱 제거하기"
description: "버튼 하나로 컴퓨터 설정을 원래대로 돌린 다음 프로그램을 삭제하세요."
entrance: both
order: 5
---

# 앱 제거하기

[English](remove-the-app.md)

더 이상 Proxy Workbench가 필요 없나요? 먼저 앱이 컴퓨터 설정을 원래대로 돌려놓게 한 다음 삭제하세요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

**필요한 버튼: Remove everything from this computer (이 컴퓨터에서 모두 제거)**

## 컴퓨터에서

1. 앱을 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Remove everything from this computer** (이 컴퓨터에서 모두 제거)를 누르세요.
2. **Put everything back** (모두 되돌리기)을 누르세요. 앱이 연결을 끊고, 인터넷 설정을 복원하고, 다른 기기의 접근을 닫고, 컴퓨터 시작 시 자동 실행을 꺼요. 각 항목을 직접 확인해요.
3. **The computer is set up as before.** (컴퓨터 설정이 이전으로 돌아갔습니다.)가 표시될 때까지 기다리세요. 체크 표시가 없는 줄은 아직 남은 작업이에요.
4. 서버, 비밀번호, 결과도 더 이상 필요 없나요? **I understand that nothing can be brought back** (되돌릴 수 없다는 점을 이해함)에 체크하고 **Delete everything and close the app** (모두 삭제하고 앱 닫기)을 누르세요. 삭제 후에는 복구할 수 없어요.
5. 여기서 Telegram 프록시를 켰나요? Telegram에서 **설정 → 고급 → 연결 유형**을 열고 **프록시 사용 안 함**을 선택하세요.
6. 앱을 종료하고 프로그램을 삭제하세요.
   - **Windows:** **설정 → 앱 → 설치된 앱**을 열고 **Proxy Workbench**를 찾아 **제거**를 누르세요. 포터블 버전을 쓰나요? 해당 폴더를 삭제하세요.
   - **Mac:** **응용 프로그램**에서 **Proxy Workbench**를 **휴지통**으로 끌어다 놓으세요.
   - **Linux:** AppImage 파일을 삭제하세요.

앱이 대신 설정해 준 서버가 있나요? 1단계 전에 [여기 설명](own-server.ko.md#작동하지-않을-때)대로 **Remove from the server** (서버에서 제거)를 누르세요. 그런 다음 호스팅 사이트에서 임대를 해지하세요. 그렇지 않으면 요금이 계속 청구돼요.

## 휴대전화에서

- **Android:** Workbench VPN을 열고 **연결 끊기**를 누르세요. 그런 다음 다른 앱처럼 삭제하세요.
- **iPhone:** App Store에서 받은 앱을 삭제하세요. 앱 없이 쓰는 방법을 사용했나요? **설정 → Wi-Fi**를 열고 내 네트워크 옆의 “i”를 누른 다음 **프록시 구성**에서 **끔**을 선택하세요.

## 작동하지 않을 때

- **인터넷이 끊겼어요.** 앱을 다시 설치해 실행하고 [설정을 복원](it-does-not-work.ko.md#인터넷이-완전히-끊김)하세요. 그런 다음 다시 삭제하세요.
- **이미 프로그램을 삭제했어요.** 다시 설치해 1~3단계를 진행한 뒤 다시 삭제하세요.
- **Telegram이 연결되지 않아요.** 프록시가 아직 켜져 있으니 5단계를 진행하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
