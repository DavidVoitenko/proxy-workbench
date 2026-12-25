# Export local group ports for Chrome and Firefox

Save the [group ports](group-ports.md) you want to use in Workbench. You can
prepare their browser file while the ports are stopped. Exporting makes no
connections, opens no ports and leaves browser and system settings unchanged.

## Optional exit measurement in the desktop app

In **Group ports**, open the browser export dialog and select the groups.
The option to include exit IPs starts off. If you enable it, the file can
disclose a public address and the time it was observed. Workbench checks the
running ports against the current local publication. It makes no new probe.

A group gets an address only if every eligible member has the same fresh,
confirmed exit in the saved echo measurements. Temporarily busy members
count too. The timestamp `measured_at` is the latest such observation in UTC.
A stopped or unavailable port, mixed exits, expired evidence, a leaked client
address or an unverifiable publication leaves the address unknown. If you
stop or restart the port with the dialog open, reopen it to review the selection.

The file records a past observation. A later request can take a different
route. The CLI has no access to the live listener and always omits the address.

## Review and save from the CLI

1. Find each group's 16-character ID in the local output of
   `proxy-workbench group-plan export --data DATA`. That output includes
   original group labels and filters. Keep it private.
2. Replace `DATA` and the example IDs below. Use one `--id` per group, up to 200.
   Review the country filters and ports in `document`. Preview writes no files.

   ```sh
   proxy-workbench browser-groups preview --data DATA --id 0123456789abcdef --id fedcba9876543210
   ```

3. Replace `DIGEST` with the full `confirm` value from the preview and give a new
   local filename. Use the same data folder and IDs in the same order.

   ```sh
   proxy-workbench browser-groups export --data DATA --id 0123456789abcdef --id fedcba9876543210 --confirm DIGEST --out browser-groups.json
   ```

4. Import **browser-groups.json** in the [browser extension](../automation/browser-extension.md).
   Start the chosen port in Workbench and verify its number before enabling it
   in the extension. Disable the extension's proxy before stopping the port.
   Another program could later use the same local port. After edits, export
   and import a fresh copy.

The CLI reports the number of groups and SHA-256 of the completed file. It
creates a private file (mode `0600` on POSIX) in an existing folder. It refuses
symlinks and existing files. On `confirmation_required`, preview the selection
again. Changes to group settings invalidate approval, traffic counters alone
do not. On `invalid_config`, check the data folder and saved groups. A damaged
or ambiguous configuration prevents the whole export.

## What the extension receives

The UTF-8 JSON file uses schema `proxy-workbench-browser-groups/1`. Each entry
contains the saved ID, an alias such as `Local 8901`, the country filter (empty
when unset), `127.0.0.1`, the saved port, `scheme: "http"` and, by default, `exit_ip: null`.
The local port accepts HTTP regardless of the group's upstream protocol filter.
Names, tags, pools, upstream addresses, selected members, target rules, counters,
credentials and approval data stay out of the file.

The country filters **proxy endpoints**. A rotating group can use different
exits on different requests. The saved settings cannot confirm an exit IP for
this port, so the extension shows **Unknown**. Export never queries an IP service.

## Экспорт для браузера

В окне экспорта портов групп можно отдельно включить передачу IP выхода.
По умолчанию она выключена. Если у всех подходящих адресов работающей
группы один подтверждённый публичный выход, в файл попадут этот IP и время
последнего измерения в UTC. Это сохранённый результат. Для следующего
запроса выход может измениться. При расхождениях, недостоверных данных
или остановленном порте расширение покажет «Неизвестно». После перезапуска
порта откройте окно выбора заново.

Командная строка всегда оставляет IP выхода неизвестным.
Найдите ID нужных групп командой `proxy-workbench group-plan export --data DATA`.
Выполните `preview` из примера выше с одним `--id` на каждую группу. Проверьте
порты и страны в поле `document`. Подставьте значение `confirm` вместо `DIGEST`
в команде `export`. Укажите новое имя файла. При изменении настроек повторите
предпросмотр. Экспорт не включает порты и не меняет настройки браузера.

Импортируйте готовый JSON в расширение. Перед подключением запустите порт
в Workbench и сверьте номер. Перед остановкой порта отключите прокси
в расширении. После изменения группы обновите файл и импортируйте его заново.

В файл попадают ID и псевдонимы выбранных групп, фильтры стран и локальные
HTTP-порты. Страна относится к адресу прокси. IP выхода у ротирующей группы
может меняться, поэтому без подтверждённого измерения он остаётся неизвестным.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
