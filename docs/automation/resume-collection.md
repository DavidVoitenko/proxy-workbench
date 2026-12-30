# Resume a CLI collection and check

After an interruption, repeat the same `run` command with the same data directory and options. If you used `--stop-file`, remove the stop signal first. This also works with `run --check-as-collected`. The paths of the progress and stop files may change.

The collector skips remote lists that were fully processed and committed. In `sources-report.json`, a skipped list has `"resumed": true` and zero attempts. Failed, incomplete or truncated reads remain eligible for another attempt under the usual source limits and backoff. Changing a list URL, mirror, parser or local exclusion rules invalidates the corresponding match. For regular local inputs, Workbench verifies the full SHA-256 and the
admission settings before reusing a completed file. The file is read to
verify its contents but its rows are not parsed, inserted or charged a
second time. The checkpoint stores the file position in the input list,
the charged length and a fingerprint. After 3.2.0, both forms of `run`
can also resume inside an incomplete regular TXT file. The CLI hashes the
committed prefix again, checks the admission rules and continues on the
next complete line. A new suffix is read normally. `resumed_bytes` and
`resumed_rows` in `sources-report.json` describe what was reused. The
current invocation's counters cover the remainder. The original candidate
limit still applies to the whole file, including the saved rows.
A changed prefix, changed rules, a non-seekable stream or an older
checkpoint without a fingerprint requires normal processing. Previously spent bytes remain charged. These local
entries do not inflate the remote source reuse counter.

The current CLI identifies a new run independently of the installation
path of the built-in source catalog. On the same computer, an updated
Mac app and an updated Python installation can continue the same
interrupted command against the same stopped data folder. Use the same
input paths, order, options, collection, profile and budgets. Run only one
process at a time. Paths you explicitly supplied remain part of the key.

Use `--sources FILE` to read that file as a flat URL list, including
when FILE is the built-in `sources.json` or a symlink to it. Omit the
option to use your saved catalog selection and pauses. Older installations
treated an explicit reference to the built-in list as a catalog selection.
Resume such a job on the original installation without `--sources`;
a new explicit flat-file command starts a separate job.

Older checkpoints are recognized by their original command fingerprint
when the installation path is unchanged. For a checkpoint created before
this update, resume at that installation before moving it. The CLI cannot
safely identify an old run from a different, unknown installation path.

Each check batch keeps its original queue. When collection and checking overlap, a list may finish while another batch is being checked. On restart, the CLI continues the saved queues and then checks newly committed members in a separate batch. Finished checks keep their journal entries even with `--recheck`.

With `run --check-as-collected`, the first local file can satisfy `--want` or use the remaining check budget while the CLI is still reading another local file. The CLI finishes importing local input within the collection limits and skips remote downloads that have yet to start. New matching members saved after the last check batch appear in `pending`. Use `scan` on the same collection to check them without downloading lists.

Collection and check limits remain separate. Each restart subtracts recorded spending from the original limits. An interrupted request still counts, including the bytes already read. The source report describes the current invocation and its remaining allowance. If a later check batch stops, the diagnostic summary includes the earlier finished batches.

During overlapping collection and checking, a commit by either stage also saves the other stage’s active counters. Abrupt process termination can still lose costs since the last checkpoint. A normal stop saves the latest counters.

If a list has already returned HTTP 429 or HTTP 502, 503 or 504 with an active `Retry-After`, stopping while the response closes preserves the source cooldown. Repeating `run` during that interval skips the source without spending another request. A rate-limited response never marks the list as successfully collected.

If a refusal reached the local observation history but saving the source state failed, the next collection uses the saved refusal to restore the wait. This also applies after restarting Workbench. A failed write that left no observation on disk cannot be recovered this way.

If the CLI reports `E_DATA_WRITE` while saving collection progress, check database access and repeat the same command. A rolled-back batch leaves its lists eligible for retry and its membership slots available. Requests and bytes already spent still count toward the limits.

Once the run finishes, even when it reaches its goal or limit, the next invocation starts a new collection. Unchanged lists can still use the usual HTTP cache validation. A separate `collect` command always starts a new collection.

The recovery journal uses the existing SQLite job tables. It stores fingerprints of the command and source plans, job IDs and counters. It does not store raw command lines, source URLs, list contents or passwords.

## API and desktop jobs

A paused, interrupted or recovered collection job, and the collection phase of a `run` job, follow the same rules after `resume`. Lists that were fully processed and committed in that job are not requested again, however many times the job stops and resumes. Lists that were being read at the moment of a stop are requested again, and every such attempt counts toward the job's limits.

A restart can happen after the last list was committed but before the job finished or its check queue was sealed. If a limit was used up exactly at that point, the resumed job does not report `E_LIMIT_BUDGET`, because nothing was refused. The result matches an uninterrupted job. If the source selection, a list's URL, mirror or parser, or the local exclusion rules changed in the meantime, the affected list counts as unread. The job then reports the budget stop as usual.

A resume check compares the current selection without saving settings or
migrating a legacy settings file. When all current sources are complete,
the collector can produce the individual resume records without creating
an HTTP client. The optional API field `sources_reused` counts these
records. It does not disclose identifiers or source URLs. The on-disk
checkpoint keeps the original list of fingerprints for compatibility.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
