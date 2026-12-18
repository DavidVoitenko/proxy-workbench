# CSV for local HTTP clients

In Desktop, open **Rotating Gateway → Group ports → Export local ports as CSV**. Use this file in an authorized HTTP client on the same device. The client must support importing separate host and port fields.

1. Select up to 200 [saved group ports](group-ports.md). You can prepare a file while they are stopped.
2. Set **Column 1** through **Column 5** in the order your client expects. Include `host` and `port` once each. Put **Omit** only at the end. The default order is `host,port,scheme`.
3. Choose comma, semicolon, vertical bar or tab. Clear **Include column names** if the first line should be data. Check the first row in the preview.
4. Choose **Save CSV**. Import `workbench-group-ports.csv` as UTF-8 with the same delimiter and header setting. Lines end in CRLF.
5. Before connecting, start the chosen ports in Workbench and verify that the numbers still match. Stop using them in the client before stopping the ports. Another program could bind the same port later.

For example, with all five columns, semicolons and a header, the first two lines might be

```csv
port;host;scheme;name;country
8901;127.0.0.1;http;Local 8901;DE
```

The scheme describes the local HTTP listener. The upstream protocol filter can differ. The alias `Local 8901` comes from the port number. The country is the saved endpoint filter. If a selected group has no country filter, the dialog lists its port. Omit `country` or deselect those groups. No rows are silently dropped. If settings changed, refresh and review the selection again.

Export uses the same local selection check as the [extension JSON](browser-groups.md). It starts no ports, runs no checks and changes no client settings. Group IDs, original names, tags, upstream addresses, exit IPs, logins and passwords stay out of the file. [Personal export templates](export-templates.md) are separate.

## CSV для локальных HTTP-клиентов

В **Ротирующем шлюзе → Порты групп** нажмите **Экспорт локальных портов в CSV**. Файл предназначен для вашего HTTP-клиента на том же устройстве.

1. Выберите от 1 до 200 сохранённых портов. Порты можно оставить выключенными до подключения.
2. Расположите столбцы в порядке импорта. Обязательны `host` и `port`, каждый по одному разу. Оставьте «Пропустить» только в конце. По умолчанию выбраны `host,port,scheme`.
3. Выберите запятую, точку с запятой, вертикальную черту или табуляцию. При необходимости отключите названия столбцов. Сверьте первую строку и нажмите **Сохранить CSV**.
4. Импортируйте `workbench-group-ports.csv` в кодировке UTF-8 с теми же настройками заголовка и разделителя. Перед подключением запустите порты и проверьте номера. Перед остановкой отключите клиент от этих портов.

В `name` попадёт псевдоним порта, в `scheme` — `http`, в `country` — фильтр страны адреса прокси. Если фильтра нет, снимите отметки с указанных портов или уберите столбец `country`. При изменении настроек обновите список и повторите выбор. Выгрузка не пропускает строки и не включает исходные названия, идентификаторы групп, адреса внешних прокси, IP выхода, логины и пароли.
