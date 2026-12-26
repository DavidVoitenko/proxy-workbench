---
layout: guide
lang: ko
title: "다른 사람이 인터넷에 접속하도록 돕기"
description: "하루 제한과 시간대를 정해 Proxy Workbench에서 Tor용 Snowflake 도우미를 실행하세요."
entrance: expert
order: 33.5
---

# 다른 사람이 인터넷에 접속하도록 돕기

[English](help-others-connect.md)

인터넷이 열려 있는 곳에서, 사이트에 내 IP 주소가 보이지 않도록 하면서 제한된 네트워크에 있는 사람들이 Tor에 접속하도록 도울 수 있어요.

컴퓨터 프로그램은 아직 한국어로 제공되지 않으며 영어로 표시됩니다. 따라서 여기서는 프로그램 버튼 이름을 영어로 쓰고, 뜻을 괄호 안에 적었습니다.

1. Tor Project에서 `snowflake-proxy`를 설치하세요. [Snowflake 단독 설치 안내](https://community.torproject.org/relay/setup/snowflake/)를 따라 하세요. 별도 프로그램을 설치하고 싶지 않다면 대신 [Snowflake](https://snowflake.torproject.org/)의 브라우저 확장 프로그램을 써도 돼요. 나머지 단계는 단독 프로그램 기준이에요.
2. Proxy Workbench에서 도우미 페이지를 여세요. **Internet → All ways and settings → For experienced people → Log and other tools → Help people you do not know** (인터넷 → 모든 방법 및 설정 → 고급 사용자용 → 로그 및 기타 도구 → 모르는 사람 돕기)로 이동하세요.
3. 프로그램 파일을 선택하세요. Proxy Workbench가 `snowflake-proxy`를 자동으로 찾지 못하면 **Choose…** (선택…)를 눌러 파일을 고르세요.
4. 제한을 정하세요. **People at the same time** (동시 접속 인원, 1~100), 선택 사항인 **Traffic per day, MB** (하루 트래픽, MB), 그리고 선택 사항인 현지 시간(**From what time** (시작 시간)과 **Until what time** (종료 시간))을 입력하세요. 배터리 및 데이터 요금제 네트워크 확인란을 비워 두면 자동으로 일시 중지돼요.
5. 경고를 확인하고 켜세요. **See what will change** (변경 사항 보기)를 누르고 경고를 읽은 뒤(도움을 받는 사람과 Tor Project에는 내 IP 주소가 보이고, 사이트에는 Tor 출구 서버가 보이며, 업로드 속도가 느려질 수 있어요), **I have read this and want to help** (내용을 읽었으며 돕고 싶습니다)에 표시하고 **Start helping** (도움 시작)을 누르세요.
6. 언제든 멈추거나 제한을 바꾸세요. **Stop helping** (도움 중지)을 눌러 일시 중지하고 설정을 수정하세요. 친구를 직접 돕거나 인터넷 없이 앱을 전달하려면 [가까운 사람과 인터넷 공유하기](help-relatives.ko.md)와 [인터넷 없이 앱 전달하기](without-internet.ko.md)를 확인하세요.

## 작동하지 않을 때

실제 `snowflake-proxy` 실행 파일을 골랐는지 확인하세요. 시간 칸은 둘 다 채우거나, 하루 종일 도우려면 둘 다 비워 두세요. 제한이 강한 NAT나 방화벽은 릴레이를 막을 수 있어요. 다른 방법은 [다른 사람에게 접속 허용](../vpn/access-for-others.md)을 확인하세요.

잘 안 되나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
