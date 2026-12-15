"""Run local mocks, optionally sharded, retaining tracebacks if CI times out."""
import argparse
from contextlib import ExitStack, contextmanager, nullcontext
import hashlib
import socket
import sys
import unittest
from pathlib import Path
from types import FunctionType, SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.offline_guard import offline_network


@contextmanager
def windows_self_pipe():
    """Keep asyncio's wakeup pair independent of application socket guards."""
    from asyncio import proactor_events, selector_events

    # Windows implements socketpair with a TCP loopback connect. Bind the
    # stdlib implementation to its own socket class before tests patch
    # connect. Never unpatch application sockets, even briefly or in a thread.
    connect = socket.socket.connect

    class PairSocket(socket.socket):
        def connect(self, address):
            if address[0] != '127.0.0.1':
                raise AssertionError('Expected an IPv4 loopback wakeup pair')
            return connect(self, address)

    def bind(function, **names):
        return FunctionType(function.__code__, {**function.__globals__, **names},
                            function.__name__, function.__defaults__, function.__closure__)

    pair = getattr(socket, '_fallback_socketpair', socket.socketpair)
    wakeup = SimpleNamespace(socketpair=bind(pair, socket=PairSocket))
    with ExitStack() as stack:
        for loop in (proactor_events.BaseProactorEventLoop, selector_events.BaseSelectorEventLoop):
            make_pipe = bind(loop._make_self_pipe, socket=wakeup)
            stack.enter_context(patch.object(loop, '_make_self_pipe', make_pipe))
        yield


class ImmediateResult(unittest.TextTestResult):
    violations = None

    def startTest(self, test):
        if self.violations is not None:
            self.violations.start(test)
        super().startTest(test)

    def stopTestRun(self):
        super().stopTestRun()
        if self.violations is not None:
            self.violations.collect_children()
        if self.violations:
            # A broad exception handler in application code must not make
            # accidental network access look like a passing offline test.
            self.failures.append((unittest.FunctionTestCase(offline_network),
                                  'Forbidden external operations: ' + ', '.join(self.violations)))

    def addError(self, test, err):
        super().addError(test, err)
        self._report_now(test, err)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._report_now(test, err)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._report_now(subtest, err)

    def _report_now(self, test, err):
        self.stream.writeln('\n' + self.separator1)
        self.stream.writeln(self.getDescription(test))
        self.stream.writeln(self._exc_info_to_string(err, test))
        self.stream.flush()


class ImmediateRunner(unittest.TextTestRunner):
    resultclass = ImmediateResult

    def _makeResult(self):
        result = super()._makeResult()
        result.violations = self.violations
        return result

    violations = None


def shard_suite(suite, shard_index=0, shard_count=1):
    """Keep each class together on one shard, preserving shared scenario state."""
    if shard_count < 1 or not 0 <= shard_index < shard_count:
        raise ValueError('shard-count must be positive and 0 <= shard-index < shard-count')
    if shard_count == 1:
        return suite
    selected = unittest.TestSuite()
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            child = shard_suite(test, shard_index, shard_count)
            if child.countTestCases():
                selected.addTest(child)
        else:
            # Some end-to-end classes intentionally build on earlier methods.
            # Class fixtures and their scenarios must never be split between jobs.
            group = test.id() if isinstance(test, unittest.FunctionTestCase) else (
                f'{type(test).__module__}.{type(test).__qualname__}')
            digest = hashlib.sha256(group.encode('utf-8')).digest()
            if int.from_bytes(digest, 'big') % shard_count == shard_index:
                selected.addTest(test)
    return selected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shard-index', type=int, default=0, help='zero-indexed shard number')
    parser.add_argument('--shard-count', type=int, default=1, help='number of disjoint shards')
    args = parser.parse_args(argv)
    if args.shard_count < 1 or not 0 <= args.shard_index < args.shard_count:
        parser.error('shard-count must be positive and 0 <= shard-index < shard-count')
    with offline_network() as violations:
        suite = unittest.defaultTestLoader.discover('tests')
        total = suite.countTestCases()
        suite = shard_suite(suite, args.shard_index, args.shard_count)
        if not suite.countTestCases():
            parser.error('No tests selected. Check the working directory and shard settings.')
        if args.shard_count > 1:
            print(f'Running shard {args.shard_index + 1}/{args.shard_count}: '
                  f'{suite.countTestCases()} of {total} tests', flush=True)
        with windows_self_pipe() if sys.platform == 'win32' else nullcontext():
            runner = ImmediateRunner(verbosity=2)
            runner.violations = violations
            result = runner.run(suite)
    return 0 if result.wasSuccessful() and not violations else 1


if __name__ == '__main__':
    raise SystemExit(main())
