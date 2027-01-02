# A day without slowing down

[Русский](day-check.ru.md) · [One hour and one week of local checks](api-soak.md)

People keep the app open for days. The long check shows whether memory, threads, open files, connections, journals and databases grow in that time, and whether answers get slower. All servers are its own, on the same computer. It contacts nothing outside.

**The last whole day on Linux passed on 30 December 2026:** 518,592 checks in 24 hours, and [nothing grew over its limit](https://github.com/DavidVoitenko/proxy-workbench/actions/runs/52604396078). The app needed 100 to 128 MiB of memory. In each part it takes about 15 MiB more in the first hours and then stays level. Threads, open files and connections were the same at the end as at the beginning, and answers were as fast.

![Twelve graphs of 24 hours: memory, threads, files and connections stay level, only the database grows with its history](../assets/day-check.svg)

## What runs for all 24 hours

- The queue of checks and four clients that read its state through the API.
- An open page: 300 results are measured again every minute, and the page reads the state, the events and the table.
- The proxy port: 20 addresses in its list change every minute, new connections open twice a second and eight stay open.
- A VPN session: the network goes away, the computer sleeps and wakes, the server changes. The clock of this part runs faster than the real one.

## How to run it

It starts by itself every Saturday, on Linux and on Windows. To start it at another time, open **Actions → Long local checks → Run workflow** on GitHub and choose `day`. A job there may last six hours at most, so the day has five parts of 288 minutes. Each part gets the databases, journals and lists of the one before, like the app after a restart. For a short trial enter `10` minutes, for example. That checks how the folder is handed over, but not the growth, which needs at least one hour.

On your own computer with macOS, Linux or Windows:

```sh
python packaging/soak_day.py part --home /tmp/pwb-day --minutes 60 --of 1 --out /tmp/part-1.jsonl
python packaging/soak_day.py report /tmp/part-1.jsonl --out /tmp/pwb-day-report
```

## The result

The page of the run shows the table and four graphs: memory, open files, the time of a job and of the page. Its files `soak-day-ubuntu-24.04` and `soak-day-windows-2025` hold all twelve graphs in `day.svg` and every minute in `day.csv`. On Windows memory means what belongs only to the app, because Windows takes pages away from a program that waits. The job fails when any limit is exceeded:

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
