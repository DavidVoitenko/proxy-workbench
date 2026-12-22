"""Pace requests and coordinate target availability and response rules during a check."""
from __future__ import annotations

import contextlib
import math

from . import http_outcomes
from .i18n import tr
from .pipeline import MeasurementDeferred, PipelineControl
from .probe_config import _RESPONSE_CHECKS
from .workbench import WorkbenchError


def _target_pause_message(state):
    from .proxytool import time

    if state.get('stop_reason') == 'LOCAL_NETWORK_UNAVAILABLE':
        return tr('Система сообщает об отключении сети. Незавершённые проверки отложены. После восстановления связи повторите исходную команду.',
                  'The operating system reports the network is down. Unfinished checks were deferred. Retry the original command when back online.')
    index = state.get('target_index')
    label = str(index + 1) if type(index) is int and 0 <= index < 1_000_000 else '?'
    status = state.get('target_status')
    if type(status) is not int or not 100 <= status <= 599:
        return tr('Проверки отложены. Проверьте доступность цели и состояние задания.',
                  'Checks were deferred. Check the target availability and job state.')
    message = tr(f'Цель {label} вернула HTTP {status}. Незавершённые проверки отложены.',
                 f'Target {label} returned HTTP {status}. Unfinished checks were deferred.')
    retry = state.get('next_attempt_at')
    if type(retry) in (float, int) and 0 < retry < 10**12:
        delay = max(0, math.ceil(retry - time.time()))
        message += tr(f' Повторите не раньше чем через {delay} с.',
                      f' Wait at least {delay} seconds before retrying.')
    if status == 429:
        message += tr(' Снизьте частоту запросов через --rate.', 'Reduce the request rate with --rate.')
    elif status >= 500:
        message += tr(' Проверьте доступность сервиса перед повтором.', 'Check service availability before retrying.')
    return message


class Rate:
    def __init__(self, rate, *, targets=None):
        from .proxytool import asyncio

        self.interval = 1 / rate if rate else 0
        # Queue clients waiting for the same start opportunity in input
        # order. Neither lock is held during arbitrary client preparation.
        self._preparation = asyncio.Lock()
        self.lock = asyncio.Lock()
        self.next = 0.0
        self.control = PipelineControl() if targets is not None else None
        self._targets = {id(target): i for i, target in enumerate(targets or ())}
        self._interrupted = asyncio.Event()
        self.backoff = {}
        #: Seconds between the first and the last attempt of one check.
        self.settle_s = 0.0
        #: The pace of new connections, once the quick connects have made one.
        self.pace = None

    def check(self):
        if self.backoff:
            raise MeasurementDeferred(self.backoff['stop_reason'], 'Target requested a delay.')
        if self._interrupted.is_set():
            raise MeasurementDeferred('want_reached', 'Search goal reached.')

    def want_reached(self):
        """Stop new attempts without cancelling responses already in flight."""
        self._interrupted.set()

    def network_down(self):
        """Stop on an explicit local interface failure, without blaming a target."""
        if self.control is None:
            return
        if not self.backoff:
            self.backoff = dict(stop_reason='LOCAL_NETWORK_UNAVAILABLE')
        self.control.pause()
        self._interrupted.set()
        self.check()

    def defer(self, target, status, headers, *, require_pause=False):
        """Stop the batch on a rate limit or an explicit service cooldown."""
        from .proxytool import time

        if self.control is None:
            return
        from . import sourcedesk
        now = time.time()
        try:
            until = sourcedesk.retry_after_from_response(headers, now=now)
        except (OverflowError, OSError, ValueError):
            until = None
        if until is not None and not (now < until <= 253402300799):
            until = None
        if status != 429 and until is None and not require_pause:
            return
        self._pause_target(self._targets.get(id(target)), status, until)

    def _pause_target(self, index, status, until):
        # Concurrent responses can extend, but never shorten, the delay.
        if not self.backoff or (until or 0) > (self.backoff.get('next_attempt_at') or 0):
            self.backoff = dict(stop_reason='RATE_LIMITED' if status == 429 else 'TARGET_UNAVAILABLE',
                                target_index=index, target_status=status,
                                next_attempt_at=until)
        self.control.pause()
        self._interrupted.set()
        self.check()

    async def _wait_until_ready(self, budget):
        from .proxytool import asyncio, time

        self.check()
        # A coarse event-loop clock can wake us early on Windows.
        while (delay := self.next - time.perf_counter()) > 0:
            if budget is not None:
                budget.check_available()
            if self.control is None:
                await asyncio.sleep(delay)
            else:
                with contextlib.suppress(TimeoutError):
                    async with asyncio.timeout(delay):
                        await self._interrupted.wait()
                self.check()

    async def rest(self, until):
        """Wait for a moment of the monotonic clock, or for the end of the search."""
        from .proxytool import asyncio, time

        delay = until - time.monotonic()
        if delay > 0:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(delay):
                    await self._interrupted.wait()
        self.check()

    def dispatched(self):
        """Synchronous handoff to transport. A slow setup cannot bank time."""
        from .proxytool import time

        if self.interval:
            self.next = time.perf_counter() + self.interval

    async def wait(self, *, budget=None, max_bytes=0):
        """Share pacing and body reservations without serializing responses."""
        self.check()
        if self.pace is not None:
            await self.pace.opened()
            self.check()
        if not self.interval:
            return await budget.reserve(max_bytes) if budget is not None else None
        async with self.lock:
            await self._wait_until_ready(budget)
            reservation = await budget.reserve(max_bytes) if budget is not None else None
            self.dispatched()
            return reservation


TARGET_OUTAGE_HOSTS = 3
TARGET_OUTAGE_WINDOW_S = 60


class _CheckRun(Rate):
    """Request pacing and immutable response rules shared by one check run.

    Rules stay out of the serialized profile. Separate runs always validate
    their own targets, even if they reuse the same URLs or profile name.
    """

    def __init__(self, rate, config, *, prepare_plan=True, min_success=1.0, service_limits=None):
        from .proxytool import _failure_limit, _response_profile, allowed_failures, probe_plan

        targets = config.get('targets') or ()
        super().__init__(rate, targets=targets)
        self._possible_outages = {}
        self._pending_status = {}
        self._unavailable = set()
        self.profiles = {}
        self.references = {}
        self._latencies = {key: [] for key in self._targets} if config.get('adaptive_timeout') else {}
        self.max_latency = None
        self.plan = None
        self.failure_limits = None
        self.minimums = (min_success,) * len(targets)
        self.timed_rules = ()
        self.optional_services = ()
        self.optional_failures = 0
        try:
            if 'reference_defaults' in config:
                from . import reference_store
                self.references = reference_store.indexed(config)
            for key in ('adaptive_timeout', 'confirm_passed'):
                if type(config.get(key, False)) is not bool:
                    raise ValueError('invalid HTTP option')
            confirm = config.get('confirm_passed', False)
            if confirm and service_limits is not None:
                # Named service profiles have an independent quorum verdict.
                raise ValueError('confirmation requires a URL profile')
            if service_limits is not None:
                rules, self.optional_failures = service_limits
                if len(rules) != len(targets):
                    raise ValueError('missing service threshold')
                self.minimums = tuple(rule.min_success for rule in rules)
                if any(rule.max_latency_ms is not None for rule in rules):
                    self.timed_rules = tuple(rules)
                self.optional_services = tuple(rule.id if rule.kind == 'optional' else None for rule in rules)
                self.failure_limits = tuple(_failure_limit(config['attempts'], threshold)
                                            for threshold in self.minimums)
            if prepare_plan or confirm:
                self.plan = probe_plan(config)
                if confirm and not self.plan[0].checks_transfer:
                    raise ValueError('confirmation requires HTTP transfer')
                if self.failure_limits is None:
                    self.failure_limits = (allowed_failures(config),) * len(targets)
            for target in targets:
                if isinstance(target, dict) and not _RESPONSE_CHECKS.isdisjoint(target):
                    self.profiles[id(target)] = _response_profile(target, config['max_bytes'])
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
            # A damaged stored assertion is a job error. It says nothing about
            # any address and must never reach the per-proxy failure handler.
            raise WorkbenchError(tr('Проверьте параметры профиля и правила ответа.',
                                    'Check the profile settings and response rules.'),
                                 'E_VALIDATION_FIELD') from None

    def plan_for(self, config):
        from .proxytool import probe_plan

        # A caller can inject its own probe, including wrappers that choose
        # the built-in HTTP checker only after a preliminary check.
        if self.plan is None:
            self.plan = probe_plan(config)
        return self.plan

    def timeout_for(self, target, ceiling):
        """Allow ample headroom even after a run of fast, valid responses."""
        recent = self._latencies.get(id(target))
        if not recent or len(recent) < 5:
            return ceiling
        # A new proxy may be slower. Keep at least half the user's allowance,
        # and let any slow success raise it immediately for this target.
        return min(ceiling, max(1.0, ceiling / 2, 4 * max(recent) / 1000))

    def observe_latency(self, target, sample):
        recent = self._latencies.get(id(target))
        if recent is None:
            return
        if not sample['ok']:
            # A shortened timeout must not keep the next retry on that limit.
            recent.clear()
            return
        recent.append(sample['ms'])
        del recent[:-8]

    def _resolve(self, index, save):
        self._pending_status.pop(index, None)
        held = self._possible_outages.pop(index, {})
        if index not in self._unavailable:
            for _, proxy, verdict in held.values():
                save(proxy, verdict, False)

    def _pause_target(self, index, status, until):
        # A late result cannot turn a deferred check into a negative verdict.
        self._unavailable.add(index)
        self._pending_status.pop(index, None)
        self._possible_outages.pop(index, None)
        super()._pause_target(index, status, until)

    def settle_failures(self, save):
        for index in tuple(self._possible_outages):
            self._resolve(index, save)

    def pending_failures(self):
        return (group.values() for group in self._possible_outages.values())

    def awaiting_evidence(self, proxy):
        return any(name == proxy for held in self._possible_outages.values()
                   for _, name, _ in held.values())

    def record(self, proxy, samples, passed, verdict, save):
        """Hold at most two matching temporary refusals per target.

        Only identical rejected HTTP statuses for one target are evidence.
        Count each host once across ports, protocols and attempts.
        A different response from the same target breaks the streak.
        """
        from .proxytool import TARGET_OUTAGE_HOSTS, TARGET_OUTAGE_WINDOW_S, _candidate_host, time

        if not samples or (passed and not self._possible_outages):
            return save(proxy, verdict, passed)
        failed_target = failed_status = None
        mixed = passed
        answered = set()
        for sample in samples:
            index = sample.get('target')
            if type(index) is not int or index < 0:
                mixed = True
                continue
            status = http_outcomes.temporary_refusal(sample)
            if status is not None:
                if index in self._pending_status and self._pending_status[index] != status:
                    # An intervening response with a different status settles
                    # the earlier observations, even inside a mixed check.
                    self._resolve(index, save)
                if failed_target is not None and (failed_target != index or failed_status != status):
                    mixed = True
                failed_target, failed_status = index, status
            else:
                if not sample.get('ok'):
                    mixed = True
                if sample.get('status') is not None:
                    answered.add(index)
        for index in answered:
            if index in self._possible_outages:
                self._resolve(index, save)
        if mixed or failed_target is None or failed_target in answered:
            return save(proxy, verdict, passed)
        if failed_target in self._unavailable:
            self.check()
        now = time.monotonic()
        host = _candidate_host(proxy)
        self._pending_status[failed_target] = failed_status
        held = self._possible_outages.setdefault(failed_target, {})
        for key, (started, name, previous) in tuple(held.items()):
            if key == host or now - started > TARGET_OUTAGE_WINDOW_S:
                del held[key]
                save(name, previous, False)
        if len(held) + 1 >= TARGET_OUTAGE_HOSTS:
            self._pause_target(failed_target, failed_status, None)
        held[host] = now, proxy, verdict
