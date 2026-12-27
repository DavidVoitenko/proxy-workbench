---
layout: guide
lang: ko
title: "개인 기기에서 쓰는 학생용 무료 VPN"
description: "계정이나 카드 없이 내 노트북이나 휴대전화에서 공개 학습 자료를 여세요. 학교 네트워크 규칙도 함께 지켜요."
entrance: open
order: 68
---

# 개인 기기에서 쓰는 학생용 무료 VPN

[English](free-vpn-for-students.md)

Proxy Workbench는 무료 오픈 소스이며 계정이나 은행 카드를 요구하지 않아서, 현지 규칙이 허용하는 곳에서 학생이 개인 노트북이나 휴대전화로 쓸 수 있어요. 학교나 대학이 관리하는 컴퓨터에서는 캠퍼스 정책을 따르고, 필터를 우회하는 대신 IT 부서에 차단된 학습 사이트 검토를 요청하세요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ko.html">Proxy Workbench 다운로드</a></p>

## 학습할 때 안전하게 쓰는 방법

1. 먼저 학교나 대학의 네트워크 규칙을 확인하세요([직장에서](use-at-work.ko.md), [교사와 사서](teachers-and-libraries.ko.md)).
2. 학술지나 논문은 먼저 공식 경로를 시도하세요: 도서관 프록시, [eduroam](https://eduroam.org/), [OpenAthens](https://www.openathens.net/), 또는 [Unpaywall](https://unpaywall.org/)을 통한 합법적 오픈 액세스 사본.
3. 개인 기기에서 [다운로드 페이지](https://proxyworkbench.com/download.ko.html)를 통해 Proxy Workbench를 받으세요(브라우저만 필요하면 [브라우저 확장 프로그램](extension.ko.md)을 불러오세요).
4. 대학 VPN도 함께 쓴다면 **Entire computer** (전체 컴퓨터)를 꺼 두고 캠퍼스 포털과 도서관 도메인을 **Everything except** (다음을 제외한 모든 사이트)에 넣으세요([대학 VPN 안내서](university-vpn.ko.md)).
5. 공개 참고 페이지를 볼 때 **Connect** (연결)를 누르고, 시험, 캠퍼스 포털, 이메일, 은행에 로그인하기 전에는 **Disconnect** (연결 끊기)를 누르세요.

낯선 사람의 무료 서버에는 비밀번호, 시험 로그인 정보, 개인 문서를 절대 입력하지 마세요([얼마나 안전한가요?](is-it-safe.ko.md)). 계정이나 평소 과제용으로는 [내 서버](own-server.ko.md)가 더 안정적이고 개인적으로 쓸 수 있어요.

## 대학 VPN과 함께 쓸 수 있나요?

네, 브라우저 전용 모드에서 가능해요. **Entire computer** (전체 컴퓨터)를 끈 상태로 두고 **All ways and settings** (모든 방법 및 설정) → **Choose which sites go through the connection** (연결을 거칠 사이트 선택) → **Everything except** (다음을 제외한 모든 사이트)에 모든 대학 도메인을 추가한 뒤 **Save** (저장)를 누르고 **Always hide my address** (항상 내 주소 숨기기)를 꺼 두세요([단계별 안내](university-vpn.ko.md)).

## 대학 컴퓨터에서 학습 사이트가 막혔다면?

학교나 대학이 관리하는 기기에서는 필터를 우회하지 마세요. [학교나 대학 네트워크에서 사이트가 차단됐을 때](school-or-university-block.ko.md)의 요청 양식에 정확한 주소와 강의명을 적어 IT 지원팀이나 사서에게 보내세요.

## 무료 서버로 시험을 보거나 캠퍼스 포털에 로그인해도 안전한가요?

아니요. 무료 서버는 낯선 사람 소유라서 내 IP 주소와 방문하는 사이트 이름을 볼 수 있어요. 로그인하기 전에 항상 연결을 끊거나 캠퍼스 도메인을 **Everything except** (다음을 제외한 모든 사이트)에 넣으세요.

## 작동하지 않을 때

- **캠퍼스 포털이 연결을 거부해요.** 모든 대학 하위 도메인을 **Everything except** (다음을 제외한 모든 사이트)에 추가하고 저장한 뒤 페이지를 새로고침하세요.
- **학교 관리 노트북이 설치나 프록시 설정을 막아요.** 기기 정책을 덮어쓰지 말고 캠퍼스 IT 부서에 문의하세요.
- **캠퍼스 Wi-Fi가 로그인을 요구해요.** 먼저 브라우저에서 일반 페이지를 열어 로그인하세요. 앱은 그다음에 계속 검색해요.
- **네트워크가 허용된 사이트만 열어요.** [허용된 사이트만 열릴 때](allowed-sites-only.ko.md)에서 여전히 되는 방법을 확인하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
