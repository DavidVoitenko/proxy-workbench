---
layout: guide
lang: ko
title: "인증서 오류: 변조일까요, 일반 네트워크 문제일까요?"
description: "브라우저가 인증서를 경고할 때 위조와 시계, Wi-Fi, 회사 네트워크 문제를 구분하는 방법."
entrance: both
order: 2.5
---

# 인증서 오류: 변조일까요, 일반 네트워크 문제일까요?

[English](certificate-error.md)

브라우저가 사이트 인증서를 경고하거나 연결이 비공개가 아니라고 표시할 때 계속 진행해도 안전한지 확인해야 해요.

1. 멈추고 무시한 채 진행하지 마세요. 인증서 경고가 뜬 페이지에는 비밀번호, 카드 정보, 인증 코드를 절대 입력하지 마세요.
2. 기기의 날짜와 시간을 확인하세요. 시계나 시간대가 잘못되면 정상 인증서도 만료됐거나 아직 유효하지 않은 것처럼 보여요([Chrome 도움말](https://support.google.com/chrome/answer/6098869), [Firefox 도움말](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). 자동 시간 설정을 켜고 새로 고침하세요.
3. 공용 Wi-Fi와 낯선 사람의 서버를 확인하세요. 호텔이나 카페에서는 먼저 네트워크 로그인 페이지를 완료하세요. 무료 서버나 프록시가 켜져 있다면 연결을 끊거나 서버를 바꾸세요. [인증서 확인](../vpn/certificate-errors.md)과 앱이 공개 서버를 다루는 방법([낯선 사람의 서버로부터 보호](../vpn/strangers-servers.md))을 읽어 보세요.
4. 회사 네트워크나 백신 HTTPS 검사를 확인하세요. 경고 세부 정보를 열어 인증서 발급자를 보고 IT 관리자에게 물어보세요. Proxy Workbench에서 내 내부 HTTPS 서비스를 확인하려면 관리자가 SHA-256으로 검증한 루트 인증서 하나만 해당 사이트에 대해 승인하세요([서비스 하나용 기업 CA](../gateway/personal-ca.md), [기업 CA](../gateway/corporate-ca.md)).
5. 오프라인 Wi-Fi 전송 중에는 로컬 경고가 한 번 나타날 수 있어요. [인터넷 없이 앱 전달하기](without-internet.ko.md)로 앱을 받을 때 다른 사람의 기기에서 페이지를 열어 주기 때문에 브라우저가 경고해요. 신뢰하는 사람이 보여 준 QR 코드만 사용하세요. 숫자를 입력하기 전에 상대방 화면의 주소를 확인하세요.
6. 다른 네트워크에서도 해당 사이트 하나만 안 되는지 확인하세요. 다른 HTTPS 사이트가 정상적으로 열린다면 사이트 운영자의 인증서가 만료됐거나 잘못 설정됐을 수 있어요.

## 해결되지 않거나 이미 계속 진행했을 때

낯선 사람의 서버에서 연결을 끊고 일반 연결이나 [내 서버](own-server.ko.md)로 바꾸세요. 경고를 무시하고 비밀번호나 카드 번호를 이미 입력했다면 [얼마나 안전한가요?](is-it-safe.ko.md)의 복구 단계를 따르세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
