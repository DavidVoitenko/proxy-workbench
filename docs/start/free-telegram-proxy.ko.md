---
layout: guide
lang: ko
title: "Telegram에서 쓸 수 있는 무료 프록시"
description: "확인된 SOCKS5 또는 MTProto 프록시를 Telegram에서 열거나, 컴퓨터에서 로컬 브리지를 사용하거나, VPN에 연결하세요."
entrance: open
order: 7.5
---

# Telegram에서 쓸 수 있는 무료 프록시

[English](free-telegram-proxy.md)

## Telegram에서 프록시 열기

1. [Telegram용 무료 프록시](https://proxyworkbench.com/telegram-proxy.ko.html) 페이지를 열고 목록을 언제 확인했는지 살펴보세요.
2. **Telegram에서 열기** 버튼을 누르고 앱에서 **프록시 연결**을 눌러 승인하세요. 앱이 열리지 않으면 **t.me를 통해 열기** 버튼을 눌러 보세요.
3. 예비 프록시를 저장하려면 대신 **하나씩 추가** 버튼을 누르세요. 누를 때마다 현재 쓸 수 있는 프록시 중 가장 빠른 3개 가운데 하나가 열려요. Telegram에서 승인한 다음 이 페이지로 돌아와 다음 프록시를 추가하세요. 한 번에 하나만 활성화돼요.

프록시 운영자는 내 IP 주소와 연결 시각을 볼 수 있어요. 메시지는 Telegram이 암호화하므로 운영자가 읽을 수 없어요. 로그인 코드는 누구에게도 알려 주지 마세요.

MTProto 프록시에 홍보 채널이 있으면 채팅 목록에 표시돼요. 확인 프로그램은 로그인 전에 이를 알아낼 수 없어요. 다른 프록시를 선택하거나 프록시를 끌 수 있어요.

## 메시지가 오지 않을 때

Telegram 프록시 설정에서 저장해 둔 예비 프록시를 선택하세요. 또는 페이지로 돌아와 **다음** 버튼을 누르고 새 주소를 열어 다시 승인하세요. 모두 응답하지 않으면 페이지를 새로고침해 목록이 업데이트됐는지 확인하거나 아래의 로컬 브리지를 사용해 보세요.

## 프록시 끄기 또는 삭제하기

휴대폰에서는 **설정 → 데이터 및 저장공간 → 프록시 설정**을 여세요. Telegram Desktop에서는 **설정 → 고급 → 연결 방식**을 여세요.

**프록시 사용** 옵션을 끄거나 **프록시 사용 안 함**을 선택하세요. 저장된 주소를 지우려면 해당 주소의 메뉴를 열고 **삭제**를 선택하세요. 다른 앱의 설정은 바뀌지 않아요.

## 목록을 확인하는 방법

GitHub에서 실행되는 프로그램이 각 SOCKS5 또는 MTProto 프록시를 통해 Telegram의 첫 요청을 10초 이상 간격으로 두 번 보내요. 페이지에는 최대 20개의 주소와 각 주소에서 측정한 두 응답 시간 중 더 긴 시간이 표시돼요. 네트워크에 따라 결과가 달라질 수 있어요. 확인은 로그인 전에 끝나며 통화 테스트나 서버 신원 확인은 하지 않아요.

공개 목록은 [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) 및 [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE))에서 가져와요.

## 컴퓨터에서 로컬 브리지 사용하기(외부 서버 불필요)

모르는 사람의 서버를 거치지 않고 컴퓨터에서 메시지를 주고받을 때 가장 적합해요.

1. Proxy Workbench를 열고 **Internet**을 선택하세요.
2. **All ways and settings → Free ways: without a server, Telegram → Telegram**을 여세요.
3. **Turn on for Telegram**을 누른 다음 **Open in Telegram**을 누르세요.
4. Telegram에서 **프록시 연결**(`127.0.0.1`)을 누르세요. 채팅하는 동안 Proxy Workbench를 계속 실행해 두세요.

자세한 단계와 나중에 끄는 방법은 [Telegram 다시 사용하기](telegram.ko.md)를 참고하세요.

## SOCKS5 프록시를 찾는 다른 방법

이 목록은 웹페이지 접속으로 확인해요. Telegram에서 쓸 수 있는지는 앱에서 직접 확인해야 해요.

- **실시간 목록에서** [servers.ko.html](https://proxyworkbench.com/servers.ko.html#links-proxies)을 열고 `proxies/socks5.txt`를 복사하세요. GitHub에서 3시간마다 확인하고 업데이트해요. GitHub가 열리지 않으면 **미러** 링크를 쓰세요. 주소 하나를 Telegram 프록시 설정에 붙여 넣으세요.
- **컴퓨터 앱에서** **Check → More settings**를 선택하세요. **What do you need?** 항목에서 **Telegram web page**를 선택하고 **Find**를 누르세요. **Copy**를 누르면 작동하는 주소 목록을 복사할 수 있어요. 또는 **Gateway**(`127.0.0.1:8899`)를 켜고 **Open in Telegram Desktop**을 누르세요. [무료 프록시 찾기](find-free-proxies.ko.md)와 [프로그램에 주소 하나만 설정하기](one-address.ko.md)도 참고하세요.
- **Android 휴대폰에서** **Workbench VPN**의 **더보기 → 무료 프록시 → 프록시 찾기**를 여세요. **SOCKS5**로 필터링한 다음 주소 하나를 복사해 Telegram 프록시 설정에 붙여 넣으세요.

## Telegram용 무료 프록시를 쓰기 전에

- **음성 및 영상 통화**는 **Telegram web page**로 테스트할 수 없어요. 공개 웹페이지가 열리는지만 확인해요. 무료 SOCKS5 프록시 대부분과 로컬 게이트웨이는 UDP를 전달하지 않아요. 통화하려면 버튼 하나로 연결한 뒤 [**Entire computer**](whole-computer.ko.md)를 켜세요. Android에서는 **Workbench VPN**에서 UDP를 지원하는 서버를 사용하세요.
- **짧은 사용 기간** 무료 프록시는 금방 작동을 멈춰요. 사용하기 직전에 다시 확인하세요.
- **안전** 무료 프록시는 모르는 사람이 운영해요. Proxy Workbench는 Telegram 로그인 코드나 비밀번호를 절대 묻지 않아요([Telegram 자주 묻는 질문](https://telegram.org/faq)). 메시지는 평소처럼 Telegram이 암호화해요.
- **내 프록시** 개인 SOCKS5 또는 MTProto 목록이 있다면 [개인 SOCKS5 및 MTProto 설정 옮기기](../gateway/telegram-profile.md)를 참고하세요.

문제가 해결되지 않았나요? AI에게 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
