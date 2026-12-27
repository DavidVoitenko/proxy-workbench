---
layout: guide
lang: ko
title: "내 iPhone에 맞는 한 가지 방법"
description: "짧은 질문 최대 세 개에 답하면 iPhone이나 iPad에서 차단된 사이트를 여는 한 가지 방법과 모든 단계를 보여 드려요."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# 내 iPhone에 맞는 한 가지 방법

[English](iphone.md)

App Store에는 저희가 만든 앱이 없습니다. 무료 sing-box 앱에 저희 프로필을 추가하거나 기기의 내장 VPN을 사용하세요. 다른 사람이 운영하는 서버에 대해서는 저희가 책임지지 않습니다.

[sing-box · 설정을 바꿀 수 있는 프로필](iphone-auto-switch.ko.md) · [앱과 App Store 없이 사용하기](iphone-built-in-vpn.ko.md) · [홈 화면에 Proxy Workbench 추가](iphone-home-screen.ko.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>무료 서버 안내:</strong> 모르는 사람들이 서버를 운영하며 어떤 사이트를 여는지 볼 수 있어요. 무료 서버를 통해 은행을 열거나 비밀번호를 입력하지 마세요.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="질문 {done} / {total}" data-done-label="맞는 방법이 준비됐어요" data-next-tpl="{way} 시도하기" data-announce-tpl="추천 방법: {way}" data-reset-announce="답변을 지웠어요. 첫 번째 질문부터 다시 시작하세요." markdown="1">
<section class="iphone-picker plate" aria-label="iPhone에 맞는 방법 선택" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">질문 1 / 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>처음부터 다시</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>옆에 컴퓨터가 있나요?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">예</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">아니요</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>내 키나 서버가 있나요?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">예</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">아니요</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">잘 모르겠어요</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>무엇을 열고 싶나요?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">브라우저의 사이트</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">모든 앱</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">위의 답변을 누르면 다음 단계가 보여요.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="우리 목록이 들어간 Hiddify" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>가장 잘 맞는 방법</span></p>

## 한 번 눌러 우리 목록을 넣는 Hiddify

컴퓨터 없이 iPhone이나 iPad의 모든 앱에서 작동해요. App Store에서 무료 앱 하나를 설치하고 우리 공개 서버 목록(3시간마다 확인)을 추가하면 돼요.

1. [App Store](https://apps.apple.com/app/id6596777532)에서 **Hiddify Proxy & VPN**(개발자: Holistic Resilience)을 설치하세요. 무료이며 iOS 또는 iPadOS 15.5 이상이 필요해요.
2. Hiddify를 여세요. 처음 실행할 때 **Region** (지역)에서 현재 있는 국가를 선택하고, 목록에 없으면 **Other** (기타)를 고른 뒤 **Start** (시작)를 누르세요.
3. iPhone에서 아래 버튼을 한 번 눌러 전체 서버 목록을 추가하세요(또는 [서버 페이지](https://proxyworkbench.com/servers.ko.html)를 열고 현재 있는 국가를 제외한 아무 국가 행의 **Hiddify**를 누르세요). Hiddify 열기를 허용하세요.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Hiddify에 우리 목록 추가</a></p>

4. Hiddify가 **Add profile?** (프로필을 추가할까요?)라고 물으면 **OK** (확인)를 누르고 목록이 추가될 때까지 기다리세요.
5. 큰 원형 **Tap to connect** (탭하여 연결) 버튼을 누르세요. Hiddify가 알아서 가장 빠른 서버를 고릅니다.
6. iPhone이 VPN 구성을 물으면 **허용**을 누른 뒤 iPhone 암호를 입력하세요. 한 번만 하면 돼요.
7. **Connected** (연결됨)가 표시될 때까지 기다린 다음 필요한 사이트나 앱을 여세요.

그래도 사이트가 열리지 않으면 Hiddify가 현재 있는 국가의 서버를 골랐을 수 있어요. 큰 버튼 아래의 서버 카드를 누르고 다른 국가의 서버를 선택하세요.

한 번 눌러 여는 링크가 작동하지 않으면 [서버 페이지](https://proxyworkbench.com/servers.ko.html)에서 **링크 복사**를 누르거나(옆의 **미러** 링크를 길게 눌러 복사) Hiddify 오른쪽 위의 <strong>+</strong>와 **Clipboard** (클립보드)를 차례로 누르세요. 나중에 새 목록을 받으려면 프로필 카드의 화살표 두 개 버튼을 누르세요. Hiddify는 다른 사람이 만들며 이 프로젝트가 관리하지 않아요.

<div class="caution" role="note"><p>이 무료 서버는 모르는 사람들이 운영하며 어떤 사이트를 여는지 볼 수 있어요. 비밀번호를 입력하거나 은행을 열지 마세요.</p></div>

자세한 내용: [컴퓨터 없이 iPhone에서 무료 VPN 사용하기](iphone-without-computer.ko.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">작동하지 않나요?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">다음 방법 시도</button>
    <button type="button" class="station iphone-prev" hidden>이전 방법</button>
    <a class="iphone-alt-link" href="it-does-not-work.ko.html" hidden>도움말 안내 열기</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>가장 잘 맞는 방법</span></p>

## Karing (Hiddify가 안 될 때 쓰는 두 번째 앱)

App Store에 Hiddify가 없거나 연결되지 않거나, 아래의 iPhone 단축어 자동화를 쓰고 싶다면 **Karing**을 사용하세요. Karing은 무료예요(개발자: Supernova Nebula LLC, iOS 또는 iPadOS 15.0 이상).

1. App Store에서 [Karing](https://apps.apple.com/app/id6472431552)을 설치하세요.
2. iPhone에서 [서버 페이지](https://proxyworkbench.com/servers.ko.html)를 열고 원하는 국가 행(현재 있는 국가는 피하세요)에서 **링크 복사**를 누르세요. GitHub가 열리지 않으면 옆의 **미러** 링크를 길게 눌러 대신 복사하세요.
3. Karing을 열고 **Accept & Continue** (동의 및 계속)를 누르세요. 언어를 고른 뒤 오른쪽 위의 **Next** (다음)를 누르세요. **Country Or Region** (국가 또는 지역)에서 현재 있는 곳을 선택하세요. 다른 설정은 바꾸지 말고 **Next**를 누른 뒤 마지막 화면에서 **Done** (완료)을 누르세요. 목록 추가 메뉴가 저절로 열려요.
4. **Import From Clipboard** (클립보드에서 가져오기)를 누르고 iPhone에서 붙여넣기를 물으면 허용하세요.
5. **Add Profile Link** (프로필 링크 추가) 화면에 주소가 이미 들어 있어요. **Remark** (메모)가 비어 있으면 아무 이름이나 입력하세요. 오른쪽 위의 체크 표시를 누르고 **Added successfully** (성공적으로 추가됨)가 표시될 때까지 기다린 뒤 **Ok** (확인)를 누르세요.
6. 왼쪽 위 화살표를 눌러 기본 화면으로 돌아간 뒤 아래의 빨간 방패 원형 버튼을 누르세요. iPhone이 VPN 구성을 물으면 **허용**을 누르고 암호를 입력하세요.
7. 방패가 초록색으로 바뀌면 필요한 사이트나 앱을 여세요.

VPN을 끄려면 같은 방패 버튼을 누르세요. Karing은 12시간마다 목록을 알아서 업데이트해요. 직접 새로고침하려면 **My Profiles** (내 프로필)를 열고 화살표가 있는 구름 아이콘을 누르세요. 유료 가짜 앱을 피하려면 App Store에서 개발자 이름(Supernova Nebula LLC)을 확인하세요.

<div class="caution" role="note"><p>이 무료 서버는 모르는 사람들이 운영하며 어떤 사이트를 여는지 볼 수 있어요. 비밀번호를 입력하거나 은행을 열지 마세요.</p></div>

자세한 내용: [컴퓨터 없이 iPhone에서 무료 VPN 사용하기](iphone-without-computer.ko.md#app-store에-hiddify가-없는-경우).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">작동하지 않나요?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">다음 방법 시도</button>
    <button type="button" class="station iphone-prev" hidden>이전 방법</button>
    <a class="iphone-alt-link" href="it-does-not-work.ko.html" hidden>도움말 안내 열기</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="내 키" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>가장 잘 맞는 방법</span></p>

## 내 키 또는 서버

이미 서버 링크(`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`)나 `https://` 구독이 있다면 iPhone에 바로 추가하세요. 컴퓨터 없이 작동하며 집 밖에서도 계속 쓸 수 있어요.

1. 첫 글자부터 마지막 글자까지 전체 줄을 복사하세요.
2. [App Store](https://apps.apple.com/app/id6596777532)에서 **Hiddify Proxy & VPN**(개발자: Holistic Resilience)을 설치하세요. App Store에 없으면 [Karing](https://apps.apple.com/app/id6472431552)(개발자: Supernova Nebula LLC)을 설치하세요.
3. Hiddify에서는 오른쪽 위의 <strong>+</strong>와 **Clipboard** (클립보드)를 차례로 누르세요(붙여넣기를 물으면 허용하세요). Karing에서는 **My Profiles** (내 프로필) 또는 추가 메뉴를 열고 **Import From Clipboard** (클립보드에서 가져오기)를 누른 뒤 **Remark** (메모)가 비어 있으면 이름을 입력하고 오른쪽 위의 체크 표시를 누르세요.
4. 큰 연결 버튼(Karing은 둥근 방패 버튼)을 누르세요. iPhone이 VPN 구성을 물으면 **허용**을 누르고 암호를 입력하세요.
5. 필요한 사이트나 앱을 여세요.

**로그인과 비밀번호가 있는 유료 프록시가 있거나 컴퓨터에서 QR 코드를 만들고 싶나요?** 컴퓨터에서 Proxy Workbench를 열고 **Internet** (인터넷)을 선택한 뒤 **I have my own proxy** (내 프록시가 있어요)를 누르고 줄을 붙여넣은 다음 **Check and connect** (확인 및 연결)를 누르세요. 그런 다음 **All ways and settings** (모든 방법 및 설정), **Connect a phone, a TV, a console or a router** (휴대전화, TV, 콘솔 또는 공유기 연결), **iPhone 및 Apple TV**, **With my server** (내 서버로)를 차례로 누르세요. iPhone 카메라로 코드를 스캔하고 안내 페이지를 따라가세요.

링크는 비공개로 보관하세요. 링크를 가진 사람은 누구나 서버를 쓸 수 있어요. 호스팅 업체나 프록시 판매자는 트래픽이 어디로 가는지 볼 수 있어요. 안내: [내 서버 연결하기](i-have-a-key.ko.md) · [내 프록시로 연결하기](own-proxy.ko.md) · [내 서버 직접 만들기](own-server.ko.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">작동하지 않나요?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">다음 방법 시도</button>
    <button type="button" class="station iphone-prev" hidden>이전 방법</button>
    <a class="iphone-alt-link" href="it-does-not-work.ko.html" hidden>도움말 안내 열기</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="같은 Wi-Fi의 컴퓨터" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>가장 잘 맞는 방법</span></p>

## 같은 Wi-Fi의 컴퓨터를 통해 연결 (QR 코드 하나)

iPhone에는 어떤 앱도 필요 없어요. 컴퓨터를 켜 두면 집 Wi-Fi로 Safari와 대부분의 앱에 VPN 연결을 공유해요. 아직 Proxy Workbench가 없나요? [컴퓨터용 다운로드](https://proxyworkbench.com/download.ko.html).

1. 컴퓨터에서 Proxy Workbench를 열고 **Internet** (인터넷)을 선택한 뒤 **Connect** (연결)를 누르고 **You are connected** (연결됨)가 표시될 때까지 기다리세요.
2. **All ways and settings** (모든 방법 및 설정)를 누른 다음 **Connect a phone, a TV, a console or a router** (휴대전화, TV, 콘솔 또는 공유기 연결), **iPhone 및 Apple TV**, **Without apps, over this Wi-Fi** (앱 없이 이 Wi-Fi로)를 누르세요. QR 코드가 보여요.
3. iPhone 카메라를 코드에 비추고 페이지를 여세요. 그 페이지에서 **Copy the address** (주소 복사)를 누르세요.
4. iPhone에서 **설정 → Wi-Fi**를 열고 네트워크 옆의 “i”를 누르세요.
5. 맨 아래의 **프록시 구성**을 열고 **자동**을 선택한 뒤 **URL**에 주소를 붙여넣고 **저장**을 누르세요.
6. 휴대전화 페이지로 돌아가 **Check** (확인)를 누르세요.

**알아둘 점:** 통화, 게임, 메일, 일부 메신저는 컴퓨터를 거치지 않아요(Telegram은 같은 페이지에 따로 버튼이 있어요). 한 번에 최대 8대까지 연결할 수 있어요. 컴퓨터가 꺼지거나 약 1분 30초 동안 연결이 끊기면 iPhone은 조용히 일반 인터넷으로 돌아가요. **사용이 끝나면 컴퓨터가 꺼져 있을 때 사이트가 멈추지 않도록 프록시 구성을 다시 끔으로 돌리세요.**

<div class="caution" role="note"><p>컴퓨터가 무료 서버를 사용한다면 모르는 사람들이 서버를 운영하며 어떤 사이트를 여는지 볼 수 있어요. 비밀번호를 입력하거나 은행을 열지 마세요.</p></div>

자세한 내용: [iPhone 연결: 세 가지 방법](phone-iphone.ko.md#2-앱-없이-이-wi-fi로).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">작동하지 않나요?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">다음 방법 시도</button>
    <button type="button" class="station iphone-prev" hidden>이전 방법</button>
    <a class="iphone-alt-link" href="it-does-not-work.ko.html" hidden>도움말 안내 열기</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="홈 게이트웨이" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>가장 잘 맞는 방법</span></p>

## 홈 게이트웨이 (모든 앱, iPhone에 앱 없음)

집에서 계속 켜져 있고 공유기에 이더넷 케이블로 연결된 Linux 컴퓨터용이에요(Docker가 설치된 NAS, Raspberry Pi 또는 미니 컴퓨터, [요구 사항](home-gateway.ko.md#내-환경에-맞을까요) 보기). Linux 컴퓨터의 Wi-Fi는 작동하지 않으며, Windows와 Mac의 Docker는 집 네트워크에서 컨테이너에 별도 주소를 줄 수 없어요. iPhone에는 아무것도 설치하지 않으며 집 Wi-Fi에 연결된 동안 모든 앱의 IPv4 트래픽이 게이트웨이를 거쳐요(트래픽이 비껴가지 않도록 공유기에서 IPv6를 끄세요).

1. Linux 컴퓨터의 폴더에 [compose.gateway.yml](../../compose.gateway.yml)을 다운로드하세요.
2. `ip route`에서 확인한 값으로 같은 위치에 `.env` 파일을 만드세요(값은 작은따옴표로 감싸세요).

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   내 키나 구독이 있다면 `PW_VPN_KEY='...'`에 넣고 `PW_VPN_STRANGERS`를 지우세요.
3. 컨테이너를 시작하세요: `docker compose -f compose.gateway.yml up -d`.
4. `docker compose -f compose.gateway.yml ps`에 `healthy`가 표시될 때까지 기다리세요.
5. iPhone에 넣을 정확한 숫자를 출력하세요.

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   공유기가 IPv6를 나눠 준다면 먼저 공유기 설정에서 IPv6를 끄세요. 그렇지 않으면 일부 트래픽이 VPN을 비껴가요.

6. iPhone에서 **설정 → Wi-Fi**를 열고 집 네트워크 옆의 “i”를 누르세요. **IP 구성**을 열고 **수동**을 선택한 뒤 위 출력의 **IP 주소**, **서브넷 마스크**, **라우터**를 입력하고 **저장**을 누르세요. 그다음 **DNS 구성**을 열고 **수동**을 선택해 기존 DNS 항목을 지우고 출력의 **DNS** 주소를 추가한 뒤 **저장**을 누르세요.

집을 나서거나 일반 인터넷으로 돌아가고 싶으면 **IP 구성**과 **DNS 구성**을 다시 **자동**으로 돌리세요. 응답하는 VPN 서버가 없으면 IPv4 트래픽이 직접 나가는 대신 멈춰요(공유기에서 IPv6를 껐다면 아무것도 직접 나가지 않아요).

<div class="caution" role="note"><p><code>PW_VPN_STRANGERS='yes'</code>를 쓰면 모르는 사람들이 서버를 운영하며 어떤 사이트를 여는지 볼 수 있어요(주소 숨기기가 켜져 있지 않으면 우리 목록의 은행, 결제 서비스, 판매자 계정, 공공 서비스는 직접 나가요). 무료 서버를 통해 비밀번호를 입력하거나 은행을 열지 마세요.</p></div>

자세한 내용: [집 전체 VPN: 콘솔, TV, iPhone](home-gateway.ko.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">작동하지 않나요?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">다음 방법 시도</button>
    <button type="button" class="station iphone-prev" hidden>이전 방법</button>
    <a class="iphone-alt-link" href="it-does-not-work.ko.html" hidden>도움말 안내 열기</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## 저절로 켜지게 하기

Apple의 **단축어** 앱과 **Karing**을 쓰면 선택한 앱을 열 때 iPhone이 VPN을 자동으로 켜게 할 수 있어요. iOS가 VPN 구성을 저장하도록 먼저 Karing 안에서 한 번 수동으로 연결하세요.

1. iPhone에서 **단축어** 앱을 열고 아래쪽의 **자동화** 탭으로 가세요.
2. <strong>+</strong>를 눌러 새 자동화를 만든 다음 **앱**을 선택하세요.
3. 원하는 앱을 고르고 **열릴 때**를 체크한 채 **즉시 실행**을 선택하고 **다음**을 누르세요.
4. **새로운 빈 자동화**를 누르고 **Karing**을 검색해 VPN 전환 동작을 추가한 뒤 **ON** 스위치를 켜짐으로 두세요.
5. **완료**를 누르세요. 이제 그 앱을 열면 Karing에 연결을 요청해요. 앱을 나갈 때 VPN을 끄려면 **닫힐 때**를 선택하고 같은 스위치를 끔으로 둔 두 번째 자동화를 만드세요.

**항상 연결 유지(요청 시 연결):** Karing은 iOS의 **요청 시 연결**도 지원해요. **설정 → VPN**을 열고 **Karing** 옆의 “i”를 누른 뒤 **요청 시 연결**을 켜세요(또는 Karing 안의 **Always keep connected**를 켜세요).

**Hiddify 안내:** Hiddify의 iOS 터널은 앱 안에서 시작하므로 앱을 열 때 VPN을 시작하는 iOS 단축어 동작을 제공하지 않아요(설정에는 연결이 끊겼을 때 다시 연결하는 **Always-on VPN**만 있어요). 특정 앱을 열 때 VPN이 시작되길 원하면 **Karing**을 쓰세요. 일부 iOS 버전에서는 Karing의 단축어 전환이 상태를 바꾸지 못할 수 있으니 그때는 Karing 안에서 방패를 켜세요.

</section>

더 많은 iPhone 안내: [무료 앱 5가지 비교](iphone-apps.ko.md) · [구형 iPhone (iOS 12–14)](iphone-old.ko.md) · [Wi-Fi 또는 앱별 자동 시작](iphone-auto-vpn.ko.md) · [앱 하나만 VPN 제외](iphone-exclude-app.ko.md) · [iOS 업데이트 후 안 될 때](iphone-after-update.ko.md) · [암호화된 DNS와 Wi-Fi 프록시](iphone-dns-proxy.ko.md).

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
