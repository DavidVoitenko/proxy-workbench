# Проверка своего конфига WireGuard перед импортом

Команда проверяет один клиентский файл `.conf` WireGuard на вашем компьютере. Сеть она не использует, туннель не создаёт и ядро не запускает. Имена узлов не разрешаются, на диск ничего не записывается. Результат описывает только содержимое файла. Он не подтверждает, что VPN включён, работает или безопасен.

```sh
python -m proxy_workbench.wireguard_profile --conf /local/wg-home.conf
python -m proxy_workbench.wireguard_profile --stdin < /local/wg-home.conf
```

Команда печатает JSON. Код выхода 0 означает, что файл можно импортировать (`code: importable`). Код 1 означает отказ (`code: rejected`), а код 2 — ошибку аргументов. В отчёте нет ключей, адресов, имён узлов, комментариев и пути к файлу. В причинах указаны только код, номер строки и стандартное имя параметра.

## Что принимается

- Ровно одна секция `[Interface]` и ровно одна `[Peer]` в точном написании `wg-quick`.
- В `[Interface]` допустимы `PrivateKey`, `Address`, `DNS`, `MTU` и `ListenPort`. В `[Peer]` допустимы `PublicKey`, `PresharedKey`, `Endpoint`, `AllowedIPs` и `PersistentKeepalive`. Обязательны `PrivateKey`, `Address`, `PublicKey`, `Endpoint` и `AllowedIPs`.
- Ключ должен состоять из 44 символов base64 и содержать ровно 32 байта. Нулевой ключ отклоняется. Если `PublicKey` собеседника совпадает с открытым ключом самого клиента, импорт отклоняется. Отклоняется и `PresharedKey`, совпадающий с одним из ключей.
- `Endpoint` задаётся как `IPv4:порт`, `[IPv6]:порт` или `имя:порт`. Перечни `Address`, `DNS` и `AllowedIPs` пишутся через запятую. В `DNS` также допустимы домены поиска.
- Файл в UTF-8 размером до 16 КиБ и не длиннее 256 строк. Допустимы переводы строк CRLF, BOM и комментарии `#`.

## Почему импорт отклонён

| Код | Причина |
| --- | --- |
| `script_hook_forbidden` | Есть `PreUp`, `PostUp`, `PreDown` или `PostDown`. Команды из конфига не выполняются и не переносятся. |
| `obfuscation_extension_forbidden` | Есть параметры маскировки AmneziaWG (`Jc`, `Jmin`, `Jmax`, `S1`–`S4`, `H1`–`H4`, `I1`–`I5`, `J1`–`J3`, `Itime`). |
| `unsupported_key`, `unsupported_section`, `unknown_key` | `Table`, `FwMark`, `SaveConfig`, чужие секции (например `[Socks5]`) или неизвестные параметры. |
| `duplicate_key`, `noncanonical_key`, `noncanonical_section`, `duplicate_section`, `multiple_peers`, `duplicate_value` | Повторы или варианты написания, которые разные программы прочитают по-разному. |
| `key_malformed`, `peer_is_self`, `preshared_key_reused` | Ключ неверной формы или перепутан. |
| `address_invalid`, `dns_invalid`, `endpoint_invalid`, `allowed_ips_invalid`, `number_out_of_range`, `empty_value`, `empty_list_item` | Значение не разбирается однозначно или выходит за допустимые пределы. |
| `control_character`, `conf_not_utf8`, `conf_too_large`, `conf_too_many_lines`, `conf_empty` | Скрытые управляющие символы, символы направления текста, неверная кодировка или слишком большой файл. |
| `local_conf_required`, `conf_not_found`, `conf_unreadable`, `conf_changed` | Путь не указывает на обычный файл, указывает на символьную ссылку или файл изменился во время чтения. |

В отчёт попадают все найденные причины, а не только первая.

## Сводка

- `route.scope` принимает значение `limited`, `full`, `full_ipv4_only` или `full_ipv6_only`. `route.limited` равно `true`, когда `AllowedIPs` не покрывает весь адресный диапазон ни в IPv4, ни в IPv6. Флаг `includes_private_ranges` показывает, захватывает ли маршрут частные диапазоны: локальную сеть, CGNAT и ULA.
- В `dns` указано, задан ли DNS, сколько в нём серверов IPv4 и IPv6 и доменов поиска. Поле `servers_inside_tunnel` показывает, попадают ли серверы в `AllowedIPs`.
- В `ipv6` указано, есть ли у клиента IPv6-адрес и направляется ли IPv6 в туннель.
- В `peer` указаны вид `Endpoint`, наличие `PresharedKey` и значение `PersistentKeepalive`.

Предупреждения не блокируют импорт, но указывают на неоднозначные правила:

| Код | Значение |
| --- | --- |
| `allowed_ip_host_bits` | Сеть записана с битами узла (`10.0.0.9/24`). WireGuard округлит её молча. |
| `overlapping_allowed_ips` | Одна сеть из `AllowedIPs` входит в другую. |
| `split_default_route` | Весь диапазон покрыт частями (`0.0.0.0/1` и `128.0.0.0/1`), а не `/0`. |
| `endpoint_inside_allowed_ips` | Адрес сервера попадает в маршрут туннеля без `/0`. Возможна петля маршрутизации. |
| `dns_not_set`, `dns_outside_tunnel` | При полном маршруте DNS не задан, или DNS-серверы лежат вне туннеля. |
| `ipv6_not_routed`, `ipv6_address_without_route`, `ipv6_route_without_address` | IPv4 идёт в туннель целиком, а IPv6 нет, или адреса IPv6 не согласованы с маршрутами. |
| `mtu_below_ipv6_minimum` | При использовании IPv6 MTU меньше 1280. |
| `file_accessible_by_others` | Файл с закрытым ключом доступен группе или другим пользователям. Владелец может выполнить `chmod 600`. |

## Для разработчиков

`parse(data)` возвращает `WireGuardProfile`. Ключи, адреса, DNS, адрес сервера и маршруты не попадают в `repr`. `audit(data)` и `audit_file(path)` возвращают отчёт, описанный выше. Ошибки бросают `WireGuardProfileError` с полями `code` и `reasons`. Интерфейс описан в шапке модуля `proxy_workbench/wireguard_profile.py`.
