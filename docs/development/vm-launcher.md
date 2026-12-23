# Interactive input to the isolated Linux lab

The [ordinary launcher](vm-lab.md) retains its output-only console.
For a guest built with the interactive service lab, append
`--interactive` as the last option. Build the launcher as an ordinary
Apple Silicon user with a new output path.

```sh
sh packaging/vm_lab/build.sh "$lab/IsolatedLinux"
"$lab/IsolatedLinux" --help
```

Pass absolute paths to previously verified local ARM64 kernel and gzip
initramfs files. Keep them unchanged during the run. The same VM configuration
is used in both modes. It has no network interface, storage device, shared
directory, host socket, graphics or additional boot arguments.

## Controller contract

A trusted controller starts the launcher with a private anonymous pipe for
standard input. For example, after checking the launcher and guest hashes,
a Python controller can construct the process with

```python
proc = subprocess.Popen(
    [launcher, "--kernel", kernel, "--initramfs", initramfs,
     "--timeout", "180", "--interactive"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
)
```

Drain both outputs while the process runs. Treat stdout as untrusted guest
console output and stderr as launcher diagnostics. Wait for the expected
guest readiness record and validate its run identifier before sending any
command. The controller must keep its write endpoint private. Darwin may
report group bits for a Python pipe. The launcher checks its owner, anonymous
FIFO type, zero link count and read-only access. Files, terminal input and
named FIFOs are unsupported.

Send one of `b"START\n"`, `b"STATUS\n"`, `b"APPLY\n"` or `b"STOP\n"`
and flush after each command. Await the corresponding guest response
before proceeding. The guest checks the operation order. The launcher
accepts only exact ASCII lines, including a single LF terminator. It writes
fixed command bytes to a separate pipe connected to `hvc0`. It never forwards
free-form input, paths, command arguments, a partial line, CRLF or raw stdin.

## Shutdown

An explicit `STOP` ends input. Later bytes are ignored. The launcher allows
up to ten seconds for guest shutdown. Unexpected EOF, malformed input or
a pipe error also ends input and requests one best-effort `STOP`. The
launcher signals this failure with exit code 65. A startup or guest error
can also return 1. An interactive timeout or interruption requests the same
graceful shutdown and retains code 124 or 128 plus the signal number.
If the grace period expires, the launcher requests a forced VM stop and
bounds the remaining wait to five more seconds. An explicit stop that
requires forced termination returns 124.

Continue reading until process exit. Require the expected guest completion
record as well as a clean launcher exit. A successful write to the pipe alone
does not confirm that an operation ran.

`python -m unittest tests.project.test_vm_launcher139` checks the channel in isolation
on Apple Silicon by compiling the Swift input handler and reading its pipe
from a test harness. It never boots a VM.
