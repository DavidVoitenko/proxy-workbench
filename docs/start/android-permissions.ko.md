---
layout: guide
lang: ko
title: "Android에서 Workbench VPN은 어떤 권한이 필요한가요?"
description: "Android가 VPN 접근, 카메라, 알림, 업데이트 권한을 묻는 이유를 확인하세요."
entrance: open
order: 2.1
---

# Android에서 Workbench VPN은 어떤 권한이 필요한가요?

[English](android-permissions.md)

휴대전화가 앱이 트래픽을 확인할 수 있다고 안내할 때 허용해도 되는지 판단해야 해요.

1. [Workbench VPN](phone-android.ko.md)에서 **연결**을 누른 직후에 창이 떴는지 확인하세요. 직접 연결을 시작하지 않았다면 취소하세요.
2. 연결을 누구에게 맡길지 결정하세요. VPN 권한은 앱이 트래픽을 보내는 데 필요해요. 서버 운영자는 내가 방문하는 사이트를 볼 수 있어요. [누가 무엇을 보나요](is-it-safe.ko.md)
3. 다른 요청은 아래 목록과 대조하세요. [Android 안내](https://support.google.com/android/answer/9431959)에 따라 휴대전화 설정에서 권한을 확인할 수 있어요.

## 각 권한의 역할

| 권한 | 용도 |
| --- | --- |
| 인터넷 및 네트워크 상태 | 서버에 연결하고 네트워크 변경을 감지해요. |
| 포그라운드 서비스 및 VPN 전용 유형 | 앱을 떠나도 연결을 계속 유지해요. |
| 알림 | 연결 상태와 VPN 제어 버튼을 표시해요. |
| 재시작 후 실행 | 이전 VPN 상태를 확인해 다시 연결하거나 꺼졌음을 알려 줘요. |
| 카메라 | 요청할 때만 QR 코드를 스캔해요. 대신 링크를 붙여 넣을 수 있어요. |
| 생체 인식 | 앱 잠금을 설정한 경우 시스템에 본인 확인을 요청해요. |
| 패키지 설치 및 추가 확인 없이 업데이트 | 확인된 Workbench VPN 자체 업데이트를 Android에 전달해요. 허용하면 Android가 자동으로 설치할 수 있어요. |

앱을 선택할 수 있게 하려고 VPN은 설치된 앱 목록을 Android에 요청해요. 앱 이름은 휴대전화 안에만 남아요. [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml)의 권한 목록에는 마이크, 연락처, 메시지, 위치, 모든 파일 접근 권한이 없어요. 직접 선택한 파일을 열면 그 파일에만 접근해요. 앱이 저장하고 접속하는 항목은 [개인정보 처리방침](../privacy.md)에서 확인하세요.

## 낯선 권한 요청이 보일 때

취소하고 [앱을 받은 곳을 확인하세요](phone-android.ko.md). 채팅에서 누군가 부탁한다고 추가 권한을 주지 마세요. 도움을 요청할 때는 코드나 개인정보 없이 요청 문구만 공유하세요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
