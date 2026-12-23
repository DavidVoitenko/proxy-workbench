# Local explanations of saved failures

`local_explanation` provides optional, on-demand explanations of saved check failure codes. Apple FoundationModels remains the default on macOS and uses no sockets. On macOS, Windows or Linux, explicitly select **Ollama on this device** to consult a model already running in your own local Ollama. On Mac this works independently of Apple Intelligence, even when the Apple model is unavailable. The application requires no API keys, starts no Ollama process, and sends no model pull, load-only or configuration request.

## In the desktop app

In **Results**, open the local failure list, choose an attempt and click
**Explain** to see the recorded evidence. Then choose **Why did this check
fail?** to request a model explanation. The first step does not run the model.
Changing the selected attempt, job or filter dismisses the explanation.
The answer is in Russian for the Russian interface and in English for
other languages, subject to availability on your device.

For Apple, use the macOS app with the built-in helper and a ready on-device model.
If Apple cannot answer, the panel keeps the recorded stages visible. It shows
the reason in English or Russian and a separate **App reference without model
assistance** hint. Other interface languages show a localized availability
notice and hint. **Try explaining again** repeats only the explanation request.
It does not repeat the check or change the saved attempt.

For Ollama, choose it in **Explanation engine**, enter the exact lowercase
local model name and tag shown by your running service, then select **Ask local
Ollama**. Opening the panel, typing a name or changing the engine makes no
Ollama request. The selection applies to this attempt and is discarded when
you close the details. There is no automatic switch between engines.

The HTTP handler accepts an existing public attempt number, job, row and
language. Ollama requests additionally carry `backend: "ollama"` and
`model: "name:tag"`. The read transaction ends before the explanation request.
The browser cannot submit a prompt, server address or helper path. Suggestions
cannot start another check, change a route or edit saved results.

## Ollama on macOS, Windows and Linux

Use only a trusted local installation that you control, already serving local
weights at `127.0.0.1:11434`. Wait for the service to finish starting and
check the exact running tag in your local Ollama. A model that is only
installed must first be loaded in Ollama. Enter the running tag in place
of `name:tag` in the examples. The name and tag accept lowercase ASCII
letters, digits, hyphens, underscores and dots. Both must start with a letter
or digit. Namespaces, remote and cloud tags are rejected.

```sh
proxy-workbench explain-local --backend ollama --model name:tag --status
proxy-workbench explain-local --backend ollama --model name:tag --code DNS_TIMEOUT --lang en --json
```

The status request looks for matching installed and resident GGUF metadata
using `/api/tags`, `/api/ps` and `/api/show`. It performs no inference. The
explanation path checks residency and the matching digest again immediately
before `/api/generate`. An unlisted, inactive, remote or unverifiable model
does not receive an explanation request. The service must support persistent
HTTP connections, local GGUF metadata and structured JSON generation.

One direct IPv4 loopback connection carries the request sequence under a
single timeout. The client ignores proxy environment settings and refuses
redirects, replacement connections, oversized documents and invalid JSON.
The application cannot authenticate a process claiming to be Ollama on this
port or control its own network access. Keep the service under your control
and local only. Residency checks and generation are separate server operations.
If another process evicts or changes the model in between, the server controls
whether it reloads weights. Keep the selected model resident during the request.

Ollama selects one approved guidance ID for the failure category. Workbench
renders the corresponding localized text from the app. It never displays
model prose, tool calls, remote error text or markup. This selection is a
suggestion about what to review. It does not establish a new fact about the
saved attempt.

## Privacy and safety boundaries

- **Closed inputs only:** The only case-specific model inputs are a known failure code, an allowed category and the language (`ru` or `en`). Ollama also receives the selected local model tag, a fixed instruction, constrained choice IDs and fixed generation settings.
- **No raw check data:** Proxy addresses, target URLs, credentials, headers, response bodies, error detail strings, and file paths are never forwarded to the model.
- **Plain text without decisions:** Output contains two short plain-text fields — `probable_cause` and `safe_hint` — with markup, URLs, IP addresses, paths, and CLI commands rejected.
- **Service refusal guardrails:** For service refusals and rate limits (`HTTP_403`, `HTTP_429`, `RATE_LIMITED`, `VERIFICATION_REQUIRED`, `HTTP_401`, `HTTP_4XX`), suggestions to bypass blocks, switch proxies or IP addresses, rotate exits, spoof identity/headers, or solve captchas are rejected.
- **Visible fallback:** If the selected engine cannot answer, a validated failure code receives separately labelled app guidance in `fallback`. The response keeps `ok: false`, the refusal reason and `explanation: null`. A malformed request or missing saved attempt does not authorize inference.

## Availability and status

Before asking for an explanation, you can query local readiness without triggering downloads or system changes:

```sh
python -m proxy_workbench.local_explanation --status --helper /path/to/proxy-workbench-local-explanation --helper-sha256 <sha256>
```

For a packaged macOS build, run the launcher from your build directory without a helper override.

```sh
"dist/Proxy Workbench.app/Contents/MacOS/Proxy Workbench" explain-local --status --lang en --json
```

Apple availability reasons include the following.
- `available`: Apple FoundationModels is ready on this Mac.
- `unsupported_platform`: non-macOS host.
- `unsupported_os`: macOS version older than macOS 26.
- `sdk_unavailable`: the helper binary was compiled against an SDK without `FoundationModels`.
- `device_not_eligible`: hardware does not support Apple FoundationModels.
- `apple_intelligence_not_enabled`: Apple Intelligence is turned off in macOS Settings.
- `model_not_ready`: local model assets are not ready on this device.
- `unsupported_language`: the local model does not support the requested `ru` or `en` locale.

Ollama can report `ollama_available`, `ollama_not_running`, `ollama_not_local`,
`ollama_unavailable`, `invalid_model`, `timeout` or `invalid_output`. A successful
selection returns `ollama_ok`. An out-of-scope selection returns `unsafe_output`.
JSON distinguishes a loopback attempt with `backend: "ollama"`,
`network_used: true`, `transport: "loopback"` and `external_network_used: false`.
These fields describe the Workbench client. No model name or server metadata
is included in the response.

## Prebuilding the Swift helper (source checkouts)

In packaged macOS `.app` builds, only the bundled helper inside the application bundle (`Contents/MacOS/local-explanation/proxy-workbench-local-explanation`) is used, and custom `--helper` / `--helper-sha256` overrides are rejected.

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

## Checking live Ollama inference in a disposable Linux guest

Use a non-root account in a disposable Linux guest with only the loopback
interface and port 11434 free. Prepare the guest offline with the official
[Ollama CLI and CPU runtime](https://github.com/ollama/ollama/releases/tag/v0.40.22)
on its path, the checkout with its Python dependencies and a private copy of
the [SmolLM2 135M Q4_0 model](https://ollama.com/library/smollm2:135m-instruct-q4_0)
in Ollama's native model directory layout. Run from the checkout root.

```sh
PWB_OLLAMA_LAB=1 OLLAMA_MODELS=/opt/models \
python -m unittest -v tests.reports.test_ollama_live153
```

The test verifies the model manifest and each layer by SHA-256, starts a
private Ollama process with cloud features disabled and checks that
`explain-local --status` reports the unloaded model without generating.
The test harness then loads the weights without a prompt. It checks status
again and requests one explanation of the synthetic code `DNS_TIMEOUT` per
language. A pass requires two generation requests in the server log after
loading, two `ollama_ok` results and the approved local text in English and
Russian without fallback. A skipped test provides no evidence of inference.
This check covers the Linux CLI. It does not exercise the desktop UI, Windows
or Apple FoundationModels.

## Checking live Ollama inference on macOS

Use a non-root account, a free loopback port 11434, the official
[Ollama macOS CLI and runtime](https://github.com/ollama/ollama/releases/tag/v0.40.22)
on your path and a private copy of the same SmolLM2 model directory as above.
The test requires `/usr/bin/sandbox-exec`. From the checkout root, run

```sh
PWB_OLLAMA_MAC_LAB=1 OLLAMA_MODELS=/path/to/lab/models \
python -m unittest -v tests.reports.test_ollama_live153
```

This runs the same digest, residency and English and Russian CLI checks
against a temporary native macOS server. The test restricts the server
and CLI to loopback TCP and a temporary writable home. It waits for the
server to report cloud features disabled and device discovery complete
before checking the unloaded model. It stops its own server on exit.
This test does not invoke Apple FoundationModels or use a packaged app.

## Checking live Ollama inference from Results

For this opt-in test, use Chrome, Python Playwright and a trusted local
Ollama already serving the resident `smollm2:135m-instruct-q4_0` model at
`127.0.0.1:11434`. The test makes two real generation requests. It does
not install, start or load the model.

```sh
PROXY_WORKBENCH_TEST_CHROME=1 PWB_OLLAMA_UI=1 \
python -m unittest -v tests.reports.test_ollama_explanation_ui
```

The test saves a synthetic HTTP 503 in a temporary workspace. In English and
Russian it opens the same attempt in Results and checks that Apple is the
default. It selects Ollama, checks that a cloud tag is rejected without
sending a request, and enters the local tag. Only clicking **Ask local
Ollama** with the valid tag may send a request. Each such click must
return `ollama_ok` without fallback and display both approved fields
with the Ollama attribution. Reopening the details must restore Apple and
clear the model tag and explanation. The saved result and observation must stay
unchanged and the check must run only once. To verify inference independently,
look for two successful `POST /api/generate` entries in the private Ollama
log after loading the model. A skipped test provides no evidence of inference.

## Checking a packaged macOS build

With an existing trusted local build, Chrome and Python Playwright, run this
opt-in test from the checkout on macOS 26 or newer. The build SDK must include
FoundationModels. The test can invoke the on-device model if it is ready.

```sh
PROXY_WORKBENCH_TEST_LOCAL_APP="$PWD/dist/Proxy Workbench.app" \
PROXY_WORKBENCH_TEST_CHROME=1 \
python -m unittest -v tests.reports.test_local_helper151
```

The test saves a synthetic HTTP 503 in a temporary profile, reads the bundled
helper's status and opens the packaged Desktop on loopback. It checks that
opening the attempt sends no explanation request, then clicks **Why did this
check fail?** once. It compares the saved result and observation before and
after the click. A ready model must return both validated fields. An
unavailable model must report the same reason as the helper, keep the answer
empty and display the app hint. A passing run with `generated: false` confirms
only the unavailable path. In particular, `model_not_ready` gives no estimate
of when assets will be ready.

## CLI flags and exit codes

| Flag | Purpose |
| --- | --- |
| `--backend {apple_foundation_models,ollama}` | Select one engine. The default is Apple FoundationModels. |
| `--model NAME:TAG` | Required for Ollama. Do not combine with Apple helper settings. |
| `--status` | Check the selected local backend without generating an answer. |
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
- `2`: invalid arguments, unsupported model tag, unknown code/category/language, or missing/untrusted/mismatched helper binary or fingerprint.
- `1`: valid request where the model is unavailable, timed out, failed, or returned rejected output.

## Python API

- `local_explanation.catalog()` — returns the closed dictionary of languages, categories, and failure codes.
- `local_explanation.status(...)` — returns read-only availability status.
- `local_explanation.explain(code, category=None, lang=None, ...)` validates `(code, category, lang)` and consults the chosen backend. Both `status` and `explain` accept `backend='ollama', model='name:tag'`.
- `local_explanation.from_saved_attempt(summary)` — maps a sanitized `check_explanation.attempt_summary` or `check_explanation.explain` dict onto `(code, category)`, returning `None` for passed or invalid attempts.
- `local_explanation.desktop(payload, *, conn=None, ...)` — single entry point for GUI/HTTP adapters accepting either `status`, `explain` by closed `code`/`category`, or `explain` by saved `(job_id, item, attempt)` via read-only `local_failures.explain`.
