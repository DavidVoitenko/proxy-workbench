---
layout: guide
lang: ko
title: "교사와 사서를 위한 안내"
description: "관리자 권한 없이 공용 컴퓨터에 Proxy Workbench를 설정하고 방문객에게 안전한 사용법을 안내하세요."
entrance: open
order: 4.9
---

# 교사와 사서를 위한 안내

[English](teachers-and-libraries.md)

학교나 도서관의 공용 컴퓨터를 관리하면서 관리자 권한 없이 깔끔하게 앱을 설정하고 방문객에게 안전한 사용법을 안내하고 싶나요?

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. 먼저 현지 규정을 확인하세요. 학교나 도서관 정책([직장에서 Proxy Workbench를 써도 되나요?](use-at-work.ko.md), [계정 없음, 광고 없음](no-account-no-ads.ko.md))을 확인하고, 관리되는 기기의 네트워크 설정을 바꾸기 전에 IT 관리자에게 문의하세요.
2. 관리자 권한 없이 포터블 버전을 사용하세요. Windows 포터블 ZIP 파일을 쓰기 가능한 사용자 폴더에 압축을 풀거나 Linux AppImage를 실행하세요. 둘 다 시스템 서비스를 설치하지 않아요([포터블 모드](../program/portable.md)). 먼저 SHA-256 합계를 확인하세요([다운로드 경고](../program/download-warnings.md)).
3. 방문객마다 별도의 게스트 세션을 제공하세요. 공용 기기에 비밀번호나 개인 서버 링크를 절대 저장하지 마세요. 사용 후에는 **Disconnect** (연결 끊기)를 누르고 앱을 종료한 뒤 게스트 세션을 끝내세요. [정리 명령](../privacy.md)을 실행해도 설정, 개인 항목, 백업, 브라우저 데이터는 유지돼요.
4. 세 가지 간단한 규칙을 알려 주세요. 무료 서버는 낯선 사람이 운영하므로 공개 열람에만 사용하고 비밀번호, 이메일, 은행 업무에는 절대 쓰지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)). [인증서 오류](certificate-error.ko.md)가 뜨는 페이지는 닫으세요. 사용이 끝나면 **Disconnect** (연결 끊기)를 누르세요([VPN 끄기 또는 삭제](turn-off-vpn.ko.md)).
5. 방문객이 본인 기기에서 안전하게 시작하도록 도와주세요. 네트워크 요청이 없는 내장 브라우저 데모를 보여 주거나 검증된 파일을 오프라인으로 전달하세요([인터넷 없이 앱 전달하기](without-internet.ko.md)).

## 작동하지 않을 때

파일이 사라지면 폴더 쓰기 권한과 백신 격리 목록을 확인하세요([다운로드 경고](../program/download-warnings.md)). 네트워크가 몇 개의 사이트만 통과시킨다면 [허용된 사이트만 열려요](allowed-sites-only.ko.md)를 참고하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
