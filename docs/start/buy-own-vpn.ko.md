---
layout: guide
lang: ko
title: "나만의 안전한 VPN: 무엇을 어디서 살까요"
description: "어떤 서버를 고를지, 비용과 결제 방법, 구매 후 무엇을 눌러야 하는지 안내합니다. 날짜와 링크가 포함된 판매처 가격표."
entrance: expert
order: 29
---

# 나만의 안전한 VPN: 무엇을 어디서 살까요

[English](buy-own-vpn.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3보다 최신 버전이 필요해요.** 버전 번호는 앱 페이지 아래쪽에 있어요. [릴리스 목록](https://github.com/DavidVoitenko/proxy-workbench/releases)에 더 최신 버전이 없다면 이 버튼들은 아직 앱에 없어요.
<!-- {% endcomment %} -->

작은 서버를 빌리면 Proxy Workbench가 나 혼자 쓰는 VPN으로 만들어 줘요. 대여료는 한 달에 약 2~7달러 또는 유로이고 앱 자체는 무료예요. 컴퓨터에서 터미널을 쓸 필요는 없어요. 호스팅 사이트의 서버 콘솔에 준비된 명령 한두 개만 붙여 넣으면 될 수 있어요.

**필요한 버튼: A safe VPN of your own (나만의 안전한 VPN)**. **Tools** (도구) 페이지와 **Internet → All ways and settings** (인터넷 → 모든 방법 및 설정) 안에 있어요.

## 꼭 필요한가요

| | 무료 서버 | 내 서버 | 유료 VPN 서비스 |
| --- | --- | --- | --- |
| 가격 | 0 | 한 달에 약 $2~7 또는 €2~7 | 판매처 안내 참고 |
| 설정 | 버튼 하나 | 호스팅 업체 주문 및 앱에서 3단계 | 보통 해당 앱과 계정 |
| 내가 여는 사이트를 누가 보나요 | 서버 운영자(낯선 사람) | 호스팅 업체가 서버가 접속하는 주소를 볼 수 있음 | 해당 회사(기록 범위는 회사 설명 기준) |
| 주소를 누가 같이 쓰나요 | 누구나 | 나와 키를 공유한 사람만 | 다른 이용자 |
| 국가 수 | 많지만 항상은 아님 | 서버 1대당 1개 | 보통 많음 |
| 생길 수 있는 일 | 서버가 언제든 사라질 수 있음 | 주소가 차단되어 새 주소가 필요할 수 있음 | 사이트가 공용 주소를 알아보고 거부함 |

아직 잘 모르겠나요? 무료 **Connect** (연결) 버튼부터 시작하세요. 무료 서버는 비밀번호, 은행, 업무용이 아니에요. 그런 용도라면 내 서버나 믿을 수 있는 회사가 필요해요.

내 서버가 나를 완전히 보이지 않게 만들어 주지는 않아요. 호스팅 업체는 누가 결제하는지 알아요. 로그인한 사이트는 내가 누구인지 알아요. 주소가 항상 같고 나만 쓰기 때문에 사이트가 그 주소로 나를 알아볼 수 있어요.

## 무엇을 구매할까요

보통 VPS 또는 “가상 서버”라고 불러요. 주문할 때 다음을 고르세요:

- **메모리:** 1 GB면 충분하고 512 MB도 괜찮아요. 더 비싼 걸 살 필요는 없어요.
- **시스템:** 기본 Ubuntu 또는 Debian. 프로그램이 미리 깔린 이미지(WordPress, LEMP, Plesk)는 고르지 마세요. 그 안의 웹 서버가 VPN에 필요한 포트를 차지해요. Amazon Lightsail에서는 **OS Only** 탭이에요.
- **주소:** 전용 IPv4. 가장 싼 요금제는 IPv6만 있을 때가 있는데 맞지 않아요.
- **트래픽:** 한 사람이 쓰기엔 월 500 GB면 보통 충분해요. 고화질 동영상은 시간당 몇 기가바이트를 써요. 어떤 판매처는 서버가 받는 양과 보내는 양을 합쳐서 계산하므로 1 TB라도 실제 쓸 수 있는 건 절반이에요. 한도를 넘기면 어떻게 되는지 확인하세요. 속도를 줄이는 곳도 있고 요금을 더 받는 곳도 있어요. Amazon Lightsail은 초과 1 GB당 $0.09부터라 100 GB를 넘으면 서버 가격보다 더 비싸져요.
- **기간:** 시간제 또는 1개월. 한 번에 1년치를 결제하지 마세요.
- **SSH 키:** 앱에서 복사한 줄을 붙여 넣으세요. **Create a key for the server** (서버용 키 만들기) 버튼으로 만들 수 있어요.

제어판, 백업, 라이선스, 추가 주소는 필요 없어요.

## 어느 국가가 좋을까요

- **가까울수록 빨라요.** 보통 다른 대륙보다 가까운 나라가 나아요.
- **필요한 사이트가 그곳에서 열려야 해요.** AI와 동영상 서비스는 모든 국가에서 되지 않아요.
- **내 국가를 숨기고 싶나요?** 다른 국가의 서버를 고르세요.
- **법률은 나라마다 달라요.** 거주지와 서버가 있는 곳에서 허용되는 범위를 확인하세요. 서버를 통해 일어나는 일의 책임은 본인에게 있어요.

일부 사이트(때로는 은행도)는 내 전용 서버라도 데이터 센터 주소를 알아보고 거부해요. 그래서 먼저 시간제나 한 달짜리로 빌려서 필요한 사이트가 열리는지 확인하세요.

## 결제 방법과 확인 사항

- 대부분 카드와 PayPal을 받아요. 모든 곳이 암호화폐를 받지는 않아요.
- 해외 결제가 차단된 카드일 수 있어요. 정보를 입력하기 전에 판매처 사이트에서 결제 수단을 먼저 확인하세요.
- 가상 카드나 선불 카드는 거부될 때가 있어요.
- 신규 고객은 전화번호 인증이나 신분증 확인이 필요할 수 있어요. 실제 정보를 입력하세요. 다른 사람 정보나 가짜 정보로 주문하면 취소될 수 있어요.
- 주문하는 동안에는 VPN과 프록시를 끄세요. 일부 판매처가 이를 요구해요.

## 저렴하게 시험해 보는 법

1. 시간제 결제를 선택하세요. 하루 저녁 정도면 몇 센트밖에 안 들어요.
2. 설정한 뒤 필요한 사이트를 열어 보세요.
3. 맞지 않나요? 호스팅 사이트에서 서버를 **삭제**하세요. 꺼 두기만 한 서버에도 요금이 계속 나가요.

시간제 결제가 없나요? 환불 규정을 확인하고 1개월만 결제하세요.

## 서버 판매처

**저희는 이로 인해 돈을 받지 않으며 특정 업체를 추천하지 않아요.** 링크는 일반 링크이고 저희에게 돌아오는 수익이 없어요. 판매처는 알파벳 순이에요.

확인 당일 다음 조건을 모두 충족한 잘 알려진 판매처만 표에 넣었어요:

- 계정이 없어도 해당 업체 페이지에서 가격을 볼 수 있음;
- 세금 제외 월 $7 또는 €7 이하 요금제에 메모리 512 MB 이상, Ubuntu 또는 Debian, 전용 IPv4 포함;
- 1년 약정 없이 1개월 기준 가격;
- 사이트에 결제 수단이 명시됨.

표에 없다고 나쁜 곳은 아니에요. 저희는 사이트를 읽어 보았을 뿐 어떤 업체에서도 구매하지 않았어요.

<!-- sellers: day -->

2026년 12월 23일에 판매처 사이트에서 가격과 규정을 확인했어요. 그 이후 바뀌었을 수 있으니 결제 전에 판매처 페이지를 다시 확인하세요.

<!-- /sellers: day -->

<!-- sellers: servers -->

| 판매처 | 조건에 맞는 최소 요금제 | 위치 | 결제 수단 | 요구 사항 | 시험 방법 |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), 미국 [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 메모리 1 GB, 트래픽 1 TB. 월 **$5**, 시간당 $0.0075 | 미국, 캐나다, 유럽 7개국, 인도, 인도네시아, 일본, 싱가포르, 호주, 브라질 | 카드, PayPal, Google Pay | 전화번호(SMS 코드 수신) | 시간제. 요청 시 잔액 환불: 첫 7일 내 계정 해지 시 전액, 이후에는 $5 차감 |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), 미국 [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: 메모리 512 MB, 트래픽 1 TB(송수신 합산). 월 **$5**, 시간당 $0.0067. $3.50 요금제는 IPv4가 없어 맞지 않음 | 미국, 캐나다, 유럽 6개국, 아시아 및 호주 8곳, 브라질 | 대부분의 신용카드 | 코드 받을 전화번호, 주소, 결제 수단 | 시간제. AWS는 신규 고객에게 최대 $200 크레딧 안내 |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), 독일 [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 메모리 8 GB, 고정 트래픽 한도 없음(“공정 사용”). 월 **€6.40**. 1개월 결제 시 €2 추가(1회). 세금은 국가별로 다름 | 유럽, 아메리카, 아시아, 호주 | 카드, PayPal. 유로 결제 시 계좌이체 및 Skrill 가능. 암호화폐 불가 | 확인한 페이지에는 없음 | 개인 고객은 첫 14일 이내 철회 가능 |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), 미국 [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 메모리 512 MB, 트래픽 500 GB. 월 **$4**, 시간당 $0.00595 | 미국, 캐나다, 네덜란드, 독일, 영국, 인도, 싱가포르, 호주 | 카드, PayPal, Google Pay, Apple Pay, Alipay(스테이블코인은 일부만). 가상 및 선불 카드 불가 | 결제 수단. PayPal은 $5 확인 결제 | 초 단위 과금. 환불 불가 |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), 독일 [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 메모리 1 GB, 트래픽 20 TB(싱가포르는 500 GB). 월 **€5.49**, 시간당 €0.0088. 핀란드 기준, IPv4 포함, 부가세 별도. 독일 €6.49, 싱가포르 €7.99. 확인 당일 Cost-Optimized 라인 요금제는 “not available” 표시 | 독일, 핀란드, 싱가포르(미국은 더 비쌈) | 카드, PayPal, SEPA 자동이체, 계좌이체. Apple Pay 및 암호화폐 불가 | 여권이나 신분증 또는 본인 카드 선결제를 요구할 수 있음. VPN 없이 가입 요청 | 시간제 |
| [IONOS](https://www.ionos.com/servers/vps-usa), 독일 [2](https://www.ionos.com/servers/vps) | VPS S+: 메모리 2 GB, 무제한 트래픽. 월 **$6**. 미국 사이트 기준, 세금이 추가될 수 있음 | 미국, 영국, 독일, 스페인 | Visa, Mastercard, American Express, Discover, PayPal(미국 사이트) | 확인한 페이지에는 없음 | 30일 환불 보장. 언제든 해지 가능 |
| [Kamatera](https://www.kamatera.com/pricing/), 미국 및 이스라엘 [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 메모리 1 GB, 트래픽 5 TB. 월 **$4** | 미국, 캐나다, 유럽 7개국, 이스라엘, 홍콩, 일본, 싱가포르, 호주 | 명의자 이름이 있는 카드. 첫 카드 결제 후 PayPal 가능 | 은행 인증(3-D Secure) 지원 카드. 없으면 보증금 $10 | 서버 1대 30일 무료, 트래픽 최대 1 TB(카드 필요). 그 전에 삭제하지 않으면 자동 결제 시작. 이번 달 요금은 환불 불가 |
| [LunaNode](https://www.lunanode.com/pricing), 캐나다 [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 메모리 1 GB, 트래픽 1 TB. 월 **$3.50**, 시간당 $0.00486 | 캐나다(토론토) | 카드, PayPal, Bitcoin | VPN이나 프록시 없이 가입 요청. 개인용 VPN은 허용, 공용 VPN은 금지 | 선불 시간제. 요청 시 잔액 환불 |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), 프랑스 [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 메모리 4 GB, 무제한 트래픽(아시아는 500 GB). 월 **€4.49**. 아일랜드 기준, 월별 결제, 부가세 별도. 페이지의 €3.81은 12개월 약정가(링크 6은 공개 가격표). 확인 당일 품절 | 유럽, 미국, 인도, 싱가포르, 호주 | 카드, PayPal | 주문을 수동 검토하고 서류를 요구할 수 있음 | 개인 고객은 첫 14일 이내 철회 가능(사용 일수 차감) |
| [Vultr](https://www.vultr.com/pricing/), 미국 [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 메모리 1 GB, 트래픽 1 TB. 월 **$5**, 시간당 $0.007. IPv4 포함 512 MB는 $3.50(뉴욕 인근만). $2.50 요금제는 IPv4 없음. 수치는 공개 요금제 목록(링크 2) 기준이며 가격 페이지는 열리지 않았음 | 6개 대륙 31개 도시 | 카드, PayPal, Alipay, UnionPay, BitPay를 통한 암호화폐 | 이메일 주소와 결제 수단 | 시간제. 환불 불가 |
| [Webdock](https://webdock.io/en/pricing), 덴마크 [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 메모리 2 GB, 아웃바운드 트래픽 1 TB. 월 **€2.15** | 덴마크 | 카드, PayPal | 확인한 페이지에는 없음 | 최소 기간 1개월. 환불 불가 |

<!-- /sellers: servers -->

이름 옆의 숫자는 이 내용을 확인한 다른 페이지로 이어져요.

**사용자 이름.** 앱에서 입력하라고 물어요. 판매처 사이트 안내 기준:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` 또는 `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. 사이트 콘솔에서 비밀번호를 물으면 **Rescue → Reset Root Password**에서 만들 수 있어요
- LunaNode: `ubuntu` 또는 `debian`
- OVHcloud: `ubuntu` 또는 `debian`
- Vultr: `root`
- Webdock: 빈 서버에서는 패널(**Shell Users**)에서 사용자를 직접 만들고 키를 넣은 다음 **Passwordless Sudo**를 켜세요. `admin`은 웹 서버가 깔린 이미지에만 있는데 그런 이미지는 맞지 않아요

<!-- /sellers: logins -->

다른 업체는 서버 안내 메일을 확인하세요. 대부분 `root`예요.

## 피해야 할 판매처의 신호

- 가격이 표의 모든 곳보다 지나치게 싸거나 “한 번 결제로 평생”이라고 함.
- 사이트에 회사 이름, 주소, 환불 규정이 없음.
- 암호화폐나 개인 송금만 요구함.
- “완전한 익명성”, “무엇이든 허용”, “절대 차단되지 않음”을 약속함.
- 빈 서버가 아니라 준비된 키나 “설정 완료 VPN 서버”를 판매함(판매자가 접근 권한을 유지해요).
- 이메일 비밀번호나 키 파일 전체를 요구함. 정상 호스팅 업체는 `ssh-ed25519`로 시작하는 한 줄만 필요해요.

## 구매 후 3단계

1. **구매.** 앱에서 **All ways and settings → A safe VPN of your own** (모든 방법 및 설정 → 나만의 안전한 VPN)을 열고 **Create a key for the server** (서버용 키 만들기)를 누르세요. 주문서의 “SSH key” 칸에 그 줄을 붙여 넣으세요. 서버가 이미 있거나 그 칸이 없나요? 명령어를 복사해 호스팅 사이트의 서버 콘솔에 붙여 넣으세요.
2. **주소 붙여 넣기.** `203.0.113.5` 같은 모양이며 호스팅 패널이나 안내 메일에 있어요. 사용자 이름도 확인하세요.
3. **설정.** 앱이 서버에서 바뀔 내용과 서버 지문을 보여 줘요. 지문을 호스팅 사이트의 것과 비교하세요. 사이트에 없나요? 옆에 서버 콘솔에서 확인하는 명령어가 있어요. 같으면 **Set up the server** (서버 설정)를 누른 다음 **Connect** (연결)를 누르세요.

휴대전화: 설정 후 **Show the code to a phone** (휴대전화에 코드 표시)를 누르고 카메라로 비추세요. 자세한 내용: [Android](phone-android.ko.md), [iPhone](phone-iphone.ko.md).

## 작동하지 않을 때

- **“서버가 앱 접속을 허용하지 않았어요.”** 사용자 이름과 키를 확인하세요. **Create a key for the server** (서버용 키 만들기)를 다시 누르면 같은 키가 나와요. 명령어를 서버 콘솔에 붙여 넣으세요. 앱에 적힌 이름은 콘솔에 로그인할 때 쓴 이름과 같아야 해요.
- **콘솔이 비밀번호를 물어요.** 호스팅 패널이나 서버 안내 메일에 있으며 보통 거기서 재설정할 수 있어요. 콘솔에 붙여 넣기가 안 되면 명령어를 직접 입력하세요.
- **“서버 설정은 끝났지만 여기서 응답하지 않아요.”** 호스팅 사이트 자체 방화벽이 있어요. 앱이 알려 준 포트를 거기서 여세요. Amazon Lightsail은 Ubuntu와 Debian에 처음엔 22번과 80번만 열려 있어요.
- **“이 서버는 맞지 않아요”** 또는 **“서버의 다른 프로그램이 이미 포트를 사용 중이에요.”** 호스팅 패널에서 기본 Ubuntu나 Debian을 다시 설치하세요. 서버에 있던 내용은 모두 지워져요.
- **필요한 사이트가 거부해요.** 다른 국가나 다른 판매처를 시도하세요. AI 서비스에는 [별도 확인 기능](ai-services.ko.md)이 있어요.
- **더 이상 필요 없어요.** 호스팅 사이트에서 서버를 삭제하세요. 그렇지 않으면 요금이 계속 나가요.

다른 질문: [내 서버 설정하기](own-server.ko.md).

## 안전하게 유지하려면

- **한 달에 한 번 시스템을 업데이트하세요.** 앱이 대신하지 않아요. 서버 콘솔에서 `sudo -i`를 입력한 다음 `apt update && apt upgrade`를 실행하고 호스팅 패널에서 서버를 재시작하세요.
- **호스팅 업체 계정을 보호하세요.** 계정에 들어간 사람이 서버의 주인이에요. 다른 곳에서 쓰지 않는 비밀번호를 쓰고 2단계 인증을 켜세요.
- **키 파일이나 서버 비밀번호를 아무에게도 주지 마세요.** 친구에게는 앱의 코드나 링크면 충분해요. 친구가 내 서버로 하는 일에 대해 본인에게 책임이 있어요.

## VPN이 아니라 프록시가 필요한 경우

프록시는 프로그램 하나나 브라우저 프로필 하나의 주소만 바꿔요. 컴퓨터의 모든 통신을 암호화하지는 않아요. 판매자는 어떤 사이트를 여는지 볼 수 있어요. 아이디와 비밀번호가 있는 프록시를 사세요. 없으면 주소를 아는 사람 누구나 쓸 수 있어요.

| 종류 | 정체 | 용도 | 적정 가격 |
| --- | --- | --- | --- |
| 데이터 센터 | 서버의 주소 | 빠르고 저렴함: 가격 확인, 스크립트, 규제가 약한 사이트 | 전용 주소 월 약 $0.5~2.5, 공용 100개 약 $3 |
| 가정용(레지덴셜) | 가정용 인터넷 주소 | 데이터 센터를 거부하는 사이트 | GB당 약 $1~8 |
| 모바일 | 이동통신망 주소 | 가장 엄격한 사이트(보통 다른 곳엔 과함) | GB당 $2부터 또는 주소 1개 하루 약 $10 |

공용 프록시는 더 싸지만 다른 사람 때문에 사이트에서 막혔을 수 있어요. 가정용은 기가바이트 단위로 계산되므로 동영상을 보면 비싸져요. 판매자에게 가정용 주소의 출처와 소유자 동의 여부를 물어보세요.

### 프록시 판매처

기준은 같아요. 계정 없이 해당 업체 페이지에서 가격 확인, 전화나 계약 없이 소액 첫 주문, 사이트에 결제 수단 표시. 기업 전용이라고 적힌 판매처는 제외했어요. **저희는 이로 인해 돈을 받지 않으며 특정 업체를 추천하지 않아요.**

<!-- sellers: proxies -->

| 판매처 | 데이터 센터 | 가정용 | 모바일 | 결제 수단 | 요구 사항 | 시험 방법 |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | GB당 $0.50 | GB당 $1 | GB당 $2 | 카드, Google Pay, Apple Pay, Alipay(본인 확인 후 암호화폐 가능) | 암호화폐 결제 시 신분증 | 첫 주문 $5, 이후 주문 $50부터. 첫 주문은 7일 환불 약속, 암호화폐 환불 불가 |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 공용 100개 월 $3.50 | GB당 $4 | GB당 $8(확인 당일 할인 $4) | 카드, PayPal, Google Pay, Apple Pay, Alipay, 암호화폐(일부 종류만) | 확인한 페이지에는 없음 | 3일 및 100 MB 무료 후 자동 결제 시작. 사용량 20% 이하 시 14일 내 환불 |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 전용 5개 30일 $9 | GB당 $7.35 | 주소 1개 하루 $10.11 또는 30일 $130 | 카드, PayPal, Google Pay, Apple Pay, Alipay, 암호화폐 | PayPal 결제 시 본인 확인 | 가정용: 작동하지 않고 사용량 100 MB 이하 시 24시간 내 환불. 암호화폐 환불 불가 |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | 주소 1개 월 $1 | GB당 $5 | GB당 $7.50 | 카드, PayPal, Google Pay, Apple Pay. 암호화폐 불가 | 모두 양식 작성: 회사명, 연락처, 사용 목적. 최소 4분의 1은 거절한다고 안내 | 최소 요금제 월 $15, 환불 불가. 무료 체험은 요청 시에만 |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | 주소 1개 $0.49부터(기간은 주문서 기준) | GB당 $3.50 | 주소 1개 $10부터(기간은 주문서 기준) | 카드, PayPal, 암호화폐 | 확인한 페이지에는 없음 | 작동하지 않으면 24시간 내 환불 또는 교체 |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | 미국 주소 1개 월 $2.50(5개부터) | GB당 $3.50 | 월 $250부터 | 카드, PayPal. 암호화폐 불가 | 확인한 페이지에는 없음 | 카드 없는 무료 체험. 데이터 센터는 2일 내 환불 |
| [Webshare](https://www.webshare.io/pricing) | 공용 100개 월 $2.99 | GB당 $3.50 | 확인되지 않음 | 카드(휴대전화에서 Google Pay 및 Apple Pay) | 확인한 페이지에는 없음 | 카드 없이 공용 10개 및 월 1 GB 무료. 사용량이 적으면 2일 내 환불 |

<!-- /sellers: proxies -->

추측하지 않았어요. “확인되지 않음”은 확인한 페이지에 해당 가격이 없다는 뜻이에요. 세금이 추가될 수 있어요.

### 큰 주문 전에 먼저 확인하세요

1. 가장 작은 상품부터 사세요. 주소 1개, 1 GB, 또는 하루짜리요.
2. 컴퓨터에서 **I have my own proxy** (내 프록시가 있어요)를 누르고, Android에서는 **더보기 → 내 서버 또는 프록시**를 여세요. 판매자 문자열을 붙여 넣고 **확인하고 연결**을 누르세요.
3. [속도와 깨끗함](../vpn/speed-and-cleanliness.md) 페이지에서 국가, 속도, 이 주소를 표시한 목록을 확인하세요.
4. 필요한 사이트를 열어 보세요. 하루 이틀 잘 되나요? 그때 더 구매하세요.

안 되나요? 바로 판매자에게 연락하세요. 환불 기한이 하루나 이틀뿐인 경우가 많아요.

문제가 있나요? AI에 물어보거나 [Telegram](https://t.me/david1799) 또는 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)에서 프로젝트에 문의하세요.
