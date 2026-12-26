---
layout: guide
lang: ko
title: "내 서버 설정하기"
description: "작은 서버를 빌리면 앱이 다른 사람이 쓰지 않는 나만의 VPN으로 설정해 줍니다."
entrance: expert
order: 31
---

# 내 서버 설정하기

[English](own-server.md)

경험이 있는 사용자를 위한 안내예요. 다른 나라에 작은 서버를 빌리면 앱이 설정해 줘요. 다른 사람이 함께 쓰지 않으므로 속도를 혼자 쓸 수 있어요.

> **다른 안내서보다 어렵습니다.** 명령 두 줄을 입력하고 서버를 빌려 주는 호스팅 업체에 비용을 내야 해요. 터미널을 열어 본 적이 없나요? 다뤄 본 사람과 함께 진행하세요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

**필요한 버튼: Set up the server (서버 설정)**

## 먼저 서버를 빌리세요

1. Mac에서는 **터미널**, Windows에서는 **PowerShell**을 여세요. `ssh-keygen -t ed25519`를 입력하고 더 이상 묻지 않을 때까지 Enter를 누르세요. 비밀번호 대신 서버를 여는 파일이 만들어져요. 덮어쓸지 물으면 `n`을 입력하세요. 이미 파일이 있다는 뜻이에요.
2. `cat ~/.ssh/id_ed25519.pub`를 입력하세요. `ssh-ed25519`로 시작하는 한 줄이 나와요. 이 줄을 복사하세요.
3. **Debian** 또는 **Ubuntu**가 설치된 가장 작은 해외 서버를 주문하세요. 먼저 월 요금을 확인하고 연간 결제 대신 월간 결제를 고르세요. 주문 화면에서 SSH 키를 묻는 곳에 복사한 줄을 붙여 넣으세요.

## 그다음 앱이 설정하게 하세요

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **For experienced people** (고급 사용자용), **Set up my own server** (내 서버 설정)를 차례로 누르세요.
3. **Server address** (서버 주소)에 새 서버 주소를 붙여 넣으세요. **SSH key file on this computer** (이 컴퓨터의 SSH 키 파일)에는 `~/.ssh/id_ed25519`를 입력하세요.
4. **Cover site** (위장 사이트)에는 현재 위치에서 열리는 큰 해외 사이트를 입력하세요. 외부에서는 서버 대신 이 사이트가 보이게 돼요.
5. **See what will change** (바뀔 내용 보기)를 누르세요. 지문 값을 호스팅 사이트에 있는 값과 비교하세요. 다르면 여기서 멈추세요.
6. **Set up the server** (서버 설정)를 누르고 **Done** (완료)이 나올 때까지 기다리세요.
7. **Connect** (연결)를 누르세요.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: 서버에서 바뀔 내용 목록과 지문 값 -->

**알아둘 점.** 호스팅 업체는 누가 결제하는지 알고 있으며, 나중에 주소가 차단될 수도 있어요. `id_ed25519` 파일은 서버를 여는 열쇠이므로 절대 다른 사람에게 보내지 마세요.

## 작동하지 않을 때

- **“Could not work with the server.” (서버에서 작업할 수 없습니다.)** 주소를 확인하세요. 일부 업체는 `root` 대신 `ubuntu` 같은 다른 이름을 쓰니 **User** (사용자)에 입력하세요.
- **비밀번호만 받았어요.** 호스팅 사이트의 서버 콘솔을 열어 로그인하세요. 아래 명령의 `LINE` 부분을 복사한 줄로 바꿔 실행하세요. `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **호스팅 사이트에 지문 값이 없어요.** 같은 콘솔에서 `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`를 실행하세요.
- **“This cover site is not suitable.” (이 위장 사이트는 적합하지 않습니다.)** 다른 큰 사이트를 입력하세요.
- **잘 되다가 멈췄어요.** **Check the server** (서버 확인)를 누르세요. 서버 자체는 정상이라면 주소가 차단된 것일 수 있으니 호스팅 업체에 다른 주소를 요청하세요.
- **더 이상 필요 없어요.** **Remove from the server** (서버에서 제거)를 누르세요. 그런 다음 호스팅 사이트에서 서버를 삭제하세요. 그렇지 않으면 요금이 계속 청구돼요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
