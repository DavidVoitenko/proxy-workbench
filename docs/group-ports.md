# Group ports

Open **Rotating Gateway → Group ports → Add group**. Enter a name and a free local TCP port. For example, save a group with country **DE** on port **8901** and another with **US** on **8902**.

1. Choose the current export or an existing pool. For a manual group, select rows in **Results** first, then choose the selected addresses when creating the group.
2. Optionally enter a tag, protocol, two-letter **endpoint** country code or maximum latency in milliseconds. Each condition narrows the previous selection. A blank latency or zero means no latency limit.
3. Save the group, check **Available**, then choose **Start port**. Configure your client with `127.0.0.1` and the group's port. HTTP and SOCKS5 use the same local TCP port.
4. Stop the port before editing or deleting the group. Closing a browser tab can leave a port running. Quitting the app stops all group ports. Restarting the app leaves them off.

**Any program on this computer can use an enabled port without a password.** The listener binds only to `127.0.0.1`. Profile names and tags are public labels. Keep passwords and API keys out of them.

## Which addresses can be served?

Only fresh addresses in the published export are eligible. The local denylist still applies. The gateway rotates among matching addresses and never switches to a different pool when it runs out. The port follows new publications for the same collection, check profile and revision. If those change, stop the port, review the new selection and explicitly restart it.

For a named pool, the address must also be an active pool member and still belong to its collection. Reserves and members in cooldown or probation do not count. A manual selection is fixed when you save it. A tag follows changes to the marks in Results. The gateway normally refreshes its list every two seconds. Existing connections can finish on the original proxy.

An empty group cannot start. A previously active group that becomes empty refuses new HTTP requests with **502** and rejects SOCKS5 connections. Check the export, selected pool, marks and filters. A busy port stays off until you free it or choose another number.

## Traffic and storage

A blank limit allows unlimited traffic. **Zero bytes** blocks transfers. The limit covers relayed bytes in both directions. The daily and monthly periods reset at midnight UTC at the start of the next day or month. The total period has no automatic reset. Changing the period starts a new allowance. An exhausted listener refuses new HTTP requests with **429** and rejects SOCKS5 connections.

The local `group-ports.json` stores profile settings, identifiers for selected endpoints and usage counters. It stores no client credentials or automatic start flag. Counters are saved when you view the running group's status and when you stop it. An abrupt shutdown can lose usage since the last save.

## Порты групп

Откройте **Ротирующий шлюз → Порты групп → Добавить группу**. Укажите имя и свободный порт. Например, для Германии выберите **DE** и **8901**, для США — **US** и **8902**.

Можно взять текущий экспорт или существующий пул. Для ручной группы сначала отметьте строки в результатах. Фильтры по метке, протоколу, стране адреса и задержке применяются одновременно. Сохраните группу, проверьте число доступных адресов и нажмите **Включить порт**. В клиенте укажите `127.0.0.1` и номер порта. На одном порту работают HTTP и SOCKS5 по TCP.

Порт доступен всем программам на компьютере без пароля. Закрытие вкладки может оставить его включённым. Перед изменением настроек остановите порт. После перезапуска программы все порты групп выключены.

Пустую группу включить нельзя. Если она опустела во время работы, шлюз вернёт HTTP 502 или откажет в соединении SOCKS5. Проверьте свежесть экспорта, активных участников пула и фильтры. При смене коллекции, профиля или его версии остановите порт, проверьте новый состав и снова включите его.

Пустое поле лимита разрешает неограниченный трафик. Ноль запрещает передачу. Суммируются байты в обоих направлениях. При исчерпании лимита шлюз вернёт HTTP 429 или откажет в соединении SOCKS5. Суточный и месячный лимиты обновляются по UTC. Смена периода начинает отсчёт заново. Расход сохраняется при просмотре состояния и штатной остановке. При аварийном завершении последние изменения могут потеряться.
