#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""A night of an Android TV or a phone: many times deep sleep, and what the VPN does meanwhile.

    night.py FOLDER SERIAL --cycles 20 --minutes 10 --out REPORT

After each sleep a page has to open through the VPN again. In the dark this counts what costs a battery and a data plan: how often
the threads of the app were woken, the time of the processor, the alarms that wake the device, and every packet that the app sends
past its own tunnel. The image of a television has no root, so there Android itself tells the time of the processor and the alarms, and
nobody can count threads and packets. The numbers of an emulator are no measure of a real battery. They show whether a night costs more than the last
one, and whether the tenth hour costs more than the first.
"""
import argparse
import asyncio
from contextlib import AsyncExitStack
import json
import os
from pathlib import Path
import re
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import soak
from leaktest import APP, require
from life import Phone

#: The most for one hour in the dark.
LIMITS = {"wakeups": 20000, "cpu_ms": 60000, "alarms": 30, "packets": 2000, "bytes": 1 << 20}
#: Seconds after the wake-up until a page opens.
BACK = 40
NAMES = {"wakeups": "wake-ups of threads", "cpu_ms": "processor, ms", "alarms": "alarms that wake", "packets": "packets sent", "bytes": "bytes sent"}


def used(stat):
    """Hundredths of a second in the processor, from /proc/PID/stat. The name in brackets can hold anything."""
    fields = stat.rpartition(")")[2].split()
    return int(fields[11]) + int(fields[12])


def alarms(text, app=APP):
    """How often the alarms of this app have woken the device since the start."""
    found = re.search(r"^\s*u0a\d+:" + re.escape(app) + r"\s.*?(\d+) wakeups", text, re.M)
    return int(found[1]) if found else 0


def battery(text, uid):
    """Milliseconds in the processor that Android has counted for this app since the cable was pulled, from batterystats --checkin."""
    found = re.search(rf"^9,{uid},l,cpu,(\d+),(\d+)", text, re.M)
    return int(found[1]) + int(found[2]) if found else 0


def sent(text):
    """Packets and bytes of the counting rule in the list of iptables."""
    for line in text.splitlines():
        fields = line.split()
        if len(fields) > 3 and fields[0].isdecimal() and "pwb-night" in line:
            return int(fields[0]), int(fields[1])
    return 0, 0


def hourly(before, after, seconds):
    """What an hour of this sleep would cost. A thread that has ended takes its count along, so nothing is less than zero."""
    return {name: round(max(0, after[name] - before[name]) * 3600 / seconds) for name in LIMITS if name in before and name in after}


def judge(rows, limits=None):
    """What is wrong with a night, in words. Nothing is wrong with an empty list."""
    limits, wrong = limits or LIMITS, []
    if not rows:
        return ["no sleep was measured"]
    for row in rows:
        if row["back"] > BACK:
            wrong.append(f"sleep {row['cycle']}: a page opened only after {row['back']:.0f} s")
        if row["restarted"]:
            wrong.append(f"sleep {row['cycle']}: Android has started the app or its core anew")
    for name, limit in limits.items():
        if name not in rows[0]:
            continue
        middle = statistics.median(row[name] for row in rows)
        if middle > limit:
            wrong.append(f"{NAMES[name]}: {middle:.0f} in an hour of sleep, more than {limit}")
        third = len(rows) // 3
        if third >= 2:
            first, last = (statistics.median(row[name] for row in part) for part in (rows[:third], rows[-third:]))
            if last > 2 * first + limit / 10:
                wrong.append(f"{NAMES[name]} grow: {first:.0f} in the first hours, {last:.0f} in the last ones")
    return wrong


def table(rows, title, wrong):
    names = [name for name in NAMES if rows and name in rows[0]]
    lines = [f"### {title}", "", "| Sleep | Minutes | Page after, s | " + " | ".join([*(NAMES[name] for name in names), "Memory, MB |"]),
             "| ---: " * (4 + len(names)) + "|"]
    for row in rows:
        lines.append(f"| {row['cycle']} | {row['seconds'] / 60:g} | {row['back']:.1f} | " + " | ".join([*(f"{row[name]:,}" for name in names), f"{row['memory'] / 1024:.0f} |"]))
    lines += ["", "The numbers in the middle are for one hour of sleep.", "", *(f"- {line}" for line in wrong or ["Nothing is wrong."]), ""]
    return "\n".join(lines)


class Night(Phone):
    async def core(self, parent):
        rows = [row.split() for row in (await self.shell("ps", "-A", "-o", "PID,PPID,NAME")).splitlines()]
        found = [row[0] for row in rows if len(row) == 3 and row[1] == parent and row[2].split("/")[-1] == "libowned.so"]
        require(len(found) == 1, f"Expected one core, found {len(found)}")
        return found[0]

    async def reading(self):
        parent = await self.pid()
        both = parent, await self.core(parent)
        woken = alarms(await self.shell(f"dumpsys alarm | grep -F ':{APP}' | head -20"))
        if not self.rooted:
            return {"pids": both, "alarms": woken, "cpu_ms": battery(await self.shell(f"dumpsys batterystats --checkin {APP} | grep ',l,cpu,'"), self.uid)}
        count = {"wakeups": 0, "cpu_ms": 0, "pids": both, "alarms": woken}
        for pid in both:
            text = await self.shell(*self.privileged, "sh", "-c",
                                    f"'cat /proc/{pid}/stat; cat /proc/{pid}/task/*/status | grep ^voluntary_ctxt'")
            stat, _, switches = text.partition("\n")
            count["cpu_ms"] += used(stat) * 10
            count["wakeups"] += sum(int(line.split()[1]) for line in switches.splitlines() if line.startswith("voluntary"))
        rules = await self.shell(*self.privileged, "iptables", "-w", "3", "-nvx", "-L", "OUTPUT")
        count["packets"], count["bytes"] = sent(rules)
        return count

    async def memory(self):
        found = soak.parse_meminfo(await self.shell(f"dumpsys meminfo {APP} | head -80"))
        return found["total_pss_kb"]

    async def sleep(self, cycle, seconds):
        counts = []

        async def count():
            counts.append(await self.reading())

        began = time.monotonic()
        await self.dark(seconds, count)
        back = time.monotonic() - began - seconds
        before, after = counts
        row = {"cycle": cycle, "seconds": seconds, "back": round(self.answered, 1), "restarted": before["pids"] != after["pids"],
               "memory": await self.memory(), "whole": round(back, 1), **hourly(before, after, seconds)}
        print("NIGHT", json.dumps(row), flush=True)
        return row

    async def night(self, folder, cycles, seconds, out):
        await self.look()
        rows, wrong = [], ["the night did not begin"]
        out.mkdir(parents=True, exist_ok=True)
        try:
            async with AsyncExitStack() as cleanup:
                await self.install(folder, cleanup)
                async with AsyncExitStack() as lab:
                    await self.lab(lab)
                    # Counts and lets everything pass: what the app itself sends to the network, and not into its tunnel.
                    if self.rooted:
                        await self.route(lab, "filter", "!", "-o", "tun+", "-m", "owner", "--uid-owner", str(self.uid),
                                         "-m", "comment", "--comment", "pwb-night")
                    await self.first()
                    for cycle in range(1, cycles + 1):
                        rows.append(await self.sleep(cycle, seconds))
            wrong = judge(rows)
        except (RuntimeError, OSError) as broken:
            wrong = judge(rows) if rows else []
            wrong.append(f"{self.step}: {broken}")
        finally:
            text = table(rows, f"{'Android TV' if self.tv else 'Phone'}, {cycles} times {seconds / 60:g} minutes of sleep", wrong)
            (out / "night.md").write_text(text, encoding="utf-8")
            (out / "night.json").write_text(json.dumps({"rows": rows, "wrong": wrong}, indent=1), encoding="utf-8")
            if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
                with open(summary, "a", encoding="utf-8") as page:
                    page.write(text)
            print(text, flush=True)
        return int(bool(wrong))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("serial")
    parser.add_argument("--cycles", type=int, default=20)
    parser.add_argument("--minutes", type=float, default=10)
    parser.add_argument("--out", type=Path, default=Path("night"))
    options = parser.parse_args()
    sys.exit(asyncio.run(Night(options.serial).night(options.folder, options.cycles, options.minutes * 60, options.out)))


if __name__ == "__main__":
    main()
