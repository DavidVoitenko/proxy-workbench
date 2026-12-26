---
layout: guide
lang: ko
title: "인터넷 없이 앱 전달하기"
description: "Wi-Fi, 코드 또는 USB 메모리를 통해 가까운 사람에게 앱과 서버를 전달하세요."
entrance: open
order: 15
---

# 인터넷 없이 앱 전달하기

[English](without-internet.md)

상대방이 다운로드 페이지를 열 수 없을 때, 앱과 작동하는 서버를 직접 전달해 줄 수 있어요.

> **누군가가 앱을 건네주었나요?** 아는 사람에게서만 받으세요. 낯선 사람이 준 프로그램은 기기에서 무엇이든 할 수 있어요.

**필요한 버튼: Share the app (앱 공유)**

## 같은 공간에 있을 때: Wi-Fi로 전달

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Share the app** (앱 공유)을 누르세요. **GitHub does not open?** (GitHub가 열리지 않나요?)를 열고 **Give it without internet** (인터넷 없이 전달하기)을 누르세요.
3. **Add the app for** (다음용 앱 추가)에서 상대방 기기의 시스템을 고르세요.
4. **Share over Wi-Fi** (Wi-Fi로 공유)를 누르세요. QR 코드와 숫자가 표시돼요.
5. 상대방이 같은 Wi-Fi에 연결한 뒤 카메라로 QR 코드를 비추고 페이지를 여세요. 브라우저가 인증서 경고를 띄울 수 있지만 정상이에요. 내 컴퓨터에 있는 페이지이기 때문이에요. 그런 다음 숫자를 입력하세요.
6. 해당 페이지에서 앱을 다운로드하고 여세요.

<img src="../assets/screenshots/open/handoff-page.webp" alt="다른 기기를 위한 코드와 숫자" width="440">

Android 휴대전화에서는 더 간단해요. **더보기**, **앱 공유**, **GitHub가 열리지 않나요?**, **Wi-Fi로 공유**를 차례로 누르세요. Wi-Fi에 인터넷이 없어도 되고 휴대전화 핫스팟이면 충분해요.

## USB 메모리로 전달할 때

1. [다운로드 페이지](https://proxyworkbench.com/download.ko.html)에서 상대방 컴퓨터용 앱을 다운로드하세요. [체크섬을 비교](../program/download-warnings.md#step-2-compare-the-checksum)하고 USB 메모리에 복사하세요.
2. Proxy Workbench를 열고 **Internet** (인터넷), **All ways and settings** (모든 방법 및 설정), **Share the app** (앱 공유)을 차례로 누르세요. **GitHub does not open?** (GitHub가 열리지 않나요?)를 열고 **Give it without internet** (인터넷 없이 전달하기)을 누른 다음 **Which servers to give** (전달할 서버)에서 서버를 고르세요.
3. **Make a file** (파일 만들기)을 누르세요. `.pwopen`으로 끝나는 파일과 비밀번호가 표시돼요.
4. 그 파일을 USB 메모리에 복사하세요. 비밀번호는 종이에 적어 따로 보관하세요.
5. 상대방 컴퓨터에 두 파일을 복사하고 [앱을 안전하게 여세요](../program/download-warnings.md#step-3-open-the-file).
6. 그 컴퓨터의 앱에서 같은 곳(**Share the app → GitHub does not open? → Give it without internet**)을 여세요. **I was given a file** (파일을 받았어요)을 누르고 `.pwopen`으로 끝나는 파일을 선택한 뒤 비밀번호를 입력하세요.
7. **Check the file** (파일 확인)을 누른 다음 **Add the servers and save the files** (서버 추가 및 파일 저장)를 누르세요. 이제 **Connect** (연결)를 누르세요.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: The file is saved and the app shows its password -->

**알아둘 점.** 내 서버를 받은 사람은 나처럼 그 서버를 쓰게 돼요. 믿을 수 있는 사람에게만 전달하세요.

## 작동하지 않을 때

- **저장된 파일을 찾지 못했어요.** 경로 옆의 **Copy** (복사)를 누르세요. Mac에서는 Finder에서 Cmd+Shift+G를 누르고 붙여 넣으세요. Windows에서는 폴더 주소 표시줄에 붙여 넣고 맨 뒤의 파일 이름을 지운 다음 Enter를 누르세요.
- **다른 컴퓨터에서 앱 일부가 없다고 나와요.** 백신 프로그램이 삭제했을 가능성이 높아요. [해결 방법](../program/download-warnings.md#the-antivirus-removes-only-the-network-component)을 확인하세요. 또는 `.pwopen` 파일에 해당 시스템용 앱을 넣었다면 **Take it from a file** (파일에서 가져오기)을 누르고 그 파일을 고르세요.
- **비밀번호가 맞지 않아요.** 종이에 적은 것과 묶음별로 비교해 보세요. 비밀번호에는 I, L, O, U 글자가 절대 들어가지 않아요.
- **브라우저가 페이지 인증서에 대해 경고해요.** 내 컴퓨터에서 여는 페이지라서 정상이에요. 숫자를 비교해 보세요.
- **상대방이 iPhone을 써요.** [iPhone 연결](phone-iphone.ko.md)을 참고하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
