---
layout: guide
lang: zh-CN
title: "自己的安全 VPN：买什么、在哪里买"
description: "该选什么服务器、价格多少、如何付款以及之后怎么操作。附带商家价格、查询日期和链接。"
entrance: open
order: 7.5
---

# 自己的安全 VPN：买什么、在哪里买

[Русский](buy-own-vpn.ru.md)

<!-- {% comment %} 网站会在此处显示版本提示。 -->
> <b>需要高于 3.3.3 的应用版本。</b> 版本号在应用页面底部。如果[版本发布列表](https://github.com/DavidVoitenko/proxy-workbench/releases)中没有更新的版本，应用里还没有这些按钮。
<!-- {% endcomment %} -->

您租一台小型服务器，Proxy Workbench 就会把它设置成只供您使用的 VPN。每月租金约 2 到 7 美元或欧元，应用本身免费。电脑上不需要用命令行，但您可能需要在主机商网站的服务器控制台里粘贴一两条现成命令。

<b>要找的按钮：A safe VPN of your own</b>。它在 <b>工具</b> 页面，也可以在 <b>互联网 → 所有方式与设置</b> 中找到。

## 需要自己的服务器吗

| | 免费服务器 | 自己的服务器 | 现成的付费 VPN |
| --- | --- | --- | --- |
| 价格 | 0 | 每月约 $2–7 或 €2–7 | 查看服务商 |
| 设置 | 点一下按钮 | 在主机商处下单，然后在应用中完成三步 | 通常需要安装对方的应用并注册账号 |
| 谁能看到您访问的网站 | 陌生的服务器主人 | 主机公司能看到服务器连接了哪些地址 | 服务商；它会记录什么，要看服务商自己的说明 |
| 谁还会使用这个地址 | 任何人 | 只有您和拿到您密钥的人 | 其他客户 |
| 有多少个国家或地区 | 很多，但不一定都有 | 每台服务器对应一个 | 通常很多 |
| 可能遇到什么情况 | 服务器随时可能消失 | 地址被封后，需要换一个新地址 | 网站认出共享地址后拒绝连接 |

还没想好？先试试免费的 <b>连接</b> 按钮。不要通过免费服务器输入密码、登录银行或处理工作；这些事情请使用自己的服务器或您信任的服务商。

自己的服务器不会让您隐身。主机公司知道谁在付款，您登录的网站也知道您的身份。服务器地址固定且只供您使用，网站可以通过地址认出您。

## 该买什么

这类服务叫 VPS，也就是“虚拟服务器”。下单时请选择：

- <b>内存：</b>1 GB 足够，512 MB 也能用，没必要多花钱买更大的配置。
- <b>系统：</b>选择原版 Ubuntu 或 Debian。不要选装有现成程序（WordPress、LEMP、Plesk）的镜像：里面的 Web 服务器会占用 VPN 需要的端口。在 Amazon Lightsail 上请选择 <b>OS Only</b> 标签页。
- <b>地址：</b>要有独立的 IPv4 地址。有些最便宜的套餐只有 IPv6，不符合要求。
- <b>流量：</b>一个人每月通常用 500 GB 就够了。播放高清视频每小时会用掉几 GB。有些商家会把服务器收发的数据合并计算，这样 1 TB 实际只够您用一半。请先了解超出限额后会怎样：有的商家会限速，有的会收费。在 Amazon Lightsail 上，超出的流量每 GB 收费至少 $0.09，多用 100 GB 的费用比服务器本身还贵。
- <b>租期：</b>按小时或按月付费。不要一次付一年的费用。
- <b>SSH 密钥：</b>粘贴应用生成的那一行内容。点击 <b>Create a key for the server</b> 即可生成。

您不需要控制面板、备份、许可证或第二个地址。

## 选择哪个国家或地区

- <b>距离越近，速度通常越快。</b> 一般来说，邻近国家的服务器比另一个大洲的更合适。
- <b>您要用的网站必须能在那里打开。</b> AI 和视频服务并非在每个国家或地区都能使用。
- <b>想隐藏自己所在的国家或地区？</b> 选择其他地方的服务器。
- <b>各地法律不同。</b> 请了解您所在地区和服务器所在地允许做什么。通过您的服务器进行的活动由您负责。

有些网站，有时连银行也会识别数据中心的地址并拒绝访问，即使服务器只供您使用也一样。因此建议先租用一小时或一个月，试试需要访问的网站。

## 如何付款，商家会要求什么

- 大多数商家接受银行卡和 PayPal，但不是所有商家都接受加密货币。
- 您的银行卡可能无法在国外使用。填写付款信息前先查看商家网站列出的付款方式。
- 有些商家不接受虚拟卡或预付卡。
- 新客户可能需要验证手机号或提供证件。请填写真实信息：使用他人的信息或编造资料下单，订单可能会被取消。
- 下单时请关闭 VPN 和代理。有些商家会要求这样做。

## 怎样低价试用

1. 选择按小时付费。租一晚只要几美分。
2. 设置好服务器，打开您需要访问的网站。
3. 不合适？请在主机商网站上<b>删除</b>服务器。只关机仍会继续收费。

不能按小时付费？先确认是否可以退款，再租一个月。

## 服务器商家

<b>我们没有从中收钱，也不特别推荐任何商家。</b> 链接只是普通链接，我们不会因此获利。商家按字母顺序排列。

表中列出一些知名商家。查询当天，它们都符合以下条件：

- 价格列在商家自己的网站上，不登录账号也能查看；
- 有每月不超过 $7 或 €7（税前）的套餐，内存至少 512 MB，装有 Ubuntu 或 Debian，并提供独立 IPv4 地址；
- 按月价格不要求承诺租用一年；
- 网站上列明了付款方式。

没出现在表里不代表商家不好。我们看过这些网站，但没有向这些商家购买。

<!-- sellers: day -->

我们于 2026 年 12 月 23 日查看了商家网站上的价格和规则。信息之后可能会变，请付款前查看商家页面。

<!-- /sellers: day -->

<!-- sellers: servers -->

| 商家 | 符合条件的最低套餐 | 地区 | 付款方式 | 需要提供什么 | 如何试用 |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu)，美国 [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB：1 GB 内存，1 TB 流量。每月 <b>$5</b>，每小时 $0.0075 | 美国、加拿大、欧洲 7 个国家、印度、印度尼西亚、日本、新加坡、澳大利亚、巴西 | 银行卡、PayPal、Google Pay | 手机号，可通过短信收验证码 | 按小时付费。可申请退还账户余额：注册后 7 天内关闭账户可退全部余额，之后需扣除 $5 |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/)，美国 [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux，512 MB：512 MB 内存，1 TB 收发合计流量。每月 <b>$5</b>，每小时 $0.0067。$3.50 的套餐没有 IPv4，不符合要求 | 美国、加拿大、欧洲 6 个国家、亚洲和澳大利亚的 8 个地区、巴西 | 大多数信用卡 | 手机号和验证码、地址、付款方式 | 按小时付费。AWS 为新客户提供最高 $200 的额度 |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/)，德国 [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4：8 GB 内存，流量无固定上限，适用“公平使用”规则。每月 <b>€6.40</b>。按月付款需一次性另付 €2；税费取决于您所在国家或地区 | 欧洲、美洲、亚洲、澳大利亚 | 银行卡、PayPal。欧元付款还可使用银行转账和 Skrill。不接受加密货币 | 我们查看的页面没有提到 | 个人客户可在 14 天内取消 |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets)，美国 [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB：512 MB 内存，500 GB 流量。每月 <b>$4</b>，每小时 $0.00595 | 美国、加拿大、荷兰、德国、英国、印度、新加坡、澳大利亚 | 银行卡、PayPal、Google Pay、Apple Pay、Alipay；并非所有客户都能使用稳定币。不接受虚拟卡或预付卡 | 付款方式。使用 PayPal 需支付 $5 验证款 | 按秒计费，不退款 |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/)，德国 [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02：1 GB 内存，流量 20 TB；新加坡为 500 GB。含 IPv4，芬兰税前每月 <b>€5.49</b>，每小时 €0.0088。德国 €6.49，新加坡 €7.99。查询当天 Cost-Optimized 系列套餐显示“暂不可用” | 德国、芬兰、新加坡；美国更贵 | 银行卡、PayPal、SEPA 借记、银行转账。不接受 Apple Pay 或加密货币 | 可能要求护照或身份证，或用本人银行卡预付款。注册时要求关闭 VPN | 按小时计费 |
| [IONOS](https://www.ionos.com/servers/vps-usa)，德国 [2](https://www.ionos.com/servers/vps) | VPS S+：2 GB 内存，流量不限。每月 <b>$6</b>。美国网站上的价格，可能另加税费 | 美国、英国、德国、西班牙 | Visa、Mastercard、American Express、Discover、PayPal（美国网站） | 我们查看的页面没有提到 | 30 天内退款，可随时取消 |
| [Kamatera](https://www.kamatera.com/pricing/)，美国和以色列 [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB：1 GB 内存，5 TB 流量。每月 <b>$4</b> | 美国、加拿大、欧洲 7 个国家、以色列、香港、日本、新加坡、澳大利亚 | 与持卡人姓名一致的银行卡。用银行卡首次付款后可使用 PayPal | 需要通过银行验证的银行卡（3-D Secure），否则需预存 $10 | 一台服务器可免费试用 30 天，流量最多 1 TB；需要银行卡。到期前删除服务器，否则会自动开始收费。已用的当月费用不退 |
| [LunaNode](https://www.lunanode.com/pricing)，加拿大 [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s：1 GB 内存，1 TB 流量。每月 <b>$3.50</b>，每小时 $0.00486 | 加拿大（多伦多） | 银行卡、PayPal、Bitcoin | 注册时要求关闭 VPN 或代理。允许使用自己的 VPN，不允许公开 VPN | 按小时计费，需预付。可申请退回剩余余额 |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/)，法国 [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1：4 GB 内存，流量不限；亚洲地区为 500 GB。爱尔兰按月付款、税前每月 <b>€4.49</b>。页面上的 €3.81 要承诺租用 12 个月（链接 6 是公开价格表）。查询当天此套餐缺货 | 欧洲、美国、印度、新加坡、澳大利亚 | 银行卡、PayPal | 可能人工审核订单并要求提供文件 | 个人客户可在前 14 天取消，已使用的天数仍需付费 |
| [Vultr](https://www.vultr.com/pricing/)，美国 [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB：1 GB 内存，1 TB 流量。每月 <b>$5</b>，每小时 $0.007。带 IPv4 的 512 MB 套餐售价 $3.50，仅纽约附近有售。$2.50 套餐没有 IPv4。价格来自公开套餐列表（链接 2），我们无法打开价格页面 | 六大洲的 31 座城市 | 银行卡、PayPal、Alipay、UnionPay、通过 BitPay 使用加密货币 | 电子邮箱和付款方式 | 按小时计费，不退款 |
| [Webdock](https://webdock.io/en/pricing)，丹麦 [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential：2 GB 内存，1 TB 出站流量。每月 <b>€2.15</b> | 丹麦 | 银行卡、PayPal | 我们查看的页面没有提到 | 最短租期为一个月，不退款 |

<!-- /sellers: servers -->

商家名称旁的数字链接到我们查看过的其他页面。

<b>登录用户名。</b> 应用会询问用户名。商家网站说明如下：

<!-- sellers: logins -->

- Amazon Lightsail：`ubuntu` 或 `admin`（Debian）
- Contabo：`root`
- DigitalOcean：`root`
- Hetzner：`root`。网站控制台会要求输入密码，可通过 <b>Rescue → Reset Root Password</b> 获取。
- LunaNode：`ubuntu` 或 `debian`
- OVHcloud：`ubuntu` 或 `debian`
- Vultr：`root`
- Webdock：空服务器上需要在控制面板中自行创建用户（<b>Shell Users</b>），给用户添加密钥并启用 <b>Passwordless Sudo</b>。`admin` 只适用于带 Web 服务器的镜像，这类镜像不符合要求。

<!-- /sellers: logins -->

其他商家请查看服务器信息邮件，用户名大多是 `root`。

## 不可靠商家的特征

- 价格远低于表中其他商家，或声称“一次付款，终身使用”。
- 网站没有公司名称、地址和退款规则。
- 只接受加密货币或转账给个人。
- 承诺“完全匿名”“什么都能做”或“永不被封”。
- 卖现成密钥或“配置好的 VPN 服务器”，而不是空服务器：商家仍然能访问服务器。
- 要求您提供电子邮箱密码或密钥文件。正规的主机公司只需要以 `ssh-ed25519` 开头的那一行内容。

## 买好后：三步完成设置

1. <b>购买。</b> 在应用中打开 <b>所有方式与设置 → A safe VPN of your own</b>，再点击 <b>Create a key for the server</b>。将生成的内容复制到订单中的“SSH key”栏。如果服务器已经准备好，或者订单里没有这个栏位，请复制命令并粘贴到主机商网站的服务器控制台。
2. <b>填写地址。</b> 地址类似 `203.0.113.5`，可以在主机商控制面板或邮件中找到。确认用户名正确。
3. <b>设置服务器。</b> 应用会显示要在服务器上进行的更改和服务器指纹。请将指纹与主机商网站上显示的指纹比较。如果网站没有显示指纹，应用会在旁边提供一条命令，您可以在服务器控制台中运行。指纹一致？点击 <b>设置服务器</b>，然后点击 <b>连接</b>。

手机使用：设置完成后，点击 <b>Show the code to a phone</b> 并用相机扫描。更多说明：[Android](phone-android.zh-CN.md)、[iPhone](phone-iphone.zh-CN.md)。

## 如果设置不成功

- <b>“服务器不允许应用连接。”</b> 检查用户名和密钥。再次点击 <b>Create a key for the server</b>：生成的还是同一把密钥。把命令粘贴到服务器控制台中。应用里填写的用户名必须和登录控制台时使用的一样。
- <b>控制台要求输入密码。</b> 密码在主机商控制面板或服务器信息邮件中，通常也可以在那里重置。控制台不支持粘贴文字？请手动输入命令。
- <b>“服务器设置好了，但从这里无法连接。”</b> 主机商网站可能有自己的防火墙。请开放应用提示的端口。Amazon Lightsail 上的 Ubuntu 和 Debian 默认只开放 22 和 80 端口。
- <b>“这台服务器不合适。请使用安装了 Debian 或 Ubuntu 的普通虚拟服务器。”</b>或<b>“Another program on the server already holds a port the VPN needs, most often a web server. Install plain Ubuntu or Debian on the server again in the hosting panel (this erases it), then set it up once more”</b>。请在主机商控制面板中重新安装原版 Ubuntu 或 Debian。服务器上的所有内容都会被清除。
- <b>无法访问需要的网站。</b> 试试其他国家或地区的服务器，或选择其他商家。AI 服务可以使用[专门的检查页面](ai-services.zh-CN.md)。
- <b>不再需要服务器。</b> 请在主机商网站上删除服务器，否则仍会继续收费。

其他问题：[设置自己的服务器](own-server.zh-CN.md)。

## 保护服务器安全

- <b>每月更新一次系统。</b> 应用不会自动更新。打开服务器控制台，输入 `sudo -i`，再输入 `apt update && apt upgrade`，然后在主机商控制面板中重启服务器。
- <b>保护主机商账号。</b> 能登录账号的人就能控制服务器。请设置一个从未在其他地方使用过的密码，并开启两步登录。
- <b>不要把密钥文件或服务器密码给别人。</b> 想让朋友使用时，分享应用生成的二维码或链接即可。朋友通过服务器做了什么，您也要负责。

## 如果您需要的是代理，而不是 VPN

代理只会更改一个程序或一个浏览器配置的 IP 地址，不会加密电脑上的所有网络活动。代理商能看到您通过它访问了哪些网站。购买代理时请选带用户名和密码的服务：如果没有验证信息，任何知道地址的人都能使用。

| 类型 | 说明 | 用途 | 合理价格 |
| --- | --- | --- | --- |
| 数据中心代理 | 服务器的地址 | 速度快、价格低：查价、运行脚本、访问限制较少的网站 | 自有地址每月约 $0.5–2.5；100 个共享地址约 $3 |
| 家庭代理（住宅代理） | 家庭网络的地址 | 访问会拒绝数据中心地址的网站 | 每 GB 约 $1–8 |
| 移动代理 | 移动网络的地址 | 访问限制最严格的网站；其他用途通常不划算 | 每 GB 起价约 $2，或每个地址每天约 $10 |

共享代理更便宜，但网站可能因其他用户的行为封掉这些地址。家庭代理按 GB 计费，用它播放视频会很贵。请询问商家家庭 IP 地址的来源，以及地址所有者是否同意将其用于代理。

### 代理商家

筛选标准相同：价格在商家自己的网站上公开，不登录也能查看；首次小额购买不需要电话沟通或签合同；网站列明付款方式。商家网站注明只向公司销售的服务不列在这里。<b>我们没有从中收钱，也不特别推荐任何商家。</b>

<!-- sellers: proxies -->

| 商家 | 数据中心 | 家庭 | 移动 | 付款方式 | 需要提供什么 | 如何试用 |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | 每 GB $0.50 | 每 GB $1 | 每 GB $2 | 银行卡、Google Pay、Apple Pay、Alipay；通过身份验证后可使用加密货币 | 使用加密货币付款时需提供证件 | 首次购买 $5，之后每次至少 $50。商家承诺首次购买 7 天内退款；加密货币不退 |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 个共享地址，每月 $3.50 | 每 GB $4 | 每 GB $8；查询当天有折扣，价格为 $4 | 银行卡、PayPal、Google Pay、Apple Pay、Alipay、加密货币（并非所有类型都接受） | 我们查看的页面没有提到 | 免费试用 3 天，含 100 MB，但之后套餐会自动开始。使用量不超过 20% 时，可在 14 天内申请退款 |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 5 个自有地址，30 天 $9 | 每 GB $7.35 | 一个地址每天 $10.11，30 天 $130 | 银行卡、PayPal、Google Pay、Apple Pay、Alipay、加密货币 | 使用 PayPal 时需验证身份 | 家庭代理无法使用且用量不超过 100 MB 时，可在 24 小时内退款。加密货币不退 |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | 每个地址每月 $1 | 每 GB $5 | 每 GB $7.50 | 银行卡、PayPal、Google Pay、Apple Pay。不接受加密货币 | 所有人都要填写公司名称、联系方式和用途等信息。商家称至少会拒绝四分之一的申请 | 最低套餐每月 $15，不退款。只能申请免费试用 |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | 每个地址起价 $0.49，订单中可选租期 | 每 GB $3.50 | 每个地址起价 $10，订单中可选租期 | 银行卡、PayPal、加密货币 | 我们查看的页面没有提到 | 无法使用时，可在 24 小时内申请退款或更换代理 |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | 美国地址每个每月 $2.50，至少买 5 个 | 每 GB $3.50 | 每月起价 $250 | 银行卡、PayPal。不接受加密货币 | 我们查看的页面没有提到 | 无需银行卡即可免费试用。数据中心代理可在 2 天内退款 |
| [Webshare](https://www.webshare.io/pricing) | 100 个共享地址，每月 $2.99 | 每 GB $3.50 | 未找到价格 | 银行卡；手机上也可用 Google Pay 和 Apple Pay | 我们查看的页面没有提到 | 无需银行卡即可免费试用 10 个共享地址和每月 1 GB 流量。流量较少时可在 2 天内退款 |

<!-- /sellers: proxies -->

我们没有猜测：“未找到”表示我们查看的页面没有列出这项价格。价格可能还要加税。

### 大额下单前先试试

1. 先买最小套餐：一个地址、1 GB 流量或一天的服务。
2. 在电脑上点击 <b>我有自己的代理</b>；在 Android 手机上打开 <b>更多 → 自己的服务器或代理</b>。粘贴商家提供的信息，再点击 <b>检查并连接</b>。
3. 打开[速度与纯净度](../vpn/speed-and-cleanliness.md)页面，查看国家或地区、速度，以及列出该 IP 地址的名单。
4. 打开您需要的网站。用一两天没问题？再购买更多服务。

无法使用？请马上联系商家，很多时候只有一两天可以申请退款。

遇到问题？可以询问 AI，或在[项目讨论区留言](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
