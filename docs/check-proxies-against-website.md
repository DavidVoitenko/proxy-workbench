---
layout: guide
lang: en
title: "Check a proxy against your own website"
description: "A reachable proxy is not proof that your page loads. Check both the status and the content before exporting a result."
---

# Check a proxy against your own website

A reachable proxy is not proof that your page loads. Check both the status and the content before exporting a result.

### Choose a meaningful target

Use a public HTTPS test page you own or have permission to test. Give it a stable marker, such as `workbench-fixture-ready`; don't put secrets on the page. A generic status of 200 may also be returned by an error page.

### Run the check

In **Scan**, choose your test URL, enter its expected status and require the marker. Workbench can collect candidates from its public source catalog; you can also bring a list of proxies you control. A public listing does not grant permission to use a proxy. Restrict live testing to authorized infrastructure.

Open **Results → Fresh** and expand a response. Check its time and target before exporting. A passing row describes one measurement, not future availability. Try the [offline demo](demo.html) to explore results without sending a request.

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
