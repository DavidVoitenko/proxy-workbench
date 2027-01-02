# Preview and manage a check schedule

In an installed copy write `proxy-workbench` instead of `python -m proxy_workbench`. A preview uses the current time and an empty schedule in memory. It works with no workspace, does not read a schedule with the same name and creates no files, jobs or run history.

```sh
python -m proxy_workbench schedule preview --interval 60 --timezone Europe/Berlin --window 09:00-18:00 --limit 3
```

If you preview at 08:17 local time on an ordinary day, the first three times are 09:17, 10:17 and 11:17. The window filters the interval. Opening at 09:00 does not automatically trigger a check.

## Save and inspect

```sh
python -m proxy_workbench schedule add --name workday --interval 60 --timezone Europe/Berlin --window 09:00-18:00
python -m proxy_workbench schedule list
python -m proxy_workbench schedule next --name workday --json
python -m proxy_workbench schedule disable --name workday
python -m proxy_workbench schedule enable --name workday
python -m proxy_workbench schedule remove --name workday
```

Use the same `--data PATH` on each command if you use a custom workspace. The first interval starts when you add a new schedule. Reusing a name updates its settings and retains its runtime history, including an existing pause. Use `next` to inspect the stored schedule. The scheduler must be running for actual checks to start.

## Options for add and preview

| Option | Meaning |
| --- | --- |
| `--name ID` | Required for `add`. Optional label for a new draft in `preview`. |
| `--interval MIN` | Minutes between checks, greater than 0 and at most 1440. Defaults to 60. |
| `--timezone ZONE` | IANA time zone used for the window and displayed dates. Defaults to UTC. |
| `--window HH:MM-HH:MM` | Include the start and exclude the end. Use `22:00-06:00` for overnight checks. Omit to allow any time. Equal endpoints, `24:00` and `01:75` are invalid. |
| `--budget-requests N`, `--budget-bytes N` | Daily limits. Each omitted limit is unlimited. Zero prevents work. The CLI uses a daily reset at 00:00 UTC. |
| `--limit N` | Preview only. Request 1 to 100 times. Omitting the option or using 0 requests five. |

## Read the plan

Local times include the UTC offset for each instant. For example, `2026-10-25T02:30:00+02:00` and `2026-10-25T02:30:00+01:00` are an hour apart in Berlin. The scheduler skips a window entirely inside a missing spring hour.

With `--json`, `next_at` holds Unix seconds and `next_local` holds the corresponding ISO 8601 date in `timezone`. For a saved interval with no prior activation or run, `assumed_activation_at` marks an estimate based on activation now. Preview also returns `preview: true` and a `runs` list containing `at` and `local` for each planned time. The plan assumes the scheduler keeps running, power conditions stay unchanged and earlier checks leave enough budget.

A closed window or quiet hours can delay the next check. A disabled schedule, indefinite pause, exhausted budget or lack of a matching time can leave both next fields `null`. Read `reason` for the scheduler decision. When available, `budget_reset_at` is the reset time in Unix seconds. Check `next` again after the reset. Invalid scheduling fields such as an unknown zone return exit status 2 and `E_VALIDATION_FIELD`.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
