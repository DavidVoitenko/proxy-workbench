"""Batch integrity check of saved local samples: offline, synthetic files only."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

from proxy_workbench.sites import integrity, integrity_batch as batch
from tests.support.offline_guard import offline_network


BODY = 'private-body-marker line one\nline two\n'.encode()
MARKERS = ('private-body-marker', 'PRIVATE-name')


class IntegrityBatchTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(integrity, 'tr', lambda ru, en: en))
        self.enterContext(patch.object(batch, 'tr', lambda ru, en: en))
        self.reference = self.file('PRIVATE-name-reference', BODY)
        self.samples = self.home / 'PRIVATE-name-samples'
        self.samples.mkdir()

    def file(self, name, data, folder=None):
        path = (folder or self.home) / name
        path.write_bytes(data)
        return str(path)

    def cli(self, *argv, status=None, as_json=True):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = batch.main([*map(str, argv), *(['--json'] if as_json else [])])
        for text in (out.getvalue(), err.getvalue()):
            for marker in MARKERS:
                self.assertNotIn(marker, text)
            self.assertNotIn(str(self.home), text)
            self.assertNotIn(os.path.realpath(self.home), text)
        if status is not None:
            self.assertEqual(code, status, err.getvalue())
        return code, (json.loads(out.getvalue()) if as_json and out.getvalue() else out.getvalue()), err.getvalue()

    def verdicts(self, report):
        return [(item['input'], item['verdict'], item['reason']) for item in report['inputs']]

    # ------------------------------------------------------------------ folder

    def test_folder_verdicts_by_sorted_number_without_names_or_paths(self):
        self.file('PRIVATE-name-a', BODY, self.samples)
        self.file('PRIVATE-name-b', BODY[:10], self.samples)
        self.file('PRIVATE-name-c', b'\xef\xbb\xbf' + BODY, self.samples)
        self.file('PRIVATE-name-d', BODY.replace(b'one', b'0ne'), self.samples)
        os.symlink(self.reference, self.samples / 'PRIVATE-name-e')
        self.file('.PRIVATE-name-hidden', b'x', self.samples)
        (self.samples / 'PRIVATE-name-sub').mkdir()
        _, report, _ = self.cli('--reference', self.reference, '--dir', self.samples, status=batch.EXIT_CHANGED)
        self.assertEqual(self.verdicts(report), [
            (1, 'matched', 'identical'), (2, 'changed', 'truncated'), (3, 'changed', 'bom_only'),
            (4, 'changed', 'same_length_changed'), (5, 'uncertain', 'symlink')])
        self.assertEqual(report['totals'], dict(matched=1, uncertain=1, changed=3))
        self.assertEqual(report['skipped'], dict(hidden=1, directories=1))
        self.assertEqual(report['distinct_changed_variants'], 3)
        self.assertEqual(report['inputs'][1]['missing_bytes'], len(BODY) - 10)
        self.assertEqual(report['inputs'][3]['first_difference'], BODY.index(b'one'))
        self.assertEqual((report['mode'], report['status']), ('dir', 'changed'))
        _, text, _ = self.cli('--reference', self.reference, '--dir', self.samples, as_json=False)
        self.assertIn('#5 uncertain: symbolic link refused [symlink]', text)
        self.assertIn('Total: matched 1, uncertain 1, changed 3', text)
        self.assertIn('no proof of tampering', text)

    def test_russian_text_output_also_hides_paths(self):
        self.file('PRIVATE-name-a', BODY[:5], self.samples)
        with patch.object(batch, 'tr', lambda ru, en: ru), patch.object(integrity, 'tr', lambda ru, en: ru):
            _, text, _ = self.cli('--reference', self.reference, '--dir', self.samples, as_json=False,
                                  status=batch.EXIT_CHANGED)
        self.assertIn('#1 изменено', text)
        self.assertIn('не доказательство подмены', text)

    def test_reference_inside_folder_and_special_files_are_uncertain(self):
        reference = self.file('PRIVATE-name-0-ref', BODY, self.samples)
        self.file('PRIVATE-name-1', BODY, self.samples)
        special = self.samples / 'PRIVATE-name-2'
        if hasattr(os, 'mkfifo'):
            os.mkfifo(special)
        else:
            # Windows named pipes are outside ordinary directories. Keep the
            # actual directory traversal and simulate only the special mode.
            special.write_bytes(BODY)
            lstat = batch._lstat_or_none

            def metadata(path):
                result = lstat(path)
                if Path(path) == special:
                    return os.stat_result((stat.S_IFIFO | 0o600, *result[1:]))
                return result

            self.enterContext(patch.object(batch, '_lstat_or_none', metadata))
        _, report, _ = self.cli('--reference', reference, '--dir', self.samples, status=batch.EXIT_UNCERTAIN)
        self.assertEqual(self.verdicts(report), [
            (1, 'uncertain', 'reference_itself'), (2, 'matched', 'identical'), (3, 'uncertain', 'not_regular_file')])

    def test_empty_folder_is_uncertain_not_matched(self):
        _, report, _ = self.cli('--reference', self.reference, '--dir', self.samples, status=batch.EXIT_UNCERTAIN)
        self.assertEqual((report['inputs'], report['status']), ([], 'uncertain'))

    def test_folder_link_url_and_count_limit_are_refused(self):
        link = self.home / 'PRIVATE-name-link'
        os.symlink(self.samples, link)
        self.cli('--reference', self.reference, '--dir', link, status=batch.EXIT_ERROR)
        self.cli('--reference', self.reference, '--dir', 'https://own-service.invalid/x/', status=batch.EXIT_ERROR)
        for name in 'abc':
            self.file(f'PRIVATE-name-{name}', BODY, self.samples)
        _, out, err = self.cli('--reference', self.reference, '--dir', self.samples, '--max-samples', 2,
                               status=batch.EXIT_ERROR)
        self.assertEqual(out, '')
        self.assertIn('--max-samples', err)

    def test_folder_changed_during_check_gives_no_verdicts(self):
        self.file('PRIVATE-name-a', BODY, self.samples)
        real = batch.check_sample

        def add_entry(*args, **kwargs):
            self.file('PRIVATE-name-late', BODY, self.samples)
            return real(*args, **kwargs)
        with patch.object(batch, 'check_sample', add_entry):
            _, out, err = self.cli('--reference', self.reference, '--dir', self.samples, status=batch.EXIT_ERROR)
        self.assertEqual(out, '')
        self.assertIn('folder changed', err)

    def test_folder_changed_with_same_timestamp_gives_no_verdicts(self):
        self.file('PRIVATE-name-a', BODY, self.samples)
        frozen_dir = os.lstat(self.samples)
        real_lstat = batch._lstat_or_none
        real_check = batch.check_sample

        def same_dir_stat(path):
            if Path(path) == self.samples:
                return frozen_dir
            return real_lstat(path)

        def add_entry(*args, **kwargs):
            self.file('PRIVATE-name-late', BODY, self.samples)
            return real_check(*args, **kwargs)

        with patch.object(batch, '_lstat_or_none', same_dir_stat), patch.object(batch, 'check_sample', add_entry):
            _, out, err = self.cli('--reference', self.reference, '--dir', self.samples,
                                   '--max-samples', 1, status=batch.EXIT_ERROR)
        self.assertEqual(out, '')
        self.assertIn('folder changed', err)

    # ------------------------------------------------------------------ explicit list

    def test_explicit_list_keeps_independent_results(self):
        good = self.file('PRIVATE-name-good', BODY)
        os.link(good, self.home / 'PRIVATE-name-hardlink')
        _, report, _ = self.cli(
            '--reference', self.reference, '--sample', good, '--sample', self.home / 'PRIVATE-name-missing',
            '--sample', 'https://own-service.invalid/health.txt', '--sample', good,
            '--sample', self.home / 'PRIVATE-name-hardlink', '--sample', self.reference, status=batch.EXIT_UNCERTAIN)
        self.assertEqual(self.verdicts(report), [
            (1, 'matched', 'identical'), (2, 'uncertain', 'unavailable'), (3, 'uncertain', 'not_local_path'),
            (4, 'uncertain', 'duplicate'), (5, 'uncertain', 'duplicate'), (6, 'uncertain', 'reference_itself')])
        self.assertEqual([report['inputs'][3]['duplicate_of'], report['inputs'][4]['duplicate_of']], [1, 1])
        self.assertEqual(report['mode'], 'list')

    def test_all_matched_exit_zero(self):
        samples = [self.file(f'PRIVATE-name-{n}', BODY) for n in range(3)]
        args = [item for path in samples for item in ('--sample', path)]
        _, report, _ = self.cli('--reference', self.reference, *args, status=batch.EXIT_MATCHED)
        self.assertEqual(report['totals'], dict(matched=3, uncertain=0, changed=0))
        self.assertEqual(report['read_bytes'], 3 * len(BODY))

    def test_unstable_read_is_uncertain(self):
        sample = self.file('PRIVATE-name-s', BODY)
        with patch.object(integrity, '_read_stable', side_effect=integrity.IntegrityError('x')):
            report = batch.check_sample(BODY, sample)
        self.assertEqual(report, dict(verdict='uncertain', reason='unstable_read'))

    # ------------------------------------------------------------------ limits

    def test_per_sample_and_total_limits(self):
        big = self.file('PRIVATE-name-big', BODY * 4)
        first = self.file('PRIVATE-name-1', BODY)
        second = self.file('PRIVATE-name-2', BODY[:20])
        third = self.file('PRIVATE-name-3', BODY[:5])
        _, report, _ = self.cli('--reference', self.reference, '--max-bytes', len(BODY) * 2,
                                '--max-total-bytes', len(BODY) + 10, '--sample', big, '--sample', first,
                                '--sample', second, '--sample', third, status=batch.EXIT_CHANGED)
        self.assertEqual(self.verdicts(report), [
            (1, 'uncertain', 'size_limit'), (2, 'matched', 'identical'), (3, 'uncertain', 'total_limit'),
            (4, 'changed', 'truncated')])
        self.assertEqual(report['read_bytes'], len(BODY) + 5)

    def test_out_of_range_limits_and_too_many_samples(self):
        sample = self.file('PRIVATE-name-1', BODY)
        for flag, value in (('--max-bytes', 0), ('--max-bytes', integrity.MAX_REFERENCE_BYTES + 1),
                            ('--max-samples', batch.MAX_SAMPLES + 1), ('--max-total-bytes', 0)):
            self.cli('--reference', self.reference, '--sample', sample, flag, value, status=batch.EXIT_ERROR)
        self.cli('--reference', self.reference, '--sample', sample, '--sample', sample, '--max-samples', 1,
                 status=batch.EXIT_ERROR)

    # ------------------------------------------------------------------ reference

    def test_unavailable_reference_is_an_error_without_verdicts(self):
        sample = self.file('PRIVATE-name-1', BODY[:3])
        link = self.home / 'PRIVATE-name-ref-link'
        os.symlink(self.reference, link)
        empty = self.file('PRIVATE-name-empty', b'')
        for reference in (self.home / 'PRIVATE-name-missing', link, empty, 'https://own-service.invalid/r'):
            _, out, err = self.cli('--reference', reference, '--sample', sample, status=batch.EXIT_ERROR)
            self.assertEqual(out, '')
            self.assertIn('no claim of tampering', err)
            self.assertNotRegex(err, r'\bchanged\b')

    def test_reference_changed_during_check_gives_no_verdicts(self):
        sample = self.file('PRIVATE-name-1', BODY)
        real = batch.check_sample

        def touch(*args, **kwargs):
            Path(self.reference).write_bytes(BODY + b'!')
            return real(*args, **kwargs)
        with patch.object(batch, 'check_sample', touch):
            _, out, err = self.cli('--reference', self.reference, '--sample', sample, status=batch.EXIT_ERROR)
        self.assertEqual(out, '')
        self.assertIn('reference changed', err)

    # ------------------------------------------------------------------ encodings

    def test_gzip_and_deflate_reuse_integrity_decoder(self):
        for encoding, compress in (('gzip', gzip.compress), ('deflate', zlib.compress)):
            with self.subTest(encoding=encoding):
                folder = self.home / f'PRIVATE-name-{encoding}'
                folder.mkdir()
                self.file('PRIVATE-name-1', compress(BODY), folder)
                self.file('PRIVATE-name-2', compress(BODY)[:-4], folder)
                self.file('PRIVATE-name-3', compress(BODY) + b'tail', folder)
                self.file('PRIVATE-name-4', compress(BODY[:7]), folder)
                self.file('PRIVATE-name-5', BODY, folder)
                _, report, _ = self.cli('--reference', self.reference, '--dir', folder,
                                        '--sample-encoding', encoding, status=batch.EXIT_CHANGED)
                self.assertEqual(self.verdicts(report), [
                    (1, 'matched', 'identical'), (2, 'uncertain', 'decode_refused'),
                    (3, 'uncertain', 'decode_refused'), (4, 'changed', 'truncated'),
                    (5, 'uncertain', 'decode_refused')])
                self.assertEqual(report['inputs'][0]['encoded_bytes'], len(compress(BODY)))
                self.assertEqual(report['encoding'], encoding)

    def test_decoded_body_over_limit_is_refused(self):
        sample = self.file('PRIVATE-name-1', gzip.compress(BODY * 1000))
        _, report, _ = self.cli('--reference', self.reference, '--sample', sample, '--sample-encoding', 'gzip',
                                '--max-bytes', len(BODY) * 10, status=batch.EXIT_UNCERTAIN)
        self.assertEqual(self.verdicts(report), [(1, 'uncertain', 'decode_refused')])

    # ------------------------------------------------------------------ ambiguity

    def test_ambiguous_arguments_are_refused(self):
        sample = self.file('PRIVATE-name-1', BODY)
        for argv in (('--reference', self.reference, '--reference', self.reference, '--sample', sample),
                     ('--reference', self.reference, '--dir', self.samples, '--dir', self.samples),
                     ('--reference', self.reference, '--sample', sample, '--sample-encoding', 'gzip',
                      '--sample-encoding', 'deflate'),
                     ('--reference', self.reference, '--sample', sample, '--sample-encoding', 'br')):
            self.cli(*argv, status=batch.EXIT_ERROR)
        for argv in (('--reference', self.reference, '--sample', sample, '--dir', self.samples),
                     ('--ref', self.reference, '--sample', sample),
                     ('--reference', self.reference)):
            with self.assertRaises(SystemExit) as raised, redirect_stderr(io.StringIO()):
                batch.main([str(item) for item in argv])
            self.assertEqual(raised.exception.code, 2)

    def test_parser_factory_and_default_argv(self):
        parser = batch._parser()
        self.assertEqual(parser.prog, 'python -m proxy_workbench.integrity_batch')
        sample = self.file('PRIVATE-name-1', BODY)
        argv = ['integrity-batch', '--reference', self.reference, '--sample', sample]
        with patch.object(sys, 'argv', argv), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(batch.main(), batch.EXIT_MATCHED)
        self.assertIn('Status: all matched', out.getvalue())


if __name__ == '__main__':
    unittest.main()
