# Compare saved direct checks in Desktop

Open **Results → Local check failures**, select a finished job and choose
**Compare the whole job**. The report reads the local journal. Opening
the comparison and its history sends no traffic to proxies or services.

## Which rows did the direct check cover?

**Whole job** includes every queue position, even when the current filter
shows no failures. **Direct check · Part of the selected job** appears
when a saved direct check can be paired with only part of the queue.
The report counts rows before, inside and after the interval. Times start
at the job's first measurement. The direct check covers service 1.

For example, one job can show an unknown cause overall and HTTP 503 for
service 1 in three of five rows. If one row came before the interval
and another came after it, the 503 finding applies only to the three
inside. An invalid observation inside the interval still counts toward
its size and can leave the cause unresolved.

If the entire job fits, read the whole-job finding. Missing times or
no usable pair can also leave the separate section absent. See the
[direct check timing rules](../vpn/target-health.md#capture-a-control-during-a-long-check).

If the report isolates one path, choose **Check recovery** beside its
original queue number. **Back to comparison** restores the same report,
open sections and focus without rereading the comparison. **Close** leaves
the details. The current job, page and filter stay selected.

## Did connectivity return?

Choose **Compare connectivity across saved jobs** to include earlier
eligible checks. Expand **Connection losses** under **Whole job** for
the timeline of complete jobs. When partial checks contributed, read
**Connectivity in observed intervals** separately. Its headline describes
the selected interval. Its counts and timeline include earlier intervals
even if the selected job had full coverage.

- Each timeline numbers its jobs from oldest to newest. A line can group
  several jobs. Times are offsets from the first measurement in that
  comparison. **Selected check** marks the group containing your job.
- One direct check shared by several rows counts once. Confirming shared
  connection loss requires at least two independent direct checks and
  [consistent device and path failures](../vpn/target-health.md#check-whether-connectivity-returned).
  Rows outside coverage can separate checks or overlap a comparison
  interval. The timeline flags either limitation.
- Repeated failures belong to the same incident until a successful check
  shows recovery. A new failure after recovery counts as a recurrence.
  The reported delay measures time from the first failure to the successful
  observation. The connection may have returned earlier.

For the same saved evidence on the command line, use
`python -m proxy_workbench service-evidence --data ./data --batch` with
your data directory. Compare `control_window` and `control_history`
with the whole-job `diagnosis` and `connectivity`.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
