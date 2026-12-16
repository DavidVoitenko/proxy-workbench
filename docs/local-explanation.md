# Local explanation of saved failures (macOS FoundationModels)

`local_explanation` provides optional, on-demand explanations of saved check failure codes using Apple's local `FoundationModels` framework on macOS. It requires no API keys, uses no cloud services, opens no network sockets, and never activates Apple Intelligence or downloads models automatically.

## In the desktop app

In **Results**, open the local failure list, choose an attempt and click
**Explain** to see the recorded evidence. Then choose **Why did this check
fail?** to request a model explanation. The first step does not run the model.
Changing the selected attempt, job or filter dismisses the explanation.
The answer is in Russian for the Russian interface and in English for
other languages, subject to availability on your device.

This optional step requires the macOS app with the built-in helper and a
ready on-device model. When the model is unavailable, the saved details
remain visible. AI suggestions are advisory and cannot start another
check, change a route or edit saved results. The HTTP handler accepts
only an existing public attempt number, its job and row, and a language.
It releases the read transaction before passing the classified failure to
the helper. It never accepts a prompt or helper path from the browser.

## Privacy and safety boundaries

- **Closed inputs only:** Only a known machine failure code from the Workbench check catalog, a closed failure category, and the output language (`ru` or `en`) are passed to the helper.
- **No raw check data:** Proxy addresses, target URLs, credentials, headers, response bodies, error detail strings, and file paths are never forwarded to the model.
- **Plain text without decisions:** Output contains two short plain-text fields — `probable_cause` and `safe_hint` — with markup, URLs, IP addresses, paths, and CLI commands rejected.
- **Service refusal guardrails:** For service refusals and rate limits (`HTTP_403`, `HTTP_429`, `RATE_LIMITED`, `VERIFICATION_REQUIRED`, `HTTP_401`, `HTTP_4XX`), suggestions to bypass blocks, switch proxies or IP addresses, rotate exits, spoof identity/headers, or solve captchas are rejected.
- **No template fallback:** When macOS, Apple Intelligence, the local model, or the requested language is unavailable — or when generation times out or fails safety validation — the module returns that status honestly with `explanation: null`.

## Availability and status

Before asking for an explanation, you can query local readiness without triggering downloads or system changes:

```sh
python -m proxy_workbench.local_explanation --status --helper /path/to/proxy-workbench-local-explanation --helper-sha256 <sha256>
```

Possible availability reasons:
- `available`: Apple FoundationModels is ready on this Mac.
- `unsupported_platform`: non-macOS host.
- `unsupported_os`: macOS version older than macOS 26.
- `sdk_unavailable`: the helper binary was compiled against an SDK without `FoundationModels`.
- `device_not_eligible`: hardware does not support Apple FoundationModels.
- `apple_intelligence_not_enabled`: Apple Intelligence is turned off in macOS Settings.
- `model_not_ready`: local model assets are not ready on this device.
- `unsupported_language`: the local model does not support the requested `ru` or `en` locale.

## Prebuilding the Swift helper (source checkouts)

In packaged macOS `.app` builds, only the bundled helper inside the application bundle (`Contents/Frameworks/local-explanation/proxy-workbench-local-explanation`) is used, and custom `--helper` / `--helper-sha256` overrides are rejected.

When running from a source checkout, build the Swift helper explicitly into a local directory outside the repository and record its SHA-256 fingerprint:

```sh
mkdir -p ~/.local/libexec/proxy-workbench
swiftc -O -target "$(uname -m)-apple-macosx11.0" \
  -o ~/.local/libexec/proxy-workbench/proxy-workbench-local-explanation \
  native/local-explanation/main.swift
shasum -a 256 ~/.local/libexec/proxy-workbench/proxy-workbench-local-explanation
```

Then run with both `--helper` (absolute path, non-symlink, non-world-writable) and `--helper-sha256`:

```sh
python -m proxy_workbench.local_explanation \
  --code HTTP_403 \
  --category blocked \
  --lang en \
  --helper ~/.local/libexec/proxy-workbench/proxy-workbench-local-explanation \
  --helper-sha256 <64-hex-sha256>
```

To inspect the closed catalog of accepted codes and categories:

```sh
python -m proxy_workbench.local_explanation --list-codes --json
```

The main CLI exposes the same command as `proxy-workbench explain-local`.

## CLI flags and exit codes

| Flag | Purpose |
| --- | --- |
| `--status` | Check local FoundationModels availability without activating or downloading anything. |
| `--code CODE` | Explain a closed check failure code (for example `HTTP_403`, `HTTP_407`, `DNS_ERROR`). |
| `--category CATEGORY` | Optional closed category check (`blocked`, `proxy_auth`, `rate_limit`, `tcp`, `tls`, etc.). |
| `--lang {ru,en}` | Explanation language (`ru` or `en`). |
| `--helper PATH` | Absolute path to the prebuilt local Swift helper (source checkout mode only). |
| `--helper-sha256 SHA256` | Expected 64-character SHA-256 digest of `--helper` (required with `--helper`). |
| `--timeout SECONDS` | Timeout in seconds (`1` to `60`, default `15`). |
| `--list-codes` | Print accepted failure codes and categories. |
| `--json` | Emit structured JSON (`schema: "proxy-workbench/local-explanation"`, `version: 1`). |

Exit codes:
- `0`: `--list-codes` completed, `--status` completed, or `--code` produced a validated explanation (`ok: true`).
- `2`: invalid arguments, unknown code/category/language, or missing/untrusted/mismatched helper binary or fingerprint.
- `1`: valid request where the model is unavailable, timed out, failed, or returned rejected output.

## Python API

- `local_explanation.catalog()` — returns the closed dictionary of languages, categories, and failure codes.
- `local_explanation.status(...)` — returns read-only availability status.
- `local_explanation.explain(code, category=None, lang=None, ...)` — validates `(code, category, lang)` and invokes the verified helper.
- `local_explanation.from_saved_attempt(summary)` — maps a sanitized `check_explanation.attempt_summary` or `check_explanation.explain` dict onto `(code, category)`, returning `None` for passed or invalid attempts.
- `local_explanation.desktop(payload, *, conn=None, ...)` — single entry point for GUI/HTTP adapters accepting either `status`, `explain` by closed `code`/`category`, or `explain` by saved `(job_id, item, attempt)` via read-only `local_failures.explain`.
