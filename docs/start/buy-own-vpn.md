---
layout: guide
lang: en
title: "A safe VPN of your own: what to buy and where"
description: "Which server to take, what it costs, how to pay and what to press after that. Prices of the sellers with a date and links."
entrance: expert
order: 29
---

# A safe VPN of your own: what to buy and where

[Русский](buy-own-vpn.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

You rent a small server, and Proxy Workbench turns it into a VPN for you alone. The rent is about 2 to 7 dollars or euros a month, the app itself is free. You need no terminal on your computer. You may have to paste one or two ready commands into the console of the server on the hosting site.

**The button you need: A safe VPN of your own**. It is on the page **Tools** and in **Internet → All ways and settings**.

## Do you need one

| | Free servers | Your own server | A ready paid VPN |
| --- | --- | --- | --- |
| Price | 0 | about $2–7 or €2–7 a month | see the seller |
| Setup | one button | an order at a hosting company and three steps in the app | usually their app and an account |
| Who sees which sites you open | the owner of the server, a stranger | the hosting company can see which addresses the server connects to | the company; what it records you know from its own words |
| Who else uses the address | anybody | only you and those you gave a key | other customers |
| How many countries | many, but not always | one for each server | usually many |
| What can happen | the server vanishes any day | the address gets blocked, and you need a new one | sites recognize the shared address and refuse it |

Not sure yet? Start with the free button **Connect**. Free servers are not for passwords, the bank or work: for those you need your own server or a company you trust.

Your own server does not make you invisible. The hosting company knows who pays. A site where you log in knows who you are. The address is always the same and yours alone, so sites can recognize you by it.

## What to buy

It is called a VPS or a “virtual server”. In the order choose:

- **Memory:** 1 GB is enough, 512 MB will do. There is no reason to pay for more.
- **System:** plain Ubuntu or Debian. Do not take an image with ready-made programs (WordPress, LEMP, Plesk): its web server holds the port that the VPN needs. At Amazon Lightsail it is the tab **OS Only**.
- **Address:** an IPv4 of its own. The cheapest plans sometimes have IPv6 only: they do not fit.
- **Traffic:** 500 GB a month is usually enough for one person. Video in high definition takes a few gigabytes an hour. Some sellers count together what the server receives and what it sends: then half of 1 TB is left for you. Find out what happens above the limit: one slows the server down, another takes money. At Amazon Lightsail a gigabyte too many costs from $0.09, and 100 GB cost more than the server itself.
- **Term:** by the hour or one month. Do not pay for a year at once.
- **SSH key:** paste the line from the app. The button **Create a key for the server** makes it.

You do not need control panels, backups, licences or a second address.

## Which country

- **The closer, the faster.** A neighbouring country is usually better than another continent.
- **The sites you need must open there.** AI and video services do not work in every country.
- **Do you want to hide your country?** Take a server in another one.
- **Laws differ.** Check what is allowed where you live and where the server stands. You answer for what is done through your server.

Some sites, sometimes a bank too, recognize addresses of data centres and refuse them, even if the server is yours alone. So take a server for an hour or a month first and open the sites you need.

## How to pay and what they ask

- Most sellers take cards and PayPal. Not all take cryptocurrency.
- A card of your bank may be refused abroad. Find out before you type in your details: the site of the seller lists the ways to pay.
- Virtual and prepaid cards are sometimes refused.
- A new customer may have to confirm a phone number or show a document. Give your real details: an order with somebody else’s or invented ones may be cancelled.
- Turn off the VPN and the proxy while you order. Some sellers ask for this.

## How to try cheaply

1. Choose payment by the hour. A server for one evening costs a few cents.
2. Set it up and open the sites you need.
3. It does not suit you? **Delete** the server on the site of the hosting company. A server that is only switched off still costs money.

No payment by the hour? Read whether they give money back, and take one month.

## Sellers of servers

**We get no money for this and recommend nobody in particular.** The links are plain and bring us nothing. The sellers stand in alphabetical order.

The table has well-known sellers who on the day of the check met all of this:

- the price is on their own page and can be seen without an account;
- there is a plan for at most $7 or €7 a month before tax, with 512 MB of memory or more, Ubuntu or Debian and an IPv4 of its own;
- this is what one month costs, without a promise for a year;
- their site names the ways to pay.

Not in the table does not mean bad. We read the sites and bought nothing from these sellers.

<!-- sellers: day -->

We read the prices and rules on the sites of the sellers on 23 December 2026. They may have changed since: look at the page of the seller before you pay.

<!-- /sellers: day -->

<!-- sellers: servers -->

| Seller | Smallest plan that fits | Where | How to pay | What they ask | How to try |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), USA [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 1 GB memory, traffic 1 TB. **$5** a month, $0.0075 an hour | USA, Canada, 7 countries of Europe, India, Indonesia, Japan, Singapore, Australia, Brazil | Cards, PayPal, Google Pay | A phone number: a code comes by SMS | By the hour. What is left on the account is paid back on request: all of it if you close the account in the first 7 days, later minus $5 |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), USA [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: 512 MB memory, traffic 1 TB, in and out together. **$5** a month, $0.0067 an hour. The plan for $3.50 has no IPv4 and does not fit | USA, Canada, 6 countries of Europe, 8 places in Asia and Australia, Brazil | Most credit cards | A phone number with a code, an address, a payment method | By the hour. AWS promises new customers up to $200 of credit |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Germany [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 8 GB memory, traffic no fixed limit, “fair use”. **€6.40** a month. Plus €2 once when you pay for one month; the tax depends on your country | Europe, America, Asia, Australia | Cards, PayPal. In euros also bank transfer and Skrill. No cryptocurrency | Not found on the pages we read | A private person can withdraw in the first 14 days |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), USA [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 512 MB memory, traffic 500 GB. **$4** a month, $0.00595 an hour | USA, Canada, the Netherlands, Germany, the UK, India, Singapore, Australia | Cards, PayPal, Google Pay, Apple Pay, Alipay; stablecoins not for everybody. No virtual or prepaid cards | A payment method. PayPal: a check payment of $5 | By the second. No refunds |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Germany [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 1 GB memory, traffic 20 TB, in Singapore 500 GB. **€5.49** a month, €0.0088 an hour. With IPv4, without VAT, in Finland. In Germany €6.49, in Singapore €7.99. The plans of the line Cost-Optimized were marked “not available” on that day | Germany, Finland, Singapore; the USA costs more | Cards, PayPal, SEPA debit, bank transfer. No Apple Pay, no cryptocurrency | May ask for a passport or an ID card, or for an advance payment by your own card. Asks to sign up without a VPN | By the hour |
| [IONOS](https://www.ionos.com/servers/vps-usa), Germany [2](https://www.ionos.com/servers/vps) | VPS S+: 2 GB memory, traffic no limit. **$6** a month. On the site for the USA; a tax may be added | USA, the UK, Germany, Spain | Visa, Mastercard, American Express, Discover, PayPal (site for the USA) | Not found on the pages we read | Money back in 30 days. You can cancel any time |
| [Kamatera](https://www.kamatera.com/pricing/), USA and Israel [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 1 GB memory, traffic 5 TB. **$4** a month | USA, Canada, 7 countries of Europe, Israel, Hong Kong, Japan, Singapore, Australia | Cards with the name of the owner. PayPal after the first payment by card | A card with a check by the bank (3-D Secure). Without it, a deposit of $10 | 30 days free for one server, up to 1 TB of traffic; a card is needed. Delete the server before that, or payment starts by itself. The current month is not paid back |
| [LunaNode](https://www.lunanode.com/pricing), Canada [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 1 GB memory, traffic 1 TB. **$3.50** a month, $0.00486 an hour | Canada (Toronto) | Cards, PayPal, Bitcoin | Asks to sign up without a VPN or a proxy. A VPN for yourself is allowed, a public one is not | By the hour, paid in advance. What is left is paid back on request |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), France [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 4 GB memory, traffic no limit, in Asia 500 GB. **€4.49** a month. When you pay month by month, without VAT, for Ireland. The €3.81 on the page is the price for those who promise 12 months (link 6 is the public price list). On that day this plan was out of stock | Europe, USA, India, Singapore, Australia | Cards, PayPal | May check the order by hand and ask for documents | A private person can withdraw in the first 14 days; used days are kept |
| [Vultr](https://www.vultr.com/pricing/), USA [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 1 GB memory, traffic 1 TB. **$5** a month, $0.007 an hour. 512 MB with IPv4 costs $3.50, only near New York. The plan for $2.50 has no IPv4. The numbers come from the public list of plans (link 2): the page with prices did not open for us | 31 cities on six continents | Cards, PayPal, Alipay, UnionPay, cryptocurrency through BitPay | An email address and a payment method | By the hour. No refunds |
| [Webdock](https://webdock.io/en/pricing), Denmark [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 2 GB memory, traffic 1 TB outgoing. **€2.15** a month | Denmark | Cards, PayPal | Not found on the pages we read | One month is the shortest term. No refunds |

<!-- /sellers: servers -->

The numbers next to a name lead to the other pages where we read this.

**The user name.** The app asks for it. The sites of the sellers say:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` or `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. The console on the site asks for a password: **Rescue → Reset Root Password** gives one
- LunaNode: `ubuntu` or `debian`
- OVHcloud: `ubuntu` or `debian`
- Vultr: `root`
- Webdock: on an empty server you make the user yourself in the panel (**Shell Users**): give it the key and turn on **Passwordless Sudo**. `admin` is only on images with a web server, and those do not fit

<!-- /sellers: logins -->

For the others look into the letter about the server. Mostly it is `root`.

## Signs of a bad seller

- The price is far below everybody in the table, or it is “for life for one payment”.
- The site has no name of a company, no address and no rules for refunds.
- They want only cryptocurrency or a transfer to a private person.
- They promise “full anonymity”, “everything is allowed” or “never blocked”.
- They sell a ready key or a “configured VPN server” instead of an empty one: the seller keeps access.
- They ask for the password of your email or for your key file. A real hosting company needs only the line that starts with `ssh-ed25519`.

## After you bought it: three steps

1. **Buy.** In the app, open **All ways and settings → A safe VPN of your own**, choose **A server of your own, safer**, and press **Create a key for the server**. Press **Copy the key** and paste the line into the field “SSH key” of the order. The server is already there, or there is no such field? Press **Copy the command** and paste it into the console of the server on the hosting site.
2. **Paste the address.** It looks like `203.0.113.5` and is in the hosting panel or in the letter. Check the user name.
3. **Set up.** Press **Set up**. The app checks the server and shows what will change on it and its fingerprint. Compare the fingerprint with the one on the hosting site. It is not there? Next to it stands a command that shows it in the console of the server. The same? Press **Set up the server**, then **Connect**.

Phone: after the setup press **Show the code to a phone** and point the camera at it. More: [Android](phone-android.md), [iPhone](phone-iphone.md).

## If it did not work

- **“The server did not let the app in.”** Check the user name and the key. Press **Create a key for the server** again: it is the same key. Paste the command into the console of the server. The name in the app must be the one you used to log in to the console.
- **The console asks for a password.** It is in the hosting panel or in the letter about the server, and often you can reset it there. The console does not paste text? Type the command.
- **“The server is set up, but it does not answer from here.”** The hosting site has a firewall of its own. Open there the ports the app named. Amazon Lightsail opens only 22 and 80 for Ubuntu and Debian at first.
- **“This server does not fit”** or **“Another program on the server already holds a port”.** Install plain Ubuntu or Debian on it again in the hosting panel. Everything that was on the server is erased.
- **A site you need refuses.** Try another country or another seller. For AI services there is [a check of its own](ai-services.md).
- **You no longer need it.** Delete the server on the hosting site, or you keep paying.

Other questions: [Set up your own server](own-server.md).

## To keep it safe

- **Update the system once a month.** The app does not do it. In the console of the server type `sudo -i`, then `apt update && apt upgrade`, and restart the server in the hosting panel.
- **Protect your account at the hosting company.** Whoever gets into it owns the server. Take a password you use nowhere else and turn on two-step login.
- **Give nobody the key file or the password of the server.** A code or a link from the app is enough for a friend. You will be asked about what your friend does through your server.

## If you need a proxy, not a VPN

A proxy changes the address of one program or one browser profile. It does not encrypt everything the computer does. The seller sees which sites you open through it. Buy proxies with a login and a password: without them anybody who learns the address can use it.

| Kind | What it is | What for | A fair price |
| --- | --- | --- | --- |
| Data centre | the address of a server | fast and cheap: checking prices, scripts, sites without strict protection | about $0.5–2.5 a month for an address of your own; a hundred shared ones about $3 |
| Home (residential) | the address of a home connection | sites that refuse data centres | about $1–8 per gigabyte |
| Mobile | the address of a mobile network | the strictest sites; for others usually a waste | from $2 per gigabyte or about $10 a day for an address |

Shared proxies are cheaper, but a site may have closed them because of other people. Home ones are counted in gigabytes: video through them gets expensive. Ask the seller where the home addresses come from and whether their owners agreed.

### Sellers of proxies

The choice is the same: a price on their own page without an account, a small first order without a call or a contract, ways to pay on the site. Sellers whose site says that they sell only to companies are not here. **We get no money for this and recommend nobody in particular.**

<!-- sellers: proxies -->

| Seller | Data centre | Home | Mobile | How to pay | What they ask | How to try |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | $0.50 per GB | $1 per GB | $2 per GB | Cards, Google Pay, Apple Pay, Alipay; cryptocurrency after a check of identity | A document, if you pay with cryptocurrency | First order $5, every next one from $50. The seller promises a refund in 7 days for the first; cryptocurrency is not sent back |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 shared for $3.50 a month | $4 per GB | $8 per GB; $4 with a discount on that day | Cards, PayPal, Google Pay, Apple Pay, Alipay, cryptocurrency (not for every kind) | Not found on the pages we read | 3 days and 100 MB free, but then the plan starts by itself. Refund in 14 days if at most 20% is used |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 5 own for $9 for 30 days | $7.35 per GB | $10.11 a day or $130 for 30 days for one address | Cards, PayPal, Google Pay, Apple Pay, Alipay, cryptocurrency | With PayPal: proof of who you are | Home ones: refund in 24 hours if they do not work and at most 100 MB is used. Cryptocurrency is not sent back |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | $1 for an address a month | $5 per GB | $7.50 per GB | Cards, PayPal, Google Pay, Apple Pay. No cryptocurrency | Everybody fills in a form: name of the company, contacts, what for. The seller writes that it refuses at least a quarter | Smallest plan $15 a month, no refunds. A free trial only on request |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | from $0.49 for an address; the order says for how long | $3.50 per GB | from $10 for an address; the order says for how long | Cards, PayPal, cryptocurrency | Not found on the pages we read | Refund or another proxy in 24 hours if it does not work |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | $2.50 for an address in the USA a month, from 5 addresses | $3.50 per GB | from $250 a month | Cards, PayPal. No cryptocurrency | Not found on the pages we read | Free trial without a card. Data centre: refund in 2 days |
| [Webshare](https://www.webshare.io/pricing) | 100 shared for $2.99 a month | $3.50 per GB | not found | Cards; Google Pay and Apple Pay on a phone | Not found on the pages we read | 10 shared ones and 1 GB a month free, without a card. Refund in 2 days with little traffic |

<!-- /sellers: proxies -->

We did not guess: “not found” means that the pages we read have no such price. A tax may be added.

### Check before a large order

1. Buy the smallest thing: one address, one gigabyte or one day.
2. On the computer press **I have my own proxy**, on Android open **More → My own server or proxy**. Paste the line of the seller and press **Check and connect**.
3. On the page [Speed and cleanliness](../vpn/speed-and-cleanliness.md) look at the country, the speed and the lists that name the address.
4. Open the site you need. It works for a day or two? Then buy more.

It does not work? Write to the seller at once: often you have only one or two days for a refund.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
