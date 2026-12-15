# Eco mode for desktop checks

On **Scan**, enable **Eco mode** before starting a check. It starts off. The choice applies to new checks in the current desktop session, including Quick start, resume and recheck. Turning it off restores the usual limits for the next launch. Quitting the application resets the switch. Closing a browser tab can leave the application running.

The suggested ceiling is a starting point for this computer. The app reads CPU availability, the current open-file limit where supported and the scheduler’s power signal. It checks again at launch.

- Allow up to four parallel checks per available logical CPU, capped at 32. If CPU information is unavailable, assume one CPU.
- Where the OS reports a finite open-file limit, use the checker’s existing descriptor allowance. Reserve 128 descriptors for other work and another 32 for headroom, then allow one check per three remaining descriptors.
- On confirmed battery power, halve the suggested ceiling. An unknown power source adds no battery restriction.
- Use the smaller of this ceiling and half the configured worker limit, rounded down, with a minimum of one. The engine may reduce concurrency further.

Eco mode also caps request starts per second and parallel TCP pre-checks at the resulting number of workers. A lower configured limit wins. Zero request rate normally means unlimited, so eco mode supplies a finite rate. Zero TCP pre-checks stays off. Pre-checks can be reduced further to fit the remaining file allowance.

For example, with four available CPUs, ample file capacity and a setting of 128 workers, eco mode allows up to 16 parallel checks on mains power or eight on battery. The form still shows 128. While the job runs, the panel shows its launch limits.

**Scope.** The switch does not interrupt a running process or change a watch loop already in progress. It does not change sources, operating system settings, manual CLI runs, API jobs, schedules or gateway traffic. Existing scheduler power and sleep policies operate separately. Lower limits may extend a check. There is no guaranteed battery saving.
