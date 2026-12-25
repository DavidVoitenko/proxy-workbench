# Eco mode for desktop checks

On **Scan**, enable **Eco mode** before starting a check. It starts off. The choice applies to new checks in the current desktop session, including Quick start, resume and recheck. Turning it off restores the usual limits for the next launch. Quitting the application resets the switch. Closing a browser tab can leave the application running.

The suggested ceiling is a starting point for this computer. The app reads CPU availability, the current open-file limit where supported and the scheduler’s power signal. It checks again at launch.

- Allow up to four parallel checks per available logical CPU, capped at 32. If CPU information is unavailable, assume one CPU.
- Where the OS reports a finite open-file limit, use the checker’s existing descriptor allowance. Reserve 128 descriptors for other work and another 32 for headroom, then allow one check per three remaining descriptors.
- On confirmed battery power, halve the suggested ceiling. An unknown power source adds no battery restriction.
- Use the smaller of this ceiling and half the configured worker limit, rounded down, with a minimum of one. The engine may reduce concurrency further.

Eco mode also caps request starts per second and parallel TCP pre-checks at the resulting number of workers. A lower configured limit wins. Zero request rate normally means unlimited, so eco mode supplies a finite rate. Zero TCP pre-checks stays off. Pre-checks can be reduced further to fit the remaining file allowance.

For example, with four available CPUs, ample file capacity and a setting of 128 workers, eco mode allows up to 16 parallel checks on mains power or eight on battery. The form still shows 128. While the job runs, the panel shows its launch limits.

## Schedules

For [private schedules](../proxies/personal-schedule.md), a due run on confirmed battery power waits up to one minute before checking power again. The profile, credentials and selected accounts are validated again before a run. Skipped intervals never create a burst of checks. Eco mode reduces the usual eight workers and ten request starts per second to at most four of each. The device recommendation can lower both further. A tighter per-provider limit still applies. Manual private checks keep their usual limits.

While the switch is on, the application also holds back new calendar firings of existing schedules on confirmed battery power. This applies to the schedule runtime that this application’s job runner and wake handler use for the same data folder.

- **Battery.** A firing due on battery is skipped and reported as `paused_battery` with `eco: true`. Nothing is written: the schedule is not paused, and its next run, counters, settings and the owner’s pause stay unchanged. No notification is sent. An unknown power source restricts nothing.
- **Catch-up.** The first tick without the restriction merges every missed occurrence into one run (`coalesced_no_catchup`, with the merged count in `missed`). This happens when power returns, when eco mode is turned off or when the next tick runs without the eco restriction. Schedules with `catch_up` do not replay their backlog while eco mode is on. Older queued requests are merged too.
- **Sleep.** A run after a reported wake is also a single merged run (`coalesced_after_sleep`). On battery, it waits as described above.
- **Owner policies.** Eco mode only tightens a policy. A schedule’s own `on_battery: pause` keeps its stored pause and notification, and turning eco mode off does not lift it. `pause_below_percent` acts as `pause` while eco mode is on. Metered rules are not changed.
- **Check limits.** When queuing an automatic check or recheck, Workbench halves the schedule’s concurrency limit (128 by default), rounds down to at least one worker and applies the device ceiling. Request starts per second are capped at that worker count. A pending request also respects a tighter concurrency limit set since the request was made. The calendar retains the owner's settings. A queued job keeps its launch limits even if the switch changes.
- **Manual runs.** **Run now** follows the schedule’s own policy and limits. Eco mode does not block it. A job already queued is not cancelled by eco mode.

`GET /api/schedules` reports `eco` for the current session. Headless runners and CLI commands never set it.

**Scope.** The switch does not interrupt a running process or change a watch loop already in progress. It does not change sources, operating system settings, manual CLI runs, API jobs, headless schedule runners or gateway traffic. The new schedule worker limits apply only to checks and rechecks. Lower limits may extend a check. There is no guaranteed battery saving.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
