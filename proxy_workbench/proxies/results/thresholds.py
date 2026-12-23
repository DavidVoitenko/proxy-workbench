"""Count certain outcomes across success thresholds for saved checks."""
from __future__ import annotations

from ..checks import engine as proxytool


class _Bounds:
    """Histograms of guaranteed and possible success counts."""

    def __init__(self, attempts):
        self.lower = [0] * (attempts + 1)
        self.upper = [0] * (attempts + 1)

    def add(self, lower, upper):
        self.lower[lower] += 1
        self.upper[upper] += 1

    def levels(self, total):
        passed, failed = total, 0
        for k in range(1, len(self.lower)):
            # At k only bounds equal to k - 1 cross the threshold.
            passed -= self.lower[k - 1]
            failed += self.upper[k - 1]
            yield dict(passed=passed, failed=failed, unknown=total - passed - failed)


class Thresholds:
    """Aggregate one pair of validated per-target count sequences per row."""

    def __init__(self, targets: int, attempts: int, minimum: float):
        if (type(targets) is not int or not 1 <= targets <= 20
                or type(attempts) is not int or not 1 <= attempts <= 100
                or type(minimum) not in (int, float) or not 0 <= minimum <= 1):
            raise ValueError('Invalid threshold configuration')
        self.attempts = attempts
        self.required = attempts - proxytool.allowed_failures(
            dict(attempts=attempts, fail_fast=dict(min_success=minimum)))
        self.complete = self.partial = self.empty = 0
        self.invalid = self.unnumbered = 0
        self._targets = [_Bounds(attempts) for _ in range(targets)]
        self._overall = _Bounds(attempts)
        self._gains = [0] * (attempts + 1)
        self._losses = [0] * (attempts + 1)

    def observe(self, passes, failures, *, invalid=0, unnumbered=0):
        lower, upper = self.attempts, self.attempts
        known = 0
        for target, passed, failed in zip(self._targets, passes, failures, strict=True):
            possible = self.attempts - failed
            target.add(passed, possible)
            lower = min(lower, passed)
            upper = min(upper, possible)
            known += passed + failed

        self._overall.add(lower, upper)
        # A change requires two certain outcomes. Keep the opposite bound
        # for each row whose outcome is already certain at the current level.
        if upper < self.required:
            self._gains[lower] += 1
        elif lower >= self.required:
            self._losses[upper] += 1

        if not known:
            self.empty += 1
        elif known == self.attempts * len(self._targets):
            self.complete += 1
        else:
            self.partial += 1
        self.invalid += invalid
        self.unnumbered += unnumbered

    def result(self):
        total = self.complete + self.partial + self.empty
        levels = []
        gained, lost = sum(self._gains), 0
        for k, counts in enumerate(self._overall.levels(total), 1):
            gained -= self._gains[k - 1]
            lost += self._losses[k - 1]
            levels.append(dict(required=k, **counts, gained=gained, lost=lost, targets=[]))
        for index, target in enumerate(self._targets):
            for level, counts in zip(levels, target.levels(total)):
                level['targets'].append(dict(target=index, **counts))
        return dict(attempts=self.attempts, required=self.required, complete=self.complete,
                    partial=self.partial, empty=self.empty, invalid=self.invalid,
                    unnumbered=self.unnumbered, levels=levels)
