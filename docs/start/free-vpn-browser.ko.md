---
layout: guide
lang: ko
title: "Chrome, Edge, Firefox 무료 VPN 확장 프로그램"
description: "데스크톱 프로그램 설치나 관리자 권한 없이 Chrome, Edge, Brave, Opera, Firefox에서 오픈 소스 브라우저 확장 프로그램을 쓰세요."
entrance: open
order: 66
---

# Chrome, Edge, Firefox 무료 VPN 확장 프로그램

[English](free-vpn-browser.md)

Proxy Workbench 브라우저 확장 프로그램은 이 브라우저만 확인된 무료 프록시, 내 프록시 또는 로컬 게이트웨이로 연결해요. 무료 오픈 소스이며 계정이 필요 없고 데스크톱 프로그램 설치나 관리자 권한 없이 쓸 수 있어요.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ko.html">Proxy Workbench 다운로드</a></p>

## 브라우저 확장 프로그램 불러오기

1. [확장 프로그램 안내서](extension.ko.md#압축-파일-다운로드)에서 브라우저에 맞는 ZIP 파일을 받아(Chrome/Edge/Brave/Opera/Vivaldi/Yandex 또는 Firefox 109 이상) 계속 보관할 폴더에 압축을 푸세요.
2. **Chrome, Edge, Brave, Opera:** `chrome://extensions`(또는 `edge://extensions`, `brave://extensions`, `opera://extensions`)를 열고 **개발자 모드**를 켠 뒤 **압축해제된 확장 프로그램을 로드합니다**를 눌러 `manifest.json`이 있는 폴더를 선택하세요.
3. **Firefox:** `about:debugging#/runtime/this-firefox`를 열고 **임시 부가 기능 로드**를 눌러 `manifest.json`을 선택하세요(Firefox는 닫으면 임시 부가 기능을 지우므로 다시 시작할 때마다 불러오세요).
4. 확장 프로그램 아이콘을 클릭해 **확인된 무료 프록시**(또는 **내 프록시** / **게이트웨이**)를 고르고 **국가**를 선택한 뒤 **연결**을 누르세요.
5. 무료 프록시 경고를 한 번 읽고 배지에 **ON**이 표시될 때까지 기다렸다가, 다 쓰면 **연결 끊기**를 누르세요.

무료 프록시는 낯선 사람 소유이며 `https://`와 `wss://`만 전달해요(선택한 사이트의 일반 `http://`는 차단돼요). 비밀번호를 입력하거나 은행을 열지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)). **이 사이트만**, **이 탭만**(Firefox), **목록에 있는 사이트만**, **프록시 우회**, **연결 중 WebRTC 제한**도 선택할 수 있어요([전체 안내서](extension.ko.md)).

## 컴퓨터의 다른 프로그램도 보호하나요?

아니요. 브라우저 확장 프로그램은 해당 브라우저용 프록시일 뿐 기기 전체 VPN이 아니에요. 다른 브라우저와 데스크톱 앱은 직접 연결돼요. 컴퓨터 전체를 연결하려면 데스크톱 앱을 설치하세요([연결 안내서](connect.ko.md), [컴퓨터 전체](whole-computer.ko.md)).

## 아직 Chrome 웹 스토어나 Firefox 부가 기능에 없는 이유

확장 프로그램이 아직 브라우저 스토어에 올라와 있지 않아서 공식 ZIP 파일에서 직접 불러와야 해요. 업데이트도 자동으로 오지 않아요. 새 ZIP 파일을 받아 같은 폴더의 파일을 교체한 뒤 확장 프로그램 카드를 새로고침하세요.

## Mac의 Safari는 어떤가요?

Safari는 별도의 네이티브 확장 프로그램과 Apple 서명이 필요하므로 두 압축 파일 모두 작동하지 않아요. 대신 Mac 데스크톱 앱을 설치하세요. Safari가 시스템 프록시를 자동으로 사용해요([Mac의 Safari 안내서](safari-mac.ko.md)).

## 작동하지 않을 때

- **개발자 모드를 켤 수 없어요.** 회사나 학교 정책이 이 브라우저에서 수동 확장 프로그램을 막고 있어요.
- **12번 시도했는데 작동하는 프록시를 못 찾았어요.** 다른 국가를 고르거나 **목록 새로고침**을 누르거나 나중에 다시 시도하세요.
- **은행이나 로컬 사이트가 열리지 않아요.** **프록시 우회**에 해당 도메인을 추가하고 **저장**을 누르세요.
- **GitHub와 미러가 차단됐어요.** 대신 **내 프록시** 또는 로컬 **게이트웨이** 모드를 사용하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
