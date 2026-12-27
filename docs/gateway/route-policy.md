# Destination rules for a group port

A [group port](group-ports.md) can restrict which destinations clients may request. Rules apply in order to HTTP requests, HTTP CONNECT and SOCKS5 connections before the gateway selects an upstream proxy.

- `allow` keeps the request in this group. Its existing pool, filters, denylist and traffic limits still apply.
- `block` refuses the request with HTTP 403 or SOCKS5 reply 02.
- The first match wins. With a policy installed, an unmatched destination is blocked. An empty list blocks every destination.
- A group without a policy retains the usual group-port behavior. Clearing a policy removes the destination restriction.

## Sensitive sites on shared pools

The public gateway and group ports refuse names on the
[built-in sensitive destination list](../vpn/vpn-policy.md#check-sensitive-destinations)
before choosing an upstream. This applies even to a group with no rules.
Neither an explicit allow nor clearing a group's rules changes that floor.
A public group preview reports `personal_only`. The client receives HTTP 403
or SOCKS5 reply 02. Workbench never retries the request through another
pool or switches to a direct connection.

For HTTP and CONNECT the gateway checks both the request target and the
visible `Host` header. Even when a group allows the IP in the target, a
protected name in either place triggers the personal-exit refusal. The
listener counts it once in `personal_only_refusals`, even if the group
would also refuse the request. The counter stores no names. Matching uses
whole DNS labels and includes subdomains. The list cannot cover every
service or recognize every alias.

SOCKS5 supplies one destination. If a client resolves a name itself and
sends only an IP address, the gateway can apply IP rules but cannot recover
the name. It does no reverse lookup and cannot see headers inside a tunnel.
To restrict a group to known names, allow only those names and leave IP
addresses unmatched. Use an explicitly chosen trusted personal exit for
protected services. Its existing restrictions still apply.

## Desktop editor

Open **Gateway → Group ports → Access rules** on a stopped group. Paste JSON or load a local file, enter a domain or IP and choose **Preview decision**. The preview checks the draft locally without a DNS lookup or connection. **Apply access rules** saves the policy. Start the port after reviewing the outcome. A running group allows inspection and client exports. Its own access rules are read-only.

## Example file

Save this UTF-8 JSON as `rules.json`.

```json
{
  "schema": 1,
  "rules": [
    {"match": "private.example.test", "action": "block"},
    {"match": "*.example.test", "action": "allow"},
    {"match": "example.test", "action": "allow"},
    {"match": "192.0.2.1", "action": "block"},
    {"match": "192.0.2.0/24", "action": "allow"},
    {"match": "2001:db8::/32", "action": "allow"}
  ]
}
```

Names use ASCII letters, digits and hyphens in dot-separated labels. Case and a final DNS dot are insignificant. A leading `*.` matches one or more subdomain labels and leaves the parent name separate. The suffix must contain at least two labels. IP addresses and CIDR prefixes match literal addresses only. Use canonical network prefixes with host bits set to zero.

**The policy checks the destination supplied by the client.** It does no DNS lookup and cannot determine the eventual IP address of a hostname. It does not inspect the contents of an established tunnel. Ports and paths do not change the decision. Direct local gateway status and metrics requests do not create an upstream connection.

HTTP, CONNECT and SOCKS5 use the same ASCII IDNA spelling for names.
The gateway refuses repeated Host headers. With a group policy, a supplied
Host must agree with the request target, including its effective port.
A missing Host remains acceptable when the target supplies the destination.
Declaring Host in the Trailer header yields HTTP 400 before
upstream selection. An undeclared Host received in the final chunk closes
the upstream stream without forwarding the trailer block. Body bytes already
sent remain counted.

Files are limited to 128 KiB and 256 rules. Unknown fields, duplicate JSON keys, credentials, URLs in rules and executable PAC scripts are rejected. There are no direct connections, redirects to other groups or downloads of additional rules.

## Check and apply locally

You can test a file before creating a group. None of these commands starts a listener or connects to the destination.

```sh
python -m proxy_workbench.route_policy validate rules.json
python -m proxy_workbench.route_policy dry-run private.example.test --file rules.json
python -m proxy_workbench.route_policy dry-run https://docs.example.test/guide --file rules.json
```

The first dry run returns `{"host":"private.example.test","action":"block","rule":1,"reason":"matched"}`. The second allows the request under rule 2. A missing match gives `default_block`. A group without a policy gives `unrestricted`. Omit credentials, queries and fragments. A successful decision, including a block, has exit code 0. Invalid input or a file error has exit code 2.

Replace `DATA` with the data folder and `ID` with the group ID shown by `list`. Stop the group before editing. For CLI changes, quit the local GUI so it releases its instance lock.

```sh
python -m proxy_workbench.route_policy list --data DATA
python -m proxy_workbench.route_policy import rules.json --data DATA --group ID
python -m proxy_workbench.route_policy dry-run 192.0.2.1 --data DATA --group ID
python -m proxy_workbench.route_policy export saved-rules.json --data DATA --group ID
```

Import replaces the group's rules after validation. Export creates a new file containing only the policy. Review hostnames and networks before sharing it. A damaged configuration prevents startup of the affected manager. Keep a copy and repair the file before reopening the app. A running listener uses the rules it started with.

To remove the restriction completely, run `python -m proxy_workbench.route_policy clear --data DATA --group ID`. Start the port explicitly in the GUI after reviewing the result.

## Use one CONNECT port without PAC

Use this Desktop option for an HTTPS client that supports an HTTP proxy with CONNECT. It creates one temporary port on `127.0.0.1` for all local apps. Use a trusted computer and only destinations you own. The port has no login. Workbench leaves client and system settings unchanged.

1. Start the intended groups. Open **Gateway → Group ports → Access rules → Client routes and PAC export**. Add routes or load a saved [client JSON](#review-a-route). Include at least one running group. Put exact exceptions before broad rules. For example, send `docs.example.test` to A, block `private.example.test` and send `*.example.test` to B.
2. Approve each group and each direct destination. In **Local CONNECT port for clients without PAC**, supply one exact IPv4 address and port for each direct destination you own. Confirm ownership. The address and approvals are separate from the saved JSON.
3. Enter a test target and choose **Preview CONNECT route**. A bare name assumes port 443. Check the first matching rule and the group's own access decision. Preview does no DNS lookup or connection to a destination. Choose **Start CONNECT port** after review. Changes to the list, test target, direct addresses or selected group instances require another review.
4. Copy the displayed `127.0.0.1:PORT` to the client's HTTP proxy field for HTTPS. Disable fallback and bypass rules in that client. Only CONNECT with an explicit destination port is supported. Plain HTTP, SOCKS and UDP are unsupported.
5. Remove the proxy from the client before choosing **Stop CONNECT port** in **Group ports** or changing networks. Stopping a selected group or exiting the app also closes the port and its tunnels. Recheck the new port on every start. Another process can reuse an old port.

Unmatched and blocked targets receive HTTP 403. The selected group still applies its own restrictions, traffic limits and upstream checks. If it refuses or fails, no other route is tried. The router verifies the active listener and the accepted loopback connection before sending a fresh CONNECT without client headers. It allows up to 32 simultaneous clients. A tunnel closes after 90 seconds of inactivity in either direction or one hour in total.

**Direct traffic bypasses the group and exposes your IP.** Use a public IPv4 for an exact public name and a [private device address](#create-and-move-a-local-device-list) for a local device. A literal device address must match exactly. For example, approving `printer.local` with `192.168.1.20:8443` allows only CONNECT to `printer.local:8443`. Workbench dials the pinned address without DNS and refuses any other port. It cannot verify ownership or inspect the tunnel. Keep certificate verification enabled. PAC exports have their own broader direct behavior, described below.

## Export client routes to a local PAC

Use `proxy-workbench route-policy to-pac` to choose a route **in one PAC-aware client**. Group access rules above still apply after the client selects a group. This command leaves the group, client and system network settings unchanged.

### Export from Desktop

Chrome and Firefox both used an exported file in disposable profiles.
Requests for the group rule reached the selected group. An explicitly
approved direct destination reached the local test origin. An unlisted
destination failed without a direct request. These are client routing
checks. A program that ignores PAC does not inherit these rules.

1. Start each group you plan to use. Open **Gateway → Group ports → Access rules → Client routes and PAC export**. The client list starts with the group's **saved** rules. Each `allow` becomes a route through that group and each `block` remains a block. Without saved rules the list starts empty and blocks everything. Changes here leave the group and system settings untouched.
2. Enter a domain such as `docs.example.test` or `*.example.test`, select **Block** or a running group by its name and loopback port, then click **Add route**. Remove or move rules up to put exceptions before broader rules. The first match wins. Remove unsupported IP and network rules before exporting. Use **Replace routes from client JSON** to load the [client format below](#review-a-route). **Save routes as JSON** stores only the list. To extract destinations from an existing PAC, use [the restricted CLI import](#import-destination-rules-from-a-local-pac).
3. For an exception you own, select **Direct to my domain** and enter one exact public name, or **Direct to my local device** for one [eligible device](#create-and-move-a-local-device-list). These routes bypass the gateway on all ports. The destination sees your IP and DNS may be local. No wildcard or protected service can receive a direct permission.
4. Confirm each group port and each direct destination separately, including routes loaded from JSON. Enter a test address and click **Preview PAC route**. Check the first matching rule and, for a group, its own access decision. Unmatched addresses use `PROXY 127.0.0.1:9` to fail closed. Keep port 9 unused.
5. Click **Confirm and export PAC** to download `workbench-routes.pac`. The app checks each group's local status again. After a restart or port change reopen the editor and review again. Store the file privately and [enable it manually in a compatible client](#save-and-use-the-reviewed-pac). Disable it before stopping a group or changing networks.

### Review a route

1. Run `proxy-workbench route-policy list --data /local/data` to find group IDs and ports. Start the intended group in Workbench. Use your own absolute paths, group ID, port and domains throughout.
2. Save the client rules as UTF-8 JSON in `/local/client.json`. This file has a separate purpose from the group policy accepted by `import`. The first match wins. Empty rules and unmatched names block by default.

```json
{
  "schema": 1,
  "rules": [
    {"match": "private.example.test", "action": "block"},
    {"match": "own.example.test", "action": "direct"},
    {"match": "*.example.test", "action": "group", "group": "0123456789abcdef"}
  ]
}
```

3. Review the entire file. Confirm each distinct group with one `--approved-group ID:PORT` and each direct route with one `--approved-direct` followed by the exact lowercase name you own. **Direct access exposes your network IP to that site and may use local DNS.** Workbench cannot verify ownership. Omit both the direct rule and its approval if all traffic must stay proxied or blocked.

```sh
proxy-workbench route-policy to-pac /local/client.json --data /local/data \
  --approved-group 0123456789abcdef:8901 --approved-direct own.example.test \
  --target https://docs.example.test/guide
```

The example returns `decision.action` of `group`, rule 3 and port 8901. Check `decision.group_policy` for the separate saved group decision. If it blocks, the request fails there. The client never tries a second group. Repeat with `private.example.test` for rule 1, `own.example.test` for rule 2 and `example.test` for `default_block`. Omit credentials, queries and fragments. The preview interprets the generated PAC with the built-in parser. It runs no user script or DNS lookup and sends no request to a destination.

Both review and export check every approved ID and port against the selected profile, then read only `GET /status` on those ports at `127.0.0.1` without credentials or redirects. The reported pool binding must match. A stopped port, invalid status or mismatched binding aborts the operation. This local check assumes a trusted computer. It cannot authenticate the listening process or predict availability of a working upstream. Rules without groups need no `--data` or group approvals.

Use qualified ASCII DNS names or `*.example.test` for subdomains of any depth. The public `direct` action accepts only exact names. Public routes refuse IPs, networks, local and metadata names, and permissions covering protected services. The preview uses canonical lowercase names. Use a client that supplies lowercase hosts to the PAC. A trailing DNS dot is accepted. The JSON limits are 128 KiB and 256 rules. The generated PAC must also fit the [PAC parser limits](corporate-pac.md), including 64 KiB and the expression count.

### Create and move a local device list

Use `local-direct` only for devices you own on a trusted LAN. The command creates a new private client JSON file in the supplied order. It adds no default devices. A file containing only this list **blocks all other destinations** in the PAC. Copy the JSON privately to another machine and confirm that the devices still belong to you on that network.

```sh
proxy-workbench route-policy local-direct --host 192.168.1.20 --host printer.local \
  --out /local/lan.json
proxy-workbench route-policy to-pac /local/lan.json \
  --approved-local 192.168.1.20 --approved-local printer.local --target printer.local
```

The preview reports `action: direct`, `reason: approved_local` and rule 2. Try `192.168.1.21` for `default_block`. To save the PAC, repeat the preview command with `--confirm` from that preview and `--out /local/lan.pac`. **Every preview and save requires one separate `--approved-local` per listed device**, in the lowercase spelling saved in the file. The file carries no approval. The command makes no connection for a device list alone.

Each entry has the form `{"match":"printer.local","action":"local-direct"}`. You can include these entries in an ordered client policy alongside public rules. An earlier exact `block` for the same device wins. All local permissions need approval even if an earlier rule blocks them. Group policies cannot import these permissions.

- Use a single private IPv4 address in `10/8`, `172.16/12` or `192.168/16`, excluding last octets 0 and 255. Alternatively use one ASCII device label starting with a letter under `.local`, `.lan` or `.home.arpa`. Reserved infrastructure labels and Punycode are excluded.
- Duplicate devices, IPv6, loopback, link-local, metadata endpoints, single labels, wildcards, subnets, ports and URLs are refused. The rule covers all ports for that exact host.
- The PAC compares host strings without a lookup. It cannot verify ownership or the address a name resolves to. The client may resolve names locally and connect directly to the result. Use literal addresses if you cannot trust local name resolution. Disable the PAC before changing networks.

### Save and use the reviewed PAC

Set `CONFIRM` to the preview's `confirm` value. It covers the exact JSON bytes, generated PAC and selected group settings. A change requires another review. The output must be a new local `.pac` file. Keep it private because it contains destination names and local ports.

```sh
proxy-workbench route-policy to-pac /local/client.json --data /local/data \
  --approved-group 0123456789abcdef:8901 --approved-direct own.example.test \
  --target https://docs.example.test/guide --confirm "$CONFIRM" --out /local/client.pac
```

Select the saved file in your client's automatic proxy configuration. Use a client that enforces the PAC, has no conflicting bypass rules and refuses direct fallback on failure. PAC has no portable deny directive. Workbench uses `PROXY 127.0.0.1:9` for blocked destinations, so keep that port unused. A static PAC cannot enforce a system-wide block or notice port reuse. Disable the file in the client before stopping or changing a group. Review and export again before reuse.

## Import destination rules from a local PAC

Run `proxy-workbench route-policy --help` in an installed build. It accepts
the same arguments as `python -m proxy_workbench.route_policy` below.

Use this only when the administrator approves the **destination list** for your own group and its existing pool. The group still chooses the upstream. The PAC proxy is checked against every return during conversion. It is never installed or pinned by the JSON. If the administrator requires that exact proxy for traffic, skip this import. [PAC review](corporate-pac.md) can check such routes separately.

For example, save this approved subset as `/local/sites.pac`.

```javascript
function FindProxyForURL(url, host) {
  const P = "PROXY proxy.example:8080";
  if (host === "portal.example") return P;
  if (dnsDomainIs(host, ".apps.example")) return P;
}
```

Save your own test URLs in `/local/services.txt`, one per line.

```text
https://portal.example/status
https://one.apps.example/
https://apps.example/
```

Set `PAC_SHA256` to the independently approved SHA-256 of the PAC bytes. Preview uses local files only. It runs neither JavaScript nor DNS and makes no connection.

```sh
python -m proxy_workbench.route_policy from-pac \
  --pac /local/sites.pac --confirm-sha256 "$PAC_SHA256" \
  --approved-proxy http://proxy.example:8080 --urls-file /local/services.txt
```

Read `rows` in input order. Each row gives the physical `input_line`, matching PAC return line (`pac_rule_line`), group rule number, action and reason. The first two URLs match rules 1 and 2. The parent domain on line 3 has no PAC route and gets `default_block`. A `personal_only` refusal takes priority over an allow. The list checks examples against both interpreters. The entire PAC determines the policy, including branches outside the examples.

### Compare, back up and restore a group

Stop the approved group, quit the GUI and verify its ID with `list`. Replace `DATA` with the absolute local profile path and `ID` with the group ID. Adding both options to the preview compares the proposed rules with the saved group policy. The comparison leaves the group unchanged.

```sh
python -m proxy_workbench.route_policy list --data DATA
python -m proxy_workbench.route_policy from-pac \
  --pac /local/sites.pac --confirm-sha256 "$PAC_SHA256" \
  --approved-proxy http://proxy.example:8080 --urls-file /local/services.txt \
  --data DATA --group ID
```

Check `message` and `summary` for newly allowed, newly blocked and unchanged decisions **on the supplied URLs only**. Repeated URLs count separately. For a group without rules, the example above newly blocks line 3. Check each row's `previous` decision and `change` alongside the proposed action. Both decisions include the shared pool's sensitive-site restrictions. A different rule with the same action counts as unchanged. Inspect the complete JSON for changes outside the sample, including the loss of any earlier IP permissions.

Set `POLICY_SHA256` to the reviewed preview's `policy_sha256` and `REVISION` to its `current_revision`. Save and inspect the new JSON before running the import. Keep both files private because they contain destinations.

```sh
python -m proxy_workbench.route_policy from-pac \
  --pac /local/sites.pac --confirm-sha256 "$PAC_SHA256" \
  --approved-proxy http://proxy.example:8080 --urls-file /local/services.txt \
  --save-destinations /local/rules.json --confirm-policy-sha256 "$POLICY_SHA256"
python -m proxy_workbench.route_policy import /local/rules.json \
  --data DATA --group ID --confirm-policy-sha256 "$POLICY_SHA256" \
  --expect-revision "$REVISION" --backup /local/before-pac.json
python -m proxy_workbench.route_policy dry-run apps.example --data DATA --group ID
```

The save and backup steps each require a new file. A changed PAC gives `pac_pin_mismatch`. The policy pin checks the exact JSON bytes at save and import, including whitespace. On `policy_pin_mismatch`, review the source and preview again. Using `--backup` requires both the policy pin and `--expect-revision`. Import verifies the previous rules under the GUI lock and creates the backup before replacing them. Omitting both backup and revision skips these protections.

Keep the import result's `backup_sha256` separately as `BACKUP_SHA256`. To undo the change, stop the group, close the GUI and use the same profile and ID.

```sh
python -m proxy_workbench.route_policy restore /local/before-pac.json \
  --data DATA --group ID --confirm-backup-sha256 "$BACKUP_SHA256"
```

Restore checks the exact backup bytes and the installed policy revision. A revision identifies the profile path, group ID and normalized ordered rules. Reinstalling identical rules yields the same revision. If the current rules differ, `policy_revision_mismatch` prevents replacement. Review the current rules before proceeding. On `backup_pin_mismatch`, locate the original backup. A prior `null` policy restores unrestricted destinations subject to the sensitive-site check. An empty rule list restores a block on all destinations. Neither command starts the group or replaces pool settings.

### Supported conditions

- Each `if` or `else if` must return the same approved HTTP or HTTPS proxy when matched. Fall through without a return to block other destinations. A final unconditional proxy, any `DIRECT`, another proxy or a fallback chain rejects the whole conversion.
- Combine positive tests with `||`. Use `host == "name.example"`, `===`, or `shExpMatch(host, "name.example")` for a lowercase exact name. The shell pattern `*.name.example` includes subdomains only. String constants are allowed.
- `dnsDomainIs(host, "name.example")` adds both the parent and its subdomains. A leading dot omits the parent. The 256-rule limit applies after expansion. URL tests, negation, general globs and nested conditions in a matching branch are refused.
- Use public DNS names for the proxy, patterns and examples. IPs, single labels, local names and known metadata destinations are refused. Offline name checks cannot verify where DNS will resolve. Group rules apply to every port and path for the requested host.
- Use absolute local paths without links for the PAC, URL list and new JSON. The list accepts up to 256 HTTP(S) URLs in 64 KiB of UTF-8. Omit credentials, queries and fragments. One invalid example aborts the conversion.

## Правила назначения для порта группы

Сначала проверьте файл командой `validate`, затем выполните `dry-run` для нужного адреса. Команда показывает решение и номер первого совпавшего правила. Действие `allow` разрешает запрос через текущую группу, а `block` отклоняет его. Если правило не найдено, запрос блокируется. Пустой список запрещает все назначения. Команда `clear` снимает ограничение, поэтому у неё другой результат.

Шаблон `*.example.test` включает поддомены любой глубины. Само имя `example.test` укажите отдельной строкой. IP-адреса и сети проверяются только при обращении по числовому адресу. Имена не разрешаются через DNS. Правила не анализируют содержимое открытого туннеля.

Общий шлюз и порты групп проверяют имя в адресе HTTP или CONNECT и в видимом заголовке `Host`. Если хотя бы одно имя защищено, шлюз возвращает HTTP 403 до выбора выхода. Разрешение IP в правилах группы этого не меняет. Счётчик `personal_only_refusals` учитывает такой отказ один раз. В SOCKS5 для защищённого имени ответом будет код 02. Если клиент передал только IP, шлюз не узнает имя. Чтобы пропускать только известные имена, разрешите их по отдельности и не добавляйте разрешений для IP и подсетей.

Для импорта через командную строку остановите порт и закройте приложение. После импорта порт остаётся выключенным. При экспорте создаётся новый JSON только с правилами. Перед передачей файла проверьте, можно ли раскрывать указанные в нём имена и адреса.

### Один порт CONNECT без PAC

1. Запустите нужные группы и откройте **Шлюз → Порты групп → Правила доступа → Маршруты клиента и экспорт в PAC**. Составьте список или загрузите [клиентский JSON](#review-a-route). Выберите хотя бы одну работающую группу. Разместите исключения перед общими правилами. Подтвердите каждую группу и каждое прямое назначение.
2. В разделе **Локальный порт CONNECT для клиентов без PAC** подтвердите, что разрешённые ресурсы принадлежат вам. Для каждого прямого маршрута введите точный IPv4 и порт. Для домена нужен публичный IPv4, для локального устройства — частный. Если в правиле указан IP, адрес должен совпадать. Например, для `printer.local` с адресом `192.168.1.20:8443` разрешён только запрос к `printer.local:8443`. Соединение идёт без DNS в обход группы и раскрывает ваш IP. Адреса и согласия не входят в JSON. Эти ограничения на прямой доступ не действуют в выгруженном PAC.
3. Введите тестовый адрес и нажмите **Проверить маршрут CONNECT**. Для имени без порта используется 443. Проверьте первое совпадение и решение группы. Запрос без совпадения или с запретом получает HTTP 403. При отказе нет перехода к другой группе или прямому соединению.
4. Нажмите **Запустить порт CONNECT**. Укажите показанный `127.0.0.1:ПОРТ` в клиенте как HTTP-прокси для HTTPS. Отключите обход прокси и прямое подключение при ошибке. Порт доступен всем местным приложениям без пароля. Используйте доверенный компьютер и сохраняйте проверку сертификатов. Поддерживается только CONNECT с явным портом назначения. Одновременно доступно до 32 подключений, до часа на туннель и до 90 секунд простоя в любом направлении.
5. Перед сменой сети или остановкой удалите прокси из настроек клиента. В разделе **Порты групп** нажмите **Остановить порт CONNECT**. При остановке выбранной группы или выходе из приложения порт и туннели закроются. При новом запуске заново проверьте адрес.

### Выбор маршрута в клиенте через PAC

В приложении запустите нужные группы и откройте **Шлюз → Порты групп → Правила доступа → Маршруты клиента и экспорт в PAC**. В отдельный список попадут сохранённые правила группы. Действие `allow` направит запрос через эту группу, а `block` сохранит запрет. При пустом списке заблокированы все адреса. Настройки системы и шлюза не меняются.

1. Введите домен или шаблон вида `*.example.test`, выберите блокировку или работающую группу по имени и порту. Нажмите **Добавить маршрут**. Поднимите исключения выше общих правил. Удалите неподдерживаемые IP и сети. Можно сохранить список в JSON или заменить его из [клиентского JSON](#review-a-route). Для извлечения адресов из готового PAC используйте [импорт через CLI](#import-destination-rules-from-a-local-pac).
2. Для прямого доступа укажите точное имя своего домена или адрес своего устройства в доверенной сети. Подтвердите отдельно каждый такой адрес и каждый порт группы. Подтверждения в JSON не сохраняются. Прямой доступ обходит шлюз на всех портах и раскрывает ваш IP. Шаблоны и защищённые сервисы для него недоступны.
3. Введите адрес и нажмите **Проверить маршрут PAC**. Проверьте номер первого совпадения и отдельное решение группы. Без совпадения клиент обращается к `127.0.0.1:9`, поэтому этот порт должен быть свободен.
4. Нажмите **Подтвердить и выгрузить PAC**. После повторной проверки локальных портов начнётся загрузка `workbench-routes.pac`. Если группа перезапущена или порт изменился, снова откройте редактор и повторите проверку. Храните файл в закрытой папке и подключите его вручную в клиенте.

Команда [`route-policy to-pac`](#export-client-routes-to-a-local-pac) читает отдельный JSON. Первое совпадение определяет маршрут. Действие `block` и отсутствие совпадений блокируют запрос. Для `group` запустите выбранную группу и укажите `--approved-group ID:ПОРТ`. Для `direct` подтвердите точное имя собственного сайта через `--approved-direct`. Сайт увидит ваш внешний IP, а запрос DNS может пройти через локальную сеть.

Сначала проверьте адрес через `--target`. Поле `decision` показывает действие и номер правила, а `group_policy` — отдельное решение группы. Команда сверяет настройки с локальным ответом `/status` каждого указанного порта. При отказе другая группа не подбирается. Для записи добавьте `--confirm` со значением `confirm` из проверки и `--out` с абсолютным путём к новому файлу `.pac`.

Для своих устройств в доверенной сети создайте [отдельный список](#create-and-move-a-local-device-list) командой `route-policy local-direct --host 192.168.1.20 --host printer.local --out /local/lan.json`. Укажите только точные частные IPv4 или имена устройств в `.local`, `.lan` и `.home.arpa`. При переносе JSON проверьте, кому принадлежат адреса в новой сети. Каждый раз при проверке и записи PAC добавляйте к `to-pac /local/lan.json` оба подтверждения `--approved-local 192.168.1.20 --approved-local printer.local` и цель `--target printer.local`. Для второго правила результатом будет `direct` с причиной `approved_local`. Более ранний `block` имеет приоритет. Без других правил все остальные адреса блокируются.

PAC сравнивает имена без DNS. Клиент может разрешить имя локально и напрямую подключиться к полученному адресу на любом порту. Если не доверяете разрешению имён, используйте числовые адреса. Отключите PAC перед сменой сети.

Подключите файл вручную в клиенте, который соблюдает PAC без автоматического прямого подключения. Для блокировки используется `127.0.0.1:9`, этот порт должен быть свободен. Перед остановкой или изменением группы отключите PAC в клиенте. Статический файл не отслеживает смену владельца порта.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
