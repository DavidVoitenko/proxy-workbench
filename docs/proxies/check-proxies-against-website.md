---
layout: guide
lang: en
title: "How to find free proxies and check them against your website"
description: "A reachable proxy is not proof that your page loads. Check both the status and the content before exporting a result."
---

# How to find free proxies and check them against your website

A reachable proxy is not proof that your page loads. Check both the status and the content before exporting a result.

## Choose a meaningful target

Use a public HTTPS test page you own or have permission to test. Give it a stable marker, such as `workbench-fixture-ready`; don't put secrets on the page. A generic status of 200 may also be returned by an error page.

## Run the check

In **Scan**, choose your test URL, enter its expected status and require the marker. Workbench can collect candidates from its public source catalog; you can also bring a list of proxies you control. A public listing does not grant permission to use a proxy. Restrict live testing to authorized infrastructure.

Open **Results → Fresh** and expand a response. Check its time and target before exporting. A passing row describes one measurement, not future availability. Try the [browser demo](https://proxyworkbench.com/try.html) to explore results without sending a request.

## Install the pinned CLI and use an approved list

With Python 3.11+, Git and pipx available:

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v4.3.1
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

## Start from a source feed instead of a proxy list

The **all-supported** set contains 113 supported feeds, not 113 guaranteed working proxies. This example starts from a feed rather than a local list. Replace both reserved example hostnames with a credential-free HTTPS fixture you own and an **authorized feed containing only test upstreams you may use**. Do not run these placeholders as-is.

Create `target.json`:

```json
{"targets":[{"url":"https://staging.example.test/health","statuses":[200],"contains":"workbench-fixture-ready"}]}
```

```sh
proxy-workbench run --sources '["https://inventory.example.test/approved.txt"]' \
  --config target.json --data ./fixture-run --check-as-collected \
  --workers 1 --rate 1 --attempts 1 --min-success 1 --max-requests 5
```

A matching result must meet both the status and the marker. `--rate` limits request starts per second, not total traffic. Use a request budget as well. If the owner permits recurring tests, append `--watch 30` to recheck working entries every **30 minutes** and refresh the export. This does not discover a new proxy every 30 seconds; end the process with Ctrl+C when the test window closes. Stop immediately on a refusal, a challenge or a rate limit; do not rely on the watch interval to enforce those rules.

To compare approved test regions, add `--country DE,NL` **before the first run**, using the project's country database (see the [manual](../program/guide.md)). This filters candidates by their estimated country, not the location or owner of the origin server. It is not proof of physical location, permission or a stable exit. Record the timestamp along with the region.

[All guides](../pages/free-proxy-guides.md) · [Privacy and responsible use](../privacy.md)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
