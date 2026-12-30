# A day without slowing down

[Русский](day-check.ru.md) · [One hour and one week of local checks](api-soak.md)

People keep the app open for days. The long check shows whether memory, threads, open files, connections, journals and databases grow in that time, and whether answers get slower. All servers are its own, on the same computer. It contacts nothing outside.

## What runs for all 24 hours

- The queue of checks and four clients that read its state through the API.
- An open page: 300 results are measured again every minute, and the page reads the state, the events and the table.
- The proxy port: 20 addresses in its list change every minute, new connections open twice a second and eight stay open.
- A VPN session: the network goes away, the computer sleeps and wakes, the server changes. The clock of this part runs faster than the real one.

## How to run it

On GitHub open **Actions → Long local checks → Run workflow** and choose `day`. A job there may last six hours at most, so the day has five parts of 288 minutes. Each part gets the databases, journals and lists of the one before, like the app after a restart. For a short trial enter `10` minutes, for example. That checks how the folder is handed over, but not the growth, which needs at least one hour.

On your own computer with macOS or Linux:

```sh
python packaging/soak_day.py part --home /tmp/pwb-day --minutes 60 --of 1 --out /tmp/part-1.jsonl
python packaging/soak_day.py report /tmp/part-1.jsonl --out /tmp/pwb-day-report
```

## The result

The `soak-day` report has the graph `day.svg`, the table `day.md` and all measurements by the minute in `day.csv`. The job fails when any limit is exceeded:

| Measured | Limit |
| --- | --- |
| Memory | +16 MiB inside a part, or between the first part and the last |
| Threads | +3 |
| Open files, connections | +5 |
| Child processes | +1 |
| Journal of the app and event log of the page | 2.5 MiB at any moment |
| Database changes that are not merged yet | 40 MiB |
| Space for one check in the database | 4,000 bytes |
| Time of a job, an API answer, the page, the port and a network change | fails when it has doubled and is at least 20 ms longer |
| Failed connections through the port | 2% |

Inside a part the medians of the second and the last 48 minutes are compared. Growth counts when at least three of the four steps between them show it. A single spike does not count. The history of checks is kept, so the database grows with it. Only the space for one check has a limit. [How to remove old history](retention-year.md).

## What has been fixed

- The proxy port remembered the counters of every address until the app was closed. Now it keeps at most 4,096 records for addresses that have left the list.
- An open page remembered every measurement. Now it keeps only those that can still arrive twice.
- After its first 512 KiB the event log of the page was written again in full with every new record. Now that happens about once in fifteen hundred records.
- After a restart the page could show old measurements as new ones. Now it goes on from the last one.

[The break in the connection during an update](../program/auto-update.md#without-a-break) is measured by the same workflow, option `update`.
