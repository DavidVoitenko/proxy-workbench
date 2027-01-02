# Declarative check bundles (`check-bundle`, version 1)

[Русский](check-bundle.ru.md)

The `proxy_workbench.proxies.results.check_bundle` module describes, validates, and compiles custom declarative checks for your own public HTTPS service **without executing code**, making network requests, performing DNS lookups, or modifying the database or active profiles.

The output of `convert` is a regular `--config` JSON file that runs directly on the built-in `proxytool` / `probes` engine (for example, with `proxy-workbench scan --config ...`).

## Direct use without conversion

Start by inspecting the example locally: `proxy-workbench check-bundle preview examples/check-bundle.json`. It contains only fictional `.invalid` addresses and sends no requests. For your own HTTPS services, copy that file into your own JSON file with your domains and rules, verify it with `preview`, and pass your file via `--check-bundle FILE` to `test`, `scan`, or `run` instead of `--config` and `--url`. In `run` (without `--no-sources`), you can combine it with `--source-bundle FILE`. Running a check uses the selected proxy accesses and may consume paid traffic.

## Document schema (version 1)

The input file must be a regular local UTF-8 JSON file without a BOM, without duplicate keys, without `NaN`/`Infinity`, at most `262144` bytes (256 KiB), and with a nesting depth of at most `16`.

Allowed document fields:

- `version` (required): integer `1`.
- `name` (required): non-empty string of `1..120` characters.
- `description` (optional): non-empty string of `1..400` characters.
- `sites` (optional): object with `1..16` named sites (keys matching `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`, case-insensitively unique):
  - `origin` (required): `https://host[:port]` for a public domain name (up to `256` characters, without path, query, fragment, userinfo, or IP literals).
  - `path_prefix` (optional): path prefix restriction (for example, `"/api"` or `"/"`); if set and not `"/"`, it must not end with `"/"`.
  - `description` (optional): string of `1..400` characters.
- `templates` (required): object with `1..32` reusable check templates (keys matching `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`, case-insensitively unique):
  - `method` (optional): `"GET"` (default) or `"HEAD"`.
  - `description` (optional): string of `1..400` characters.
  - `rules` (required): non-empty list of `1..32` typed check rules.
- `checks` (required): non-empty list of `1..20` checks (the built-in `probes.MAX_TARGETS` limit):
  - `id` (required): unique identifier (`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`, case-insensitively unique).
  - `name` (optional): display name (`1..120` characters; defaults to `id`).
  - `template` (required): exact template name from `templates`.
  - `site` or `origin` (exactly one of the two): a reference to a site from `sites` (in which case `path` must stay within `site.path_prefix`, including the prefix itself, on a path-segment boundary) or an explicit HTTPS `origin`.
  - `path` (required): ASCII path matching `/[A-Za-z0-9._~/-]*` of `1..512` characters, without `//`, `.`, or `..`.
  - `rules` (optional): list of up to `32` additional rules extending the template.

The combined URL `origin + path` must not exceed `768` characters. Each `(method, url)` pair must be unique within the file.

## Rule types and `--config` mapping

Only the built-in safe rules of the `proxytool` / `probes` engine are supported:

| `type` | Required / allowed fields | Fields in compiled `--config` | Notes |
| --- | --- | --- | --- |
| `status` | `codes`: list of `1..16` unique integers `100..599` | `statuses` | Defaults to `[200]`; cannot be duplicated with the template |
| `content_type` | `value`: RFC 9110 media type (`1..128` characters) | `content_type` | Cannot be duplicated with the template |
| `text` | `contains` and/or `not_contains` (`1..4096` characters) | `contains`, `not_contains` | Contradictions (`contains` inside `not_contains` or vice versa) and duplicate rules are rejected |
| `json` | `path` (`1..200`, `.`-separated segments), `op`, `value` (except for `exists`) | `json_assertions` | `op`: `exists`, `equals`, `not_equals`, `type`, `contains`, `min`, `max`; `type`: `object`, `array`, `string`, `number`, `boolean`, `null`; up to `32` per check |
| `sha256` | `value`: 64 hex characters | `sha256` | Normalized to lowercase |
| `size` | `min_bytes` (`0..1048576`) and/or `max_bytes` (`1..8388608`) | `min_body_bytes`, `max_body_bytes` | `min_bytes <= max_bytes`; cannot be duplicated with the template |

### How rules are combined

- Singleton rules (`status`, `content_type`, `sha256`, `size`, `text.contains`, `text.not_contains`) cannot be specified twice (neither within a template nor between a template and a check).
- JSON rules from the template are applied first, followed by those from the check. For `not_equals`, the field must be present in the response; the compiler adds `exists` when needed. The engine accepts up to 32 assertions including added ones. Exact duplicates are rejected.
- Rules targeting the same path are checked for compatibility of types, bounds, and fixed values, including constraints on nested fields. The boolean `true` is distinct from the number `1`. A bodyless response cannot require non-empty text or JSON. Any required substring must fit within the byte limit when UTF-8 encoded.
- The scanner enforces the smaller of the two response-body limits: the per-check `max_bytes` and the global `--max-bytes` (1 MiB by default).
- `HEAD` checks cannot include `text`, `json`, `sha256`, or `size.min_bytes > 0`.

## Security restrictions

The validator inspects local data only.

- Unknown fields, archives, binary or executable files, symbolic links, and non-local paths are forbidden.
- Only the rule types listed above are supported. Text is matched literally. Code, commands, regular expressions, and substitutions are never executed. The validator rejects common code markers, template substitutions, and external links in metadata. Arbitrary HTTP headers cannot be configured.
- URLs require lowercase `https://` and forbid credentials (`user:pass@`), query parameters (`?`), fragments (`#`), percent-encoding (`%`), and auth/captcha/bypass path segments (`login`, `signin`, `sign-in`, `auth`, `authenticate`, `oauth`, `oauth2`, `sso`, `captcha`, `recaptcha`, `hcaptcha`, `turnstile`, `bypass`, `unblock`).
- All IP literals (including IPv4/IPv6 and alternative numeric forms), `localhost`, `.localhost`, `.local`, `.internal`, `.lan`, `.home.arpa`, `.localdomain`, `.corp`, `.home`, `.private`, `.intranet`, `.arpa`, `.onion`, and known metadata hosts are forbidden.
- The validator checks for signs of credentials, private keys, and tokens, including inside nested JSON values. It cannot detect an arbitrary string that has no recognizable secret pattern.
- Error messages report only a stable error code and the structural location of the error — raw values from the document are never printed.

## CLI and Python API

The `id` field becomes the target name in the compiled configuration and the identifier in scanner results. The `name` field is used in previews. `bundle_sha256` is computed over the raw bytes of the source file; `config_sha256` is computed over the compact UTF-8 JSON of the compiled configuration with sorted keys.

```sh
python -m proxy_workbench.check_bundle check examples/check-bundle.json
python -m proxy_workbench.check_bundle preview examples/check-bundle.json --allow-host status.service.invalid --allow-host assets.service.invalid --allow-host edge.service.invalid
python -m proxy_workbench.check_bundle convert examples/check-bundle.json --output my-checks.json
```

Invocation via the main CLI:

```sh
proxy-workbench check-bundle check <bundle> [--allow-host HOST ...]
proxy-workbench check-bundle preview <bundle> [--allow-host HOST ...]
proxy-workbench check-bundle convert <bundle> --output <new-file> [--allow-host HOST ...]
```

The scanner accepts the generated file via `--config`. Scanning runs separately and requires access to the listed services.

```sh
proxy-workbench scan --config my-checks.json ...
```

- **check** — validates the bundle and prints a JSON summary (`ok`, `version`, `name`, `bundle_sha256`, `config_sha256`, `sites`, `templates`, `checks`, `hosts`, `rule_types`).
- **preview** — additionally prints a normalized description of each check (`items`) without writing any files.
- **convert** — creates a **new** `--config` file via a temporary directory and `os.link`; an existing file or symlink is never overwritten, and validation or file-preparation errors prevent publication. The filesystem must support hard links.
- **--allow-host HOST** — repeatable allowlist of public hosts; when specified, every target in the bundle must belong to an allowed host. In the Python API, `allow_hosts=None` disables the filter, while an explicit empty list allows no hosts.

The command exits with `0` on success and `2` on any validation error, I/O error, or output file conflict (printing `<E_CHECK_BUNDLE_*>: ...` to `stderr`).

Possible error codes include `E_CHECK_BUNDLE_IO`, `E_CHECK_BUNDLE_JSON`, `E_CHECK_BUNDLE_SCHEMA`, `E_CHECK_BUNDLE_REFERENCE`, `E_CHECK_BUNDLE_COLLISION`, `E_CHECK_BUNDLE_FORBIDDEN`, and `E_CHECK_BUNDLE_ENGINE`.

A safe example bundle is in [`examples/check-bundle.json`](../../examples/check-bundle.json) and uses only synthetic `.invalid` domains. Offline validation guarantees syntactic and policy compliance as well as compatibility with the `--config` engine, but does not verify external service reachability, DNS records, or actual server response bodies.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
