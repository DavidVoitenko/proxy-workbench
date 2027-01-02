"""Run local mocks, optionally sharded, retaining tracebacks if CI times out."""
import argparse
from contextlib import ExitStack, contextmanager, nullcontext
import faulthandler
import hashlib
import heapq
import json
import os
import socket
import socketserver
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
import sys
import time
import unittest
from pathlib import Path
from types import FunctionType, SimpleNamespace
from unittest.mock import patch

ROOT = str(Path(__file__).resolve().parents[1])
sys.path.insert(0, ROOT)
from tests.support.offline_guard import offline_network


# A short browser pass after the UI build. The regular unit suite leaves
# Chrome optional, so a stale control or a lost edit can otherwise go unnoticed.
DESKTOP_WORKFLOWS = (
    'tests.web.test_spoken_way.Spoken.test_every_announcement_once_in_both_languages',
    'tests.proxies.jobs.test_find_desktop187.DesktopAdvance.test_desktop_click_and_confirm_one_queue',
    'tests.proxies.sources.test_collection_find_region170.DesktopRegional.test_browser_preview_pause_and_restart',
    'tests.proxies.jobs.test_desktop_paths175.DesktopPaths.test_relapse_on_one_service_then_missing_history_on_refresh',
    'tests.proxies.own.test_personal_plan_profiles.DesktopRestore.test_multiple_candidates_fill_only_on_choice_then_continue_only_pending',
    'tests.proxies.checks.test_personal_browser.PersonalBrowser.test_seller_preview_sync_and_removal_review_from_sources',
    'tests.project.test_ui228.SellerReview.test_replaced_credentials_do_not_imply_account_removal',
    'tests.gateway.test_ippause174.PagePause.test_chrome_preview_cancel_confirm_listener_refresh_and_restart',
    'tests.sites.regions.test_region_ports174.SignedPorts.test_desktop_port_only_change_and_stop_all_destinations',
    'tests.vpn.sharing.test_region_receipts183.RuleReceipts.test_desktop_checks_exact_group_and_discards_stale_results',
    'tests.proxies.own.search.test_desktop_private_control184.Browser.test_confirm_exact_service_read_saved_result_after_response_loss',
    'tests.desktop.updates.test_deskrestore182.DesktopRecovery.test_compare_select_preview_and_restore_in_chrome',
    'tests.sites.test_manifest_desktop179.BrowserManifest.test_save_reopen_shuffled_and_confirm_separately',
    'tests.integrations.telegram.test_telegram_refresh_desktop.DesktopRefresh.test_sources_review_cancel_clear_and_save_new_page',
    'tests.project.test_device247.Activation.test_browser_recovers_without_reloading_or_losing_owner_edits',
    'tests.base.test_vpn_schedule159.DeviceScheduleChrome.test_create_cancel_and_stop_for_only_the_originals',
    'tests.proxies.own.test_device_timer160.TimerBrowser.test_device_only_confirmation_cancel_start_and_remove',
    'tests.proxies.sources.test_deskcommon187.CommonSearches.test_select_download_recheck_and_switch_back_in_chrome',
    'tests.proxies.own.test_multitrial188.SeriesBrowser.test_confirm_separately_and_save_only_verified_anonymous_cells',
    'tests.proxies.own.search.test_savedcontrols188.SavedControls.test_chrome_distinguishes_prior_timeout_and_certificate_after_recovery',
    'tests.project.test_workbenchbudget186.SessionBrowser.test_minimum_ties_exact_fit_no_history_no_mutation_or_plan_request',
    'tests.proxies.own.test_familytrend186.SiteChanges.test_chrome_form_to_changes_and_back',
    'tests.project.test_fileproof187.SavedProfile.test_browser_uses_only_local_hash_and_handles_lost_and_superseded_replies',
    'tests.vpn.test_cpu_inventory185.Browser.test_check_files_only_on_explicit_action',
    'tests.vpn.test_asset_catalog_builds.Browser.test_first_compatible_switch_to_standard_and_back_offline_in_ordinary_desktop',
    'tests.web.test_program_closed.Browser.test_an_open_page_says_it_and_comes_back_by_itself',
    'tests.web.test_program_closed.Browser.test_a_bookmark_opens_a_page_that_helps_and_then_the_program',
)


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


# Measured runtimes (seconds) used for LPT shard balancing. Override or extend
# via --timings PATH (generated with --record-timings PATH).
TIMING_WEIGHTS = {
    'tests.proxies.checks.test_quick_check': 51.79,
    'tests.web.test_gui': 40.75,
    'tests.unblock.service.test_unblock_service': 34.51,
    'tests.network.test_pace.LineTests': 27.00,
    'tests.gateway.rotation.test_area_reach_pool_watch': 24.08,
    'tests.unblock.service.test_unblock_guard': 23.10,
    'tests.unblock.service.test_unblock_leaks': 20.35,
    'tests.unblock.service.test_unblock_auto_search': 18.57,
    'tests.proxies.checks.test_cert_forgery': 18.35,
    'tests.unblock.service.test_unblock_limited': 10.26,
    'tests.proxies.checks.test_scan_engine_regressions': 6.33,
    'tests.proxies.checks.test_first_feed_deadline': 5.20,
    'tests.unblock.sharing.test_unblock_share_home': 4.94,
    'tests.unblock.nodes.test_unblock_exit': 2.41,
}


@contextmanager
def fast_server_shutdown(interval=0.01):
    """Shorten stdlib serve_forever's default 0.5s shutdown poll during tests."""
    original = socketserver.BaseServer.serve_forever

    def wrapped(self, poll_interval=0.5):
        return original(self, poll_interval=interval if poll_interval == 0.5 else poll_interval)

    with patch.object(socketserver.BaseServer, 'serve_forever', wrapped):
        yield


def _group_name(test):
    if isinstance(test, unittest.FunctionTestCase):
        return test.id()
    return f'{type(test).__module__}.{type(test).__qualname__}'


def load_timings(path=None):
    """Return timing weights merged with an optional JSON mapping file."""
    weights = dict(TIMING_WEIGHTS)
    if path is None:
        return weights
    raw = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(raw, dict):
        raise ValueError('timings file must contain a JSON object')
    for key, value in raw.items():
        if not isinstance(key, str) or isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise ValueError(f'invalid timing entry for {key!r}: {value!r}')
        weights[key] = float(value)
    return weights


def _iter_cases(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from _iter_cases(test)
        else:
            yield test


def _group_weight(group, case_count, timings, module_counts=None):
    if group in timings:
        return timings[group]
    parts = group.split('.')
    for size in range(len(parts) - 1, 0, -1):
        prefix = '.'.join(parts[:size])
        if prefix in timings:
            if module_counts and module_counts.get(prefix):
                return timings[prefix] * (case_count / module_counts[prefix])
            return timings[prefix]
    return max(0.05, 0.05 * case_count)


def assign_shards(suite, shard_count, timings=None):
    """Assign each test group to a shard using deterministic LPT balancing."""
    weights = TIMING_WEIGHTS if timings is None else timings
    counts = {}
    module_counts = {}
    for test in _iter_cases(suite):
        group = _group_name(test)
        counts[group] = counts.get(group, 0) + 1
        module = group.rsplit('.', 1)[0]
        module_counts[module] = module_counts.get(module, 0) + 1
    ordered = sorted(
        counts.items(),
        key=lambda item: (-_group_weight(item[0], item[1], weights, module_counts),
                          hashlib.sha256(item[0].encode('utf-8')).digest()),
    )
    heap = [(0.0, index) for index in range(shard_count)]
    heapq.heapify(heap)
    assignment = {}
    for group, count in ordered:
        weight = _group_weight(group, count, weights, module_counts)
        load, index = heapq.heappop(heap)
        assignment[group] = index
        heapq.heappush(heap, (load + weight, index))
    return assignment


class ImmediateResult(unittest.TextTestResult):
    violations = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.timings = {}
        self._started_at = {}

    def startTest(self, test):
        if self.violations is not None:
            self.violations.start(test)
        self._started_at[test] = time.perf_counter()
        super().startTest(test)

    def stopTest(self, test):
        started = self._started_at.pop(test, None)
        if started is not None:
            group = _group_name(test)
            self.timings[group] = self.timings.get(group, 0.0) + max(0.0, time.perf_counter() - started)
        super().stopTest(test)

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


def shard_suite(suite, shard_index=0, shard_count=1, timings=None):
    """Keep each class together on one shard, balanced by measured time."""
    if shard_count < 1 or not 0 <= shard_index < shard_count:
        raise ValueError('shard-count must be positive and 0 <= shard-index < shard-count')
    if shard_count == 1:
        return suite
    assignment = assign_shards(suite, shard_count, timings=timings)

    def select(node):
        selected = unittest.TestSuite()
        for test in node:
            if isinstance(test, unittest.TestSuite):
                child = select(test)
                if child.countTestCases():
                    selected.addTest(child)
            elif assignment[_group_name(test)] == shard_index:
                selected.addTest(test)
        return selected

    return select(suite)


def worker_shards(index, count, workers):
    # Residues modulo count stay in the original job. No fixture class moves
    # to another runner, including when a failed GitHub job is retried.
    return [(index + i * count, count * workers) for i in range(workers)]


#: So many classes may fail beside others and pass alone. More of them are a real fault, or a machine that nobody should trust.
MOST_AGAIN = 4


def failed_classes(result):
    """The classes of the tests that failed, or None when something failed that cannot be run once more by itself."""
    names = set()
    for test, _ in [*result.failures, *result.errors]:
        test = getattr(test, 'test_case', test)         # a subtest names its test
        kind = type(test)
        if not isinstance(test, unittest.TestCase) or isinstance(test, unittest.FunctionTestCase) or '<locals>' in kind.__qualname__:
            return None
        names.add(f'{kind.__module__}.{kind.__qualname__}')
    return sorted(names)


def run_again(names, run):
    """Several processes share a small machine, and a test that waits for a second can lose it there. Alone it has to pass."""
    if not names or len(names) > MOST_AGAIN:
        return False
    print(f'Once more, alone: {", ".join(names)}', flush=True)
    code, log = run(names)
    print(log, flush=True)
    if code == 0:
        print(f'::warning title=Passed only alone::{", ".join(names)}', flush=True)
    return code == 0


def _write_timings(path, timings):
    ordered = {key: round(timings[key], 4) for key in sorted(timings)}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(ordered, indent=2) + '\n', encoding='utf-8')


def run_parallel(index, count, workers, minutes, timings_path=None, record_timings=None):
    def run_child(shard, only=()):
        part, total = shard
        # The runner's private workspace is much shorter than the Windows
        # user's temp path. Startup commands have a 260 UTF-16 unit limit.
        parent = os.getenv('RUNNER_TEMP') if os.name == 'nt' else None
        with tempfile.TemporaryDirectory(dir=parent) as directory:
            # On macOS /var is a symlink. Tests that reject links must start
            # in a real directory, without relaxing the production checks.
            root = str(Path(directory).resolve())
            env = dict(os.environ, TEMP=root, TMP=root, TMPDIR=root)
            told = Path(root) / 'failed-classes.txt'
            extra = []
            if timings_path:
                extra += ['--timings', str(timings_path)]
            recorded = Path(root) / 'timings.json' if record_timings and not only else None
            if recorded is not None:
                extra += ['--record-timings', str(recorded)]
            command = [sys.executable, '-B', str(Path(__file__).resolve()), '--tell', str(told),
                       *(('--only', *only) if only else ('--shard-index', str(part), '--shard-count', str(total))),
                       *extra, '--minutes', str(minutes)]
            with tempfile.TemporaryFile() as output:
                result = subprocess.run(command, env=env, stdout=output, stderr=subprocess.STDOUT)
                output.seek(0)
                log = output.read().decode('utf-8', errors='replace')
            names = told.read_text('utf-8').split() if result.returncode and told.is_file() else None
            child_timings = json.loads(recorded.read_text('utf-8')) if recorded and recorded.is_file() else {}
            return part, result.returncode, log, names, child_timings

    failed, again, merged_timings = False, [], {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for part, code, log, names, child_timings in pool.map(run_child, worker_shards(index, count, workers)):
            print(f'Worker shard {part} exited with {code}', flush=True)
            print(log, flush=True)
            for key, value in child_timings.items():
                merged_timings[key] = merged_timings.get(key, 0.0) + float(value)
            if code and names:
                again += names
            else:
                failed |= code != 0
    if record_timings and merged_timings:
        _write_timings(record_timings, merged_timings)
    if again and not failed:
        failed = not run_again(sorted(set(again)), lambda names: run_child((0, 1), names)[1:3])
    return int(failed or 0)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--desktop-workflows', action='store_true',
                        help='run the required local Chrome workflows only, with no skips')
    parser.add_argument('--shard-index', type=int, default=0, help='zero-indexed shard number')
    parser.add_argument('--shard-count', type=int, default=1, help='number of disjoint shards')
    parser.add_argument('--workers', type=int, default=1, help='independent Python processes per shard')
    parser.add_argument('--minutes', type=int, default=48,
                        help='a process that is still busy then shows where every thread stands and ends')
    parser.add_argument('--only', nargs='+', default=[], help='these classes and nothing else')
    parser.add_argument('--tell', type=Path, help='a file for the names of the classes that have failed')
    parser.add_argument('--timings', type=Path, help='JSON file with measured class or module durations')
    parser.add_argument('--record-timings', type=Path, help='write measured class durations to this JSON file')
    args = parser.parse_args(argv)
    if args.minutes < 1:
        parser.error('minutes must be positive')
    if not 1 <= args.workers <= 16:
        parser.error('workers must be between 1 and 16')
    if args.shard_count < 1 or not 0 <= args.shard_index < args.shard_count:
        parser.error('shard-count must be positive and 0 <= shard-index < shard-count')
    if args.desktop_workflows and (args.shard_count != 1 or args.workers != 1):
        parser.error('the required Desktop workflows run together')
    if args.workers > 1:
        return run_parallel(args.shard_index, args.shard_count, args.workers, args.minutes,
                            timings_path=args.timings, record_timings=args.record_timings)
    try:
        timings = load_timings(args.timings)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    chrome = patch.dict(os.environ, PROXY_WORKBENCH_TEST_CHROME='1') if args.desktop_workflows else nullcontext()
    with chrome, fast_server_shutdown(), offline_network() as violations:
        suite = (unittest.defaultTestLoader.loadTestsFromNames(DESKTOP_WORKFLOWS if args.desktop_workflows else args.only)
                 if args.desktop_workflows or args.only else unittest.defaultTestLoader.discover('tests', top_level_dir=ROOT))
        total = suite.countTestCases()
        suite = shard_suite(suite, args.shard_index, args.shard_count, timings=timings)
        if not suite.countTestCases():
            parser.error('No tests selected. Check the working directory and shard settings.')
        if args.shard_count > 1:
            print(f'Running shard {args.shard_index + 1}/{args.shard_count}: '
                  f'{suite.countTestCases()} of {total} tests', flush=True)
        with windows_self_pipe() if sys.platform == 'win32' else nullcontext():
            runner = ImmediateRunner(verbosity=2)
            runner.violations = violations
            if args.shard_count > 1:
                # The log of a worker appears when it ends. GitHub stops a job after 55 minutes without a word of it.
                faulthandler.dump_traceback_later(args.minutes * 60, exit=True)
            result = runner.run(suite)
    if args.record_timings:
        _write_timings(args.record_timings, result.timings)
    if args.tell and not violations and (names := failed_classes(result)):
        args.tell.write_text('\n'.join(names), encoding='utf-8')
    if args.desktop_workflows and (result.testsRun != len(DESKTOP_WORKFLOWS) or result.skipped
                                   or result.expectedFailures):
        print('Required Desktop workflows did not all run successfully.', file=sys.stderr)
        return 1
    return 0 if result.wasSuccessful() and not violations else 1


if __name__ == '__main__':
    raise SystemExit(main())
