---
layout: guide
lang: ko
title: "허용된 사이트만 열리는 네트워크용 내 진입 서버"
description: "더 결제하기 전에 주소를 먼저 확인하고, 두 대의 서버를 하나의 출구로 연결하세요."
entrance: expert
order: 32
---

# 허용된 사이트만 열리는 네트워크용 내 진입 서버

[English](own-entry-server.md)

먼저 [허용된 사이트만 열리는 경우](allowed-sites-only.ko.md)를 읽어 보세요. 비용, 누가 나를 알 수 있는지, 왜 결과를 장담할 수 없는지 나와 있어요.

현재 앱은 한 국가의 허용된 사이트 목록만 알고 있으며, 이 방법에는 그 목록이 필요해요. 다른 곳에서는 첫 확인에서 분명한 답이 나오지 않아요.

[해외에 둔 내 서버](own-server.ko.md)와 해당 국가 안에 둘 두 번째 서버(진입 서버) 비용이 필요해요. 더 진행하기 전에 네트워크가 그 주소를 통과시키는지 앱이 먼저 확인해요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

**필요한 버튼: Check from this computer (이 컴퓨터에서 확인)**

## 할 일

Proxy Workbench를 열고 왼쪽에서 **Internet** (인터넷)을 선택하세요. 아직 앱이 없나요? [다운로드](https://proxyworkbench.com/download.ko.html)한 다음 [안전하게 여세요](../program/download-warnings.md#if-your-system-warns-about-a-download). **All ways and settings → Find out why a site does not open** (모든 방법 및 설정 → 사이트가 열리지 않는 이유 알아보기)을 누른 다음 **Only a few sites open here** (여기서는 일부 사이트만 열림)를 누르세요. 앱이 7단계로 안내해요.

1. **네트워크 확인.** 모든 VPN을 끄고 컴퓨터를 [휴대전화 핫스팟](allowed-sites-only.ko.md#컴퓨터에서)에 연결하세요. **Check from this computer** (이 컴퓨터에서 확인)를 누르세요.
2. **해외 서버.** 해외에 있는 내 서버를 선택하고 **Continue** (계속)를 누르세요.
3. **서버 명의.** 경고를 읽어 보세요. 동의할 때만 진행하세요. **I understand that the provider knows who I am** (제공업체가 내 신원을 안다는 점을 이해함)에 체크하고 **Continue** (계속)를 누르세요.
4. **국가 안에 서버 임대.** 시간 단위로 결제되는 가장 저렴한 서버를 주문하세요. 앱이 `ssh-ed25519`로 시작하는 줄을 보여 줘요. 주문 시 SSH 키를 묻는 칸에 붙여 넣으세요. 새 서버 주소를 입력하고 **Continue** (계속)를 누르세요.
5. **주소 확인.** 다시 휴대전화 핫스팟에서 **Check from this computer** (이 컴퓨터에서 확인)를 누르세요. 이 확인이 핵심이에요.
   - **주소가 열려요.** 6단계로 가세요.
   - **열리지 않아요.** 먼저 새 주소를 주문한 다음 기존 서버를 삭제하세요. 그렇지 않으면 같은 주소를 다시 받을 수 있어요. 새 주소를 입력하고 **Take another address** (다른 주소 사용)를 누르세요.
6. **서버 설정.** 컴퓨터를 평소 인터넷에 연결하고 **Start setting up** (설정 시작)을 누르세요. 지문 값을 호스팅 사이트에 표시된 값과 비교하세요. 같으면 **They are the same** (일치함)을 누르고 변경 목록을 읽은 다음 **Set up the server** (서버 설정)를 누르세요.
7. **두 서버 함께 확인.** 다시 핫스팟으로 돌아가 **Check from this computer** (이 컴퓨터에서 확인)를 누르세요. **Everything works** (모두 작동함)가 표시되면 **Connect** (연결)를 누르세요.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: 네트워크가 진입 서버 주소를 통과시키는지 표시하는 앱 화면 -->

**알아둘 점.** 얼마까지 쓸 수 있는지 미리 정해 두세요. 앱이 결제한 금액을 더해 지금까지 쓴 비용을 보여 줘요.

## 작동하지 않을 때

- **세 주소가 연속으로 통과하지 못했어요.** **Another provider** (다른 제공업체)를 누르거나 여기서 멈추세요. 같은 곳에서 더 시도해도 해결되는 경우가 드물어요.
- **이 컴퓨터에서 확인할 수 없어요.** **Ask someone who is there** (현지에 있는 사람에게 요청)로 링크를 만드세요. 그 사람이 앱에서 링크를 열어 확인한 뒤 답을 보내 주면 돼요.
- **잘 되다가 멈췄어요.** 같은 화면을 열고 다시 확인하세요. 앱이 두 서버 중 어느 쪽이 응답하지 않는지 알려 줘요.
- **그만두기로 했어요.** 호스팅 사이트에서 두 서버를 모두 삭제하세요. 그렇지 않으면 요금이 계속 청구돼요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
