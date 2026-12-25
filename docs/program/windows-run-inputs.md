# Check a large private list on Windows

Use the [local API import and run workflow](../automation/api.md#check-a-large-local-list).
This feature is in the source tree. The 3.2.0 installers predate it.

## Choose a workspace

- Run the loopback API and job worker under the same Windows account.
- Choose an absolute workspace path on a fixed local drive with persistent
  access control lists (ACLs), such as an NTFS volume. Use ordinary directories
  throughout the path. Network shares, mapped network drives, removable
  drives, junctions and other reparse points cannot be used for staging.
- Let Workbench create the `run-inputs` subdirectory. It gives the current
  account exclusive access to that directory and each new file at creation.
  An existing directory with inherited or additional grants is refused.

## Stage and check

1. Choose a private collection and review your profile targets. Use the same
   scoped API key for preview, commit and submission. Send the UTF-8 text in
   `content` with `stage_for_run` enabled. Keep credentials out of the list.
2. Check the preview counts. Submit the same text and options with the returned
   `preview_digest` and a fresh idempotency key. Only the commit writes a file.
   Save the `local_input_id` from each successful response.
3. Pass the IDs in order as `local_input_ids` to `POST /v1/checks/run`. Paths
   and filenames are never accepted as IDs. Keep the staged files in place for
   future runs and recovery.

## If staging or reading fails

A preview checks the submitted list. A successful preview alone does not
confirm disk access. If Windows cannot create or verify private storage,
commit returns HTTP 503 with `E_STATE_SNAPSHOT_STATIC` and no new input ID.
Check the drive, account and folder permissions. Workbench leaves existing
files and permissions untouched. Use a suitable workspace and preview again.

The worker checks ownership, permissions, file type and link count on the
opened file. It checks the byte length and SHA-256 digest before parsing
the snapshot, including when a resumed collection needs the file again.
Changing the text, making a hard link or broadening access can fail the job.
Review previously committed progress in the job history. To use different
content, stage it again and submit a new run with the new ID.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
