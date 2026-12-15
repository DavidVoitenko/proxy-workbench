# IPRoyal Datacenter

Workbench supports [manual import](personal-import.md) of private proxy
lines. Automatic account sync for IPRoyal is unavailable. Keep the dashboard
API token out of the import.

1. In the [IPRoyal dashboard](https://docs.iproyal.com/proxies/datacenter/dashboard/order-configuration),
   open **Datacenter → Details → Proxy details** for your paid order.
   Copy or download the **Formatted Proxy List**.
2. Check the [protocol and port](https://docs.iproyal.com/proxies/datacenter/using-proxy-strings).
   Workbench treats an omitted scheme as HTTP. For SOCKS5 use the SOCKS5
   port and include the scheme. Use the actual ports from your order.
   Keep the file private.
3. In **Sources → Add my proxies**, paste one entry per line or select a
   UTF-8 text file. Review counts and rejected lines, select a store and
   confirm. For an existing login use **My proxies → Change password**.

These fictional lines show the two input formats. The same address and
login can serve both protocols on different ports.

```text
192.0.2.45:12323:synthetic-dc-login:synthetic-dc-password
socks5://synthetic-dc-login:synthetic-dc-password@192.0.2.45:12324
```

Run `python -m unittest tests.test_iproyal` to exercise local preview,
one-time confirmation and session storage with those lines. The test
uses no provider account or HTTP requests.

## Why account sync is unavailable

The [Datacenter API](https://docs.iproyal.com/proxies/datacenter/api)
documents the `X-Access-Token` header and the `/v1/reseller` base path.
[Get Orders](https://docs.iproyal.com/proxies/datacenter/api/orders)
describes page numbers, totals and order IDs. Its confirmed example has a
quantity of five and an empty `proxy_data.proxies` array. The example uses
a residential product name. The [Proxies API](https://docs.iproyal.com/proxies/datacenter/api/proxies)
offers aggregate availability by country, which cannot identify a user's
purchased endpoints.

A [managed account](provider-adapters.md) needs a documented way to select
Datacenter orders, a complete list of active connection details and a
stable per-proxy identifier across password changes. A single order ID
cannot distinguish several proxies. Treating an incomplete list as a
replacement could remove valid entries.
