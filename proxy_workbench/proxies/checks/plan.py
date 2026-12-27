"""Size the scan, spread candidates across hosts and estimate request and memory budgets."""
from __future__ import annotations

import os

from .pipeline import AdaptiveConcurrency


#: What one in-flight measurement really holds open: the socket, the TLS session
#: and the connection a redirect chain may still open.
FDS_PER_REQUEST = 3

#: Descriptors the process keeps for everything that is not a probe: the
#: database, the report file, the standard streams, the loop's own fd.
RESERVED_FDS = 128

#: The RAM one in-flight measurement may hold, and the ceiling over all of them.
#: The share follows the body's own cap, so a profile that allows a bigger
#: response reserves a bigger share instead of the ceiling being exceeded in
#: silence.
DEFAULT_RAM_PER_INFLIGHT = 256 * 1024
DEFAULT_MAX_RAM_BYTES = 64 * 1024 * 1024
#: Upper bound of the reserved body memory of one scan, whatever --workers says.
MAX_SCAN_RAM_BYTES = 1024 * 1024 * 1024


def scan_ram_budget(workers, ram_per_inflight, *, available_bytes=None):
    """Reserve up to a quarter of available memory for response bodies.

    Leave room for decoding, TLS, SQLite and other processes. Always permit
    one measurement, even when its configured maximum exceeds that share.
    """
    from .engine import DEFAULT_MAX_RAM_BYTES, MAX_SCAN_RAM_BYTES

    wanted = max(DEFAULT_MAX_RAM_BYTES, ram_per_inflight * max(1, int(workers)))
    ceiling = MAX_SCAN_RAM_BYTES
    if available_bytes is not None:
        ceiling = min(ceiling, available_bytes // 4)
    return min(wanted, max(ceiling, ram_per_inflight))


def _check_workers(workers, pending, targets, max_per_host, min_host_interval_s):
    """Keep enough capacity for independent targets of a single endpoint."""
    width = 1 if min_host_interval_s else max(1, min(max_per_host, len(targets)))
    return max(1, min(workers, pending * width))


def _requests_per_item(config, pending, maximum, *, judge=False):
    """Estimate the requests for one complete check only when the cap can bind."""
    if maximum is None or pending < 2:
        return 1
    rounds = int(config.get('attempts') or 1) + int(bool(config.get('confirm_passed')))
    cost = rounds * len(config.get('targets') or ())
    cost += int(bool(config.get('speedtest'))) + int(judge)
    for spec in config.get('capabilities') or ():
        if isinstance(spec, dict):
            cost += 2 if spec.get('kind') == 'media' else 1
    return cost if 1 < cost <= maximum < cost * pending else 1


def _check_budgets(config, workers, *, source_bytes, max_requests, max_bytes, deadline_s,
                   max_stored_results=4096, connects=0):
    """Direct tests and database scans share one set of resource limits.

    ``connects`` is how many quick TCP connects may run beside the checks. They
    get what the descriptor limit leaves once every check has its own share.
    """
    from .engine import DEFAULT_RAM_PER_INFLIGHT, FDS_PER_REQUEST, open_fd_budget, scan_ram_budget
    from . import pipeline as chain
    from proxy_workbench.base.memory_limits import available_memory_bytes
    workers = max(1, int(workers))
    ram = max(int(config.get('max_bytes') or 0), DEFAULT_RAM_PER_INFLIGHT)
    available = available_memory_bytes() if workers > 1 else None
    budget = scan_ram_budget(workers, ram, available_bytes=available)
    slots = min(workers, budget // ram)
    fds = open_fd_budget(slots - (-connects // FDS_PER_REQUEST))
    # A small descriptor budget (including the Windows fallback) must still let
    # pending connects run beside full checks. Keep at least half for the latter.
    full = min(slots * FDS_PER_REQUEST, max(FDS_PER_REQUEST, fds - fds // 2))
    connects = max(0, min(connects, fds - full))
    fds -= connects
    return chain.Budgets(
        max_inflight=workers, max_open_fds=fds, cheap_inflight=connects,
        fds_per_request=FDS_PER_REQUEST, max_ram_bytes=budget,
        ram_per_inflight_bytes=ram, max_queue_items=max(2 * min(slots, fds // FDS_PER_REQUEST), 64),
        max_results_pending=64, max_stored_results=max_stored_results, max_source_bytes=source_bytes,
        max_requests=max_requests, max_bytes=max_bytes, deadline_s=deadline_s)


def _raise_open_fds(requested):
    """Ask the kernel for the descriptors ``requested`` probes need and report
    what the process really has."""
    from .engine import FDS_PER_REQUEST, RESERVED_FDS

    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        desired = requested * FDS_PER_REQUEST + RESERVED_FDS
        if soft < desired:
            try:
                resource.setrlimit(resource.RLIMIT_NOFILE,
                                   (min(desired, hard) if hard != resource.RLIM_INFINITY else desired, hard))
                soft, _ = resource.getrlimit(resource.RLIMIT_NOFILE)
            except (OSError, ValueError):
                pass
        return soft
    except (ImportError, OSError, ValueError):
        return 256


def open_fd_budget(requested):
    """The descriptors this run may spend on probes.

    What the kernel grants, not what the user typed: a worker count nobody can
    open the sockets for is a number the run only discovers at EMFILE.  The
    chain derives its worker count from this (F12, resources not workers).
    """
    from .engine import FDS_PER_REQUEST, RESERVED_FDS, _raise_open_fds

    return max(FDS_PER_REQUEST * 4, _raise_open_fds(requested) - RESERVED_FDS)


def fit_workers(requested):
    """How many full checks this process can really run at once.

    The same descriptor arithmetic the chain derives its own worker count from
    (``open_fd_budget``), so the pre-check sizing and the run agree.
    """
    from .engine import FDS_PER_REQUEST, open_fd_budget

    try:
        return max(1, min(requested, (open_fd_budget(requested) - 32) // FDS_PER_REQUEST))
    except (ImportError, OSError, ValueError):
        return min(requested, 128)


def fit_prefilter(workers, requested):
    """Connections left for the reachability pre-check once the full-check workers are counted."""
    from .engine import fit_workers

    if requested <= 0:
        return 0
    if os.name == 'nt':
        # The Windows proactor loop has no per-process select() limit.
        return requested
    return max(1, min(requested, fit_workers(workers + requested) - workers))


class EndpointConcurrency(AdaptiveConcurrency):
    """The scan's adaptive limit: only local trouble counts as overload.

    A proxy that refuses, times out or answers garbage is a verdict about that
    proxy.  Counting it as a failed measurement walked the limit down to one
    in-flight check on any real corpus -- most public addresses are dead -- and
    the run crawled through its timeouts one by one.  Outcomes that carry the
    measurement stage they failed at are verdicts; an outcome without one (a
    runner that raised, e.g. out of descriptors) still shrinks the limit.
    """

    def observe_outcome(self, outcome):
        return self.observe(outcome.ok or bool(outcome.failed_stage), outcome.latency_s)


def _candidate_host(proxy):
    """The host part of ``scheme://host:port``: the unit the per-host limit counts."""
    rest = proxy.partition('://')[2] or proxy
    return rest.rpartition(':')[0] or rest


def _candidate_line_bytes(proxy):
    """UTF-8 length of one canonical address, including its line terminator."""
    return (len(proxy) if proxy.isascii() else len(proxy.encode('utf-8'))) + 1


class HostSpread:
    """First port of every host at once, further ports of a host in later rounds."""

    def __init__(self):
        self._seen: set[str] = set()
        self._later: dict[str, list[str]] = {}

    def admit(self, proxy):
        """True when ``proxy`` may go out now; otherwise it is kept for a round."""
        from .engine import _candidate_host

        host = _candidate_host(proxy)
        if host in self._seen:
            self._later.setdefault(host, []).append(proxy)
            return False
        self._seen.add(host)
        return True

    def rounds(self, *, page_size=None):
        """Drain in host rounds, optionally packing that order into bounded pages."""
        if page_size is not None and page_size < 1:
            raise ValueError('page_size must be positive')
        # Walk the first round without copying all host keys. Only hosts
        # with another port need to be kept for the following round.
        active = self._later.values()
        batch, index = [], 0
        while active:
            following = []
            for ports in active:
                batch.append(ports[index])
                if index + 1 < len(ports):
                    following.append(ports)
                if len(batch) == page_size:
                    yield batch
                    batch = []
            self._later.clear()
            active = following
            index += 1
            if page_size is None:
                yield batch
                batch = []
        if batch:
            yield batch


#: The target the expensive stage spends on: somebody else's judge service and a
#: body-sized download.  It has its own limits so one slow or rate-limited
#: third party cannot eat the run (pipeline.TargetPolicy).
EXPENSIVE_TARGET = 'judge'


def _already_canonical(value):
    """The normaliser the chain uses for a candidate from the collection.

    ``collect`` already ran the project's one normaliser, and the collection
    stores what it returned; normalising a second time would be a second
    grammar for the same address.  The chain still refuses
    anything it cannot split into a scheme, a host and a port, so a corrupt
    candidate is rejected and counted rather than measured.
    """
    return value or None


def exit_address_possible(config, probe, expensive_probe):
    """Whether this run can produce a confirmed exit address at all.

    Only the judge reports one.  Without it the unit "N confirmed exit IPs" is
    not a small target, it is an impossible one, and a run that sweeps the whole
    corpus to discover that is a run that spent everything to say nothing.  A
    caller that injects its own probe may put the address there itself, so only
    the product's own probe is asked.
    """
    from .engine import check_proxy

    return bool(config.get('anonymity')) or expensive_probe is not None or probe is not check_proxy
