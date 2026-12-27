---
layout: guide
lang: ko
title: "소규모 사무실, 퇴사자 처리 및 클라이언트 프로필"
description: "최대 10명과 접속 권한을 공유하고, 퇴사 시 권한을 회수하며, 에이전시 클라이언트 계정을 분리하세요."
entrance: expert
order: 34
---

# 소규모 사무실, 퇴사자 처리 및 클라이언트 프로필

[English](small-team.md)

소규모 팀이나 에이전시를 운영하며 최대 10명을 초대하고, 직원이 떠날 때 접속 권한을 끊으며, 클라이언트 계정을 따로 관리해야 하나요?

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. 먼저 신뢰할 수 있는 서버를 준비하세요. 라이선스와 직장 규정([직장에서 Proxy Workbench를 써도 되나요?](use-at-work.ko.md))을 확인하세요. 업무 데이터에는 절대 낯선 사람의 무료 서버를 쓰지 말고 [내 서버](own-server.ko.md)나 팀이 결제한 프록시를 사용하세요.
2. 한도와 만료 기간을 정해 최대 10명을 초대하세요. **Internet → All ways and settings → For experienced people → Share my internet** (인터넷 → 모든 방법 및 설정 → 고급 사용자용 → 내 인터넷 공유)에서 게스트 수(최대 20명), 1인당 일일 트래픽과 기간(1~365일)을 설정하고 열린 포트를 미리 본 뒤 각 사람에게 개별 초대장을 보내세요([다른 사람에게 접속 허용](../vpn/access-for-others.md)). 게스트가 여는 사이트에는 내 IP 주소가 보여요. 기기별 개인 구독(최대 32개 활성 권한, 60초~90일)에는 [기기 권한](../vpn/vpn-grants.md)을 사용하세요. 풀이나 컬렉션에 대한 읽기 전용 API v1 접속에는 [팀 접속](../gateway/team-access.md)을 사용하세요.
3. 직원이 떠나면 접속 권한을 회수하세요. **Share my internet** (내 인터넷 공유)에서 해당 사람의 줄에 있는 **Turn off** (끄기)를 눌러 다른 사람들은 계속 쓸 수 있게 하세요(Hysteria 2 게스트는 다시 연결해야 할 수 있어요). 기기 구독의 경우 **Sources → Manage device access** (소스 → 기기 접속 관리)를 열고 **Revoke access** (접속 회수)를 선택하세요(또는 `vpn-grants revoke` 실행). API 키는 `team-access revoke --key-id <ID>`를 실행하세요.
4. 공용 고정 키를 교체하세요. 구독을 회수하면 이후 다운로드는 막히지만 이전 기기에 이미 저장된 고정 서버 키는 지워지지 않아요. 서버에서 해당 키를 교체하세요.
5. 에이전시 클라이언트 계정을 분리하세요(클라이언트 허가 필요). 각 클라이언트의 전용 프록시를 **My proxies** (내 프록시)에 보관하거나 **Rotating Gateway → Group ports** (회전 게이트웨이 → 그룹 포트)에서 클라이언트별로 로컬 TCP 포트를 하나씩 만드세요([그룹 포트](../gateway/group-ports.md)).
6. 각 클라이언트 포트를 별도의 브라우저 프로필에 연결하세요. 브라우저 확장 프로그램용으로 포트를 내보내거나([브라우저 그룹](../gateway/browser-groups.md)) **To an antidetect browser** (안티디텍트 브라우저로 보내기)로 각 프로필에 전송하세요([안티디텍트 브라우저](../gateway/antidetect.md)).

## 작동하지 않을 때

인터넷 제공업체가 들어오는 공유 연결을 차단한다면 [내 서버](own-server.ko.md) 사용을 고려하세요. 앱을 다시 시작하면 그룹 포트는 꺼진 상태로 시작하므로 필요할 때 다시 켜세요. 퇴사한 팀원이 계속 연결된다면 기기에 별도의 고정 키가 복사되어 있지 않은지 확인하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
