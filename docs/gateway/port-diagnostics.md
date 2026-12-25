# Check local port assignments

Run `doctor --port-details` with the same data folder and port numbers you plan to use. For example, these two commands check a GUI and an API both configured for port 8765. The second prints JSON.

```sh
proxy-workbench doctor --port-details --data ./data --port 8765 --api-port 8765 --gateway-port 8899
proxy-workbench doctor --port-details --data ./data --port 8765 --api-port 8765 --gateway-port 8899 --json
```

Choose different numbers for the two services, or use `--port 0` for automatic GUI port selection. The defaults are a dynamic GUI port, API port 8765 and gateway port 8899. A zero value requests automatic selection and cannot clash with another zero in the settings.

## Read the evidence

**A matching number does not establish which process owns a socket.** The assignment comparison reads only three files in the selected folder. It never queries another service, lists processes, reads command lines, changes settings or frees ports. The ordinary [doctor port check](../program/doctor.md) separately tests whether IPv4 loopback binding succeeds.

| Evidence | Meaning |
| --- | --- |
| `requested_by` | One or more requested roles share this fixed number. The roles are `gui_port`, `api_port` and `gateway_port`. |
| `conflict` | Multiple requested roles use the number, or a requested role and a saved group use it. A stopped group can still have this setting. Review [Group ports](group-ports.md) before starting both listeners. |
| `gui_marker` | The last recorded GUI port in `gui-address.json` matches. The record can remain after the GUI exits. |
| `gateway_config` | The saved `listen_port` in `api-gateway-config.json` matches. The running gateway may use different settings or a different address. |
| `group_count` for a port | Number of matching entries in `group-ports.json`. A traffic reservation gives no proof that a group is running. |
| `owner_verified` | Always `false`. If binding fails with no configuration match, check your chosen numbers and local permissions. |

The report lists each requested fixed number once. `conflicts` counts those numbers with conflicting assignments. The overall `group_count` counts saved group entries. `duplicate_group_ports` counts distinct numbers used by multiple groups, including numbers outside the request. The report omits unrequested port numbers, file paths, group names, launch identifiers and credentials.

Under `sources`, `ok` means the port fields were readable. A missing file is normal on a fresh installation. An `invalid`, `unsafe`, `unreadable` or `too_large` source supplies no matches. Check that the selected folder contains ordinary files with readable settings. The reader skips linked files and limits the group file to 8 MiB and each other file to 64 KiB.

## Проверка назначений портов

Укажите в `doctor --port-details` ту же папку данных и те же номера портов, которые нужны при запуске. Для JSON добавьте `--json`. В примере выше интерфейс и API используют порт 8765. Укажите разные номера или задайте `--port 0` для автоматического выбора порта интерфейса.

Если `conflict` равен `true`, номер повторяется в параметрах запуска или совпадает с портом сохранённой группы. Проверьте раздел **Ротирующий шлюз → Порты групп**. Сохранённая группа может быть выключена. Поля `gui_marker` и `gateway_config` показывают совпадение с последним сохранённым портом интерфейса и настройкой шлюза. Эти записи могут устареть.

Владелец порта остаётся неизвестным, поэтому `owner_verified` всегда равен `false`. Сравнение настроек не опрашивает службы и не освобождает порты. Если привязка не удалась, проверьте параметры запуска и права доступа. В разделе `sources` проверьте, удалось ли прочитать настройки.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
