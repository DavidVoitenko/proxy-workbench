---
layout: guide
lang: ko
title: "터미널에서 Proxy Workbench 제어하기"
description: "앱 창을 열지 않고 연결, 상태와 사이트 확인, 연결 끊기를 실행하세요."
entrance: expert
order: 35
---

# 터미널에서 Proxy Workbench 제어하기

[English](terminal-control.md)

앱 창을 열지 않고 터미널에서 연결하고 사이트가 열리는지 확인하고 끊고 싶거나, 이미 실행 중인 연결을 제어하고 싶은 경우예요.

Python 패키지에서는 명령어가 `proxy-workbench`예요. Windows 설치 프로그램에서는 `proxy-workbench-cli`예요.

1. 연결 구성 요소가 없다면 한 번만 설치하세요: `proxy-workbench unblock install`. 다운로드가 막혔다면 저장해 둔 Mihomo 압축 파일이나 `.pwopen` 파일을 `--file FILE`로 넘기세요.
2. 선택 사항: 내 키나 프록시를 저장하려면 `proxy-workbench unblock add`(줄을 붙여 넣고 Ctrl+D를 누름) 또는 `proxy-workbench unblock add --file FILE`을 실행하세요. 자동 모드를 쓸 때는 이 단계를 건너뛰세요.
3. 연결하고 이 터미널을 열어 두세요.

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   묻지 않고 공개 서버를 허용하려면 `--agree`를 추가하고, 내 키만 쓰려면 `--own`을 쓰세요. 로컬 `127.0.0.1:PORT` 프록시(HTTP 및 SOCKS5)만 열려면 `--system-proxy`를 빼세요. 5분 뒤에 자동으로 끊으려면 `--try-minutes 5`를 추가하세요.
4. 두 번째 터미널에서 상태와 사이트를 확인하세요.

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   사이트 이름 없이 `check`를 실행하면 AI 서비스를 확인해요.
5. 첫 번째 터미널에서 `Ctrl+C`를 누르거나 다른 터미널에서 `proxy-workbench unblock down`을 실행해 연결을 끊으세요.
6. 스크립트에서 쓰려면 `up`, `status`, `check`, `down` 뒤에 `--json`을 추가하세요.

## 작동하지 않을 때

- **구성 요소가 없어요 (`core_missing`).** 먼저 `proxy-workbench unblock install`을 실행하거나 `up`에 `--archive FILE`을 추가하세요.
- **저장된 키가 없어요.** `proxy-workbench unblock add`를 실행하거나 `up`에 `--auto --agree`를 넘기세요.
- **다른 터미널에서 연결이 보이지 않아요.** 두 명령어 모두에 같은 `--data FOLDER`를 넘기세요.
- **오류로 종료된 뒤 네트워크 설정이 그대로 남아 있어요.** `proxy-workbench unblock recover`를 실행하세요.
- **더 많은 옵션.** [연결에 관한 모든 것](../vpn/connection-control.md)과 [화면 없는 Linux 서버](../vpn/linux-server.md)를 보세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
