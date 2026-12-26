---
layout: guide
lang: ko
title: "회사에서 Proxy Workbench를 써도 되나요?"
description: "AGPL-3.0 및 GPL-3.0에 따라 상업적 및 내부 사용이 허용됩니다. 라이선스의 쉬운 설명과 IT 담당자에게 물어볼 내용입니다."
entrance: open
order: 4.8
---

# 회사에서 Proxy Workbench를 써도 되나요?

[English](use-at-work.md)

네. Proxy Workbench의 오픈소스 라이선스는 상업적 및 내부 업무를 포함해 회사에서 무료로 사용하는 것을 허용해요. 업무용 컴퓨터에 설치하거나 회사 네트워크에서 실행하기 전에 IT 관리자에게 문의하세요. 이 페이지는 법률 자문이 아니에요.

## 쉬운 말로 보는 AGPL-3.0 및 GPL-3.0

- **컴퓨터 프로그램, Python 패키지 및 컨테이너:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **Android 앱:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (Mihomo 엔진이 내장되어 있어요).
- **내부 및 상업적 사용:** 무료로 허용돼요. 한 조직 안에서 사본을 실행하는 것은 배포에 해당하지 않아요([GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **회사 내부에서만 수정한 경우:** 조직 밖의 사람이 수정본을 받거나 네트워크를 통해 사용하지 않는다면 변경 내용을 공개하지 않아도 돼요.
- **외부에 공유하거나 네트워크로 제공하는 경우:** 수정한 사본을 다른 사람에게 전달하거나, AGPL-3.0에 따라 외부 사용자가 네트워크를 통해 수정본을 사용하게 한다면 같은 라이선스로 변경된 소스 코드를 제공해야 해요([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **보증은 제공되지 않아요.** 자세한 내용: [라이선스](../program/licences.md).

## 업무용 컴퓨터와 회사 데이터

1. **먼저 IT 관리자에게 문의하세요.** 회사 정책에 따라 앱 설치, 프록시/DNS 설정 변경 또는 사내 방화벽 우회가 제한될 수 있어요.
2. **업무 데이터를 낯선 사람의 서버로 보내지 마세요.** 무료 공개 서버와 프록시는 알 수 없는 사람이 운영하며 사이트 이름과 암호화되지 않은 트래픽을 볼 수 있어요([안전한가요?](is-it-safe.ko.md)). 업무에는 승인된 회사 프록시나 [내 서버](own-server.ko.md)만 사용하세요.
3. **보안 검토를 위한 안내.** 모든 대상 호스트와 로컬 파일은 [기술 개인정보 보호 문서](../privacy-technical.md)에 정리되어 있어요. 자동 업데이트 확인은 `PROXY_WORKBENCH_UPDATES=off`로 끌 수 있어요.
4. **앱 안에서 라이선스 읽기.** 컴퓨터(현재 영어 표시)에서는 **How it works → Licenses** (작동 방식 → 라이선스)를 여세요. Android에서는 **더보기 → 도움말 → 라이선스**를 여세요.

현지 규정도 함께 확인하세요: [내 거주 지역에서 VPN이 합법인가요?](is-vpn-legal.ko.md).

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
