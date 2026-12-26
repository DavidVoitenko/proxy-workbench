---
layout: guide
lang: ko
title: "Android TV, Google TV, TV 박스, Apple TV, Samsung, LG"
description: "Android TV, Google TV, Fire TV에 앱을 설치하고 Apple TV, Samsung, LG에서 쓸 수 있는 방법을 확인하세요."
entrance: open
order: 20
---

# Android TV, Google TV, TV 박스, Apple TV, Samsung, LG

[English](android-tv.md)

Android TV, Google TV, TV 박스, Fire TV(APK 파일을 설치할 수 있는 기기)에서는 TV에 앱을 직접 설치할 수 있어요. Android가 없는 TV와 Apple TV에서는 공유기, 전체 화면 미러링, HDMI 케이블 또는 가능한 경우 프록시 설정을 사용하세요.

TV의 운영체제를 잘 모르겠나요? [내 TV에 맞는 방법](tv-brands.ko.md)을 확인하세요. Fire TV Stick은 [Fire TV](fire-tv.ko.md)(Fire OS 8 이상 필요)를 보세요. Tizen과 webOS는 [Samsung과 LG](tv-samsung-lg.ko.md)를 보세요.

**필요한 버튼: 연결**

## Android TV, Google TV, TV 박스 또는 Fire TV에서

Android 10 이상이 필요해요. `android-arm64.apk`를 받으세요. TV에서 거부하면 `android-armv7.apk`를 받으세요. 자세한 내용은 [어떤 파일을 받아야 하나요](../phone/personal-vpn-android.md#which-file-to-take)를 확인하세요.

### TV에 APK 넣는 방법

- **TV의 브라우저 또는 Downloader 이용.** TV에서 브라우저나 Downloader 앱을 열고 [다운로드 페이지](https://proxyworkbench.com/download.ko.html)로 가서 Android APK를 받으세요.
- **USB 메모리 이용.** 컴퓨터에서 APK를 받아 USB 메모리에 복사하고 TV에 꽂은 뒤 파일 관리자로 여세요.
- **Android 휴대전화에서 Wi-Fi로 공유.** 휴대전화에서 **Workbench VPN**을 열고 **더보기 → 앱 공유 → GitHub가 열리지 않나요? → Wi-Fi로 공유**를 누르세요. 같은 Wi-Fi에 있는 TV의 브라우저나 Downloader에서 휴대전화에 표시된 주소를 열고 숫자를 입력하면 인터넷 없이도 APK를 받을 수 있어요.

### 설치 허용하고 리모컨으로 연결하기

메뉴 이름은 시스템 버전에 따라 조금씩 다를 수 있어요.

- Android TV와 Google TV에서는 설정 → 시스템 → 정보(구형 Android TV: 설정 → 기기 환경설정 → 정보)를 열고 Android TV OS 빌드(또는 빌드)에서 OK를 7번 눌러 개발자 옵션을 켜세요. 그다음 설정 → 앱 → 보안 및 제한(또는 특수 앱 액세스 → 알 수 없는 앱 설치)을 열고 브라우저, Downloader 또는 파일 관리자를 허용하세요.
- Fire TV에서는 Settings → My Fire TV(또는 Device & Software) → About을 열고 기기 이름에서 Select를 7번 눌러 Developer Options를 켠 다음, 뒤로 가기를 눌러 Developer Options를 열고 Downloader나 브라우저의 Install Unknown Apps(또는 Apps from Unknown Sources)를 켜세요.

1. APK를 설치하고 TV 앱 목록에서 **Workbench VPN**을 여세요.
2. 현재 선택된 항목에 밝은 테두리가 표시돼요. 큰 **연결** 버튼이 먼저 선택되어 있으니 **OK**를 누르세요.
3. 방향키로 **알겠어요, 연결** 또는 **낯선 사람의 서버 제외**를 고른 다음 Android VPN 권한 요청을 승인하세요. 뒤로 가기는 이전 화면으로 돌아가며, 마지막 줄에서 아래로 누르면 하단 탭으로 이동해요.
4. 설치가 끝나면 브라우저나 Downloader의 알 수 없는 앱 설치 권한을 끄세요.
5. TV를 다시 켰을 때 자동으로 시작하려면 **더보기 → 자동으로 켜기**를 열고 Android 설정에서 항상 켜진 VPN을 활성화하세요.

앱이 TV에서 직접 실행되면 스토어, 동영상, 다운로드, 앱이 모두 VPN을 거쳐요. **더보기 → VPN을 사용할 앱**에서 끈 앱은 직접 연결돼요. 선택한 서버가 UDP를 통과시키면 UDP 온라인 게임도 작동해요.

앱을 설치하고 싶지 않다면 Android TV와 Google TV에서도 설정 → 네트워크 및 인터넷 → Wi-Fi 네트워크 → 프록시 설정 → 수동에서 수동 프록시를 쓸 수 있어요. 휴대전화나 컴퓨터에서 공유하는 방법은 [TV, 콘솔 또는 공유기](tv-console-router.ko.md)에 나와 있지만, 앱을 직접 설치하는 편이 더 좋아요.

## Android가 없는 TV: Samsung, LG 및 기타

대부분의 가정용 Samsung(Tizen) 및 LG(webOS) TV는 네트워크 메뉴에 프록시 설정이 없고 IP와 DNS만 있어요. 수동 프록시는 일부 구형이나 상업용 모델에만 있어요.

- **Apple TV(tvOS).** 일반 가정용 Apple TV 모델의 Wi-Fi나 네트워크 설정에는 수동 프록시 메뉴가 없어요(tvOS 프록시는 MDM이나 Apple Configurator 구성 프로필로만 설정할 수 있어요). App Store의 무료 VPN 앱(tvOS 17 이상), 홈 게이트웨이, 공유기, AirPlay 전체 화면 미러링 또는 HDMI 케이블을 사용하세요. [VPN으로 Apple TV 사용하기](apple-tv.ko.md)를 확인하세요.
- **TV에 프록시 설정이 있는 경우.** Android 휴대전화(**더보기 → VPN 공유**)나 컴퓨터(**All ways and settings** (모든 방법 및 설정) → **Connect a phone, a TV, a console or a router** (휴대전화, TV, 콘솔 또는 공유기 연결) → **TV and console** (TV 및 콘솔))에서 VPN을 공유하세요. TV 프록시 메뉴에 주소와 포트를 입력하고 로그인과 비밀번호는 비워 둔 다음 **허용**을 누르세요. 프록시를 통하면 스토어, 동영상, 다운로드가 VPN을 거쳐요(TCP만 지원). UDP 온라인 게임과 TV 프록시를 무시하는 앱은 VPN을 거치지 않아요. 공유를 중지하면 TV에서 프록시를 꺼야 인터넷이 다시 연결돼요.
- **HDMI 케이블 또는 전체 화면 미러링.** Proxy Workbench가 실행 중인 컴퓨터를 HDMI 케이블로 TV에 연결하고 컴퓨터에서 동영상을 여세요. 동영상 플레이어 안의 전송이나 AirPlay 버튼은 TV가 VPN을 거치지 않고 영상을 직접 받기 때문에 도움이 되지 않아요. 대신 전체 화면을 미러링하세요(일부 유료 서비스는 미러링을 금지해요).
- **Linux 홈 게이트웨이.** 공유기에 이더넷 케이블로 연결되고 Docker가 실행 중인 상시 가동 Linux 컴퓨터가 있다면 [집 전체 VPN](home-gateway.ko.md)을 실행하고 공유기를 건드리지 않은 채 Samsung, LG, Apple TV에 IP, 게이트웨이, DNS만 입력할 수 있어요.
- **공유기.** WireGuard나 OpenClash가 있는 공유기와 [내 서버](i-have-a-key.ko.md)를 쓰면 컴퓨터가 꺼져 있어도 작동해요. [TV, 콘솔 또는 공유기](tv-console-router.ko.md)를 확인하세요.

## 작동하지 않을 때

- **APK가 설치되지 않아요.** `android-armv7.apk`를 시도하고 기기가 Android 10 이상인지 확인하세요.
- **TV 박스가 Android VPN 권한 창을 띄우지 않아요.** 일부 TV 박스는 해당 대화상자를 제거해 두었고 앱이 이를 알려 줘요. 대신 HDMI 케이블이나 공유기를 사용하세요.
- **Samsung, LG, Apple TV에 프록시 메뉴가 없어요.** 일반 Tizen, webOS, tvOS 모델에서는 정상이에요. 공유기, 전체 화면 미러링 또는 HDMI 케이블을 사용하세요.
- **공유를 멈춘 뒤 TV 인터넷이 끊겼어요.** TV 네트워크 설정에서 수동 프록시를 끄세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
