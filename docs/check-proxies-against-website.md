---
layout: guide
lang: en
title: "How to find free proxies and check them against your website"
description: "A reachable proxy is not proof that your page loads. Check both the status and the content before exporting a result."
---

# How to find free proxies and check them against your website

A reachable proxy is not proof that your page loads. Check both the status and the content before exporting a result.

### Choose a meaningful target

Use a public HTTPS test page you own or have permission to test. Give it a stable marker, such as `workbench-fixture-ready`; don't put secrets on the page. A generic status of 200 may also be returned by an error page.

### Run the check

In **Scan**, choose your test URL, enter its expected status and require the marker. Workbench can collect candidates from its public source catalog; you can also bring a list of proxies you control. A public listing does not grant permission to use a proxy. Restrict live testing to authorized infrastructure.

Open **Results → Fresh** and expand a response. Check its time and target before exporting. A passing row describes one measurement, not future availability. Try the [offline demo](demo.html) to explore results without sending a request.

## Install the pinned CLI and use an approved list

With Python 3.11+, Git and pipx available:

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench --version
proxy-workbench run --help
```

For an isolated run, put only addresses your team operates in `approved.txt`, one URL per line. The following URL is a **placeholder**: replace it with a credential-free HTTPS fixture you own before running. `--no-sources` deliberately disables discovery for this controlled comparison.

```sh
proxy-workbench run --no-sources --input approved.txt --data ./fixture-run --url https://staging.example.test/health
```

Use the Scan screen described above when you also need a specific response marker. To explore discovery instead of importing addresses, review the Sources catalog first and select only sources and proxies you are authorized to use.

## Read the result before exporting

| What you see | Interpretation |
| --- | --- |
| Expected status and your unique marker | The target check passed at this time. |
| HTTP 200 without your marker | Something responded, but not the expected content. Inspect your fixture directly. |
| Certificate or hostname mismatch | Keep TLS verification on and investigate the configured hostname and chain. |
| Refusal or challenge | Stop. Do not switch upstreams to continue. |

An echo service reporting an address is not proof that your target serves the right page. Use a short marker controlled by the target owner rather than comparing a whole page containing timestamps.

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
