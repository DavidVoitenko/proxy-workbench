"""Allow the documented translation backlog while detecting newly missing keys."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from runpy import run_path
import shutil
import tempfile
import unittest


TOOL = run_path(str(Path(__file__).resolve().parents[1] / 'packaging' / 'locale_coverage.py'))
LANGUAGES = set('en ru uk de es fr pt it pl tr zh ja'.split())

# These exceptions affect only the regression check. The audit always
# lists every missing key. Avoid wildcard exemptions for whole features.
LAZY_GAPS = set("""
    error.session filter.blocked filter.hash_mismatch filter.http_5xx filter.localAttempts
    filter.proxy_auth filter.publishedAttempts filter.rate_limit filter.transport_error
    results.detail.all_expired results.detail.all_failed results.detail.all_untrusted
    results.detail.empty_no_match results.detail.no_snapshot results.detail.nothing_in_scope
    results.detail.ok results.detail.pointer_unreadable results.detail.rejected
""".split())
OTHER_GAPS = {
    'activity': (
        'addresses any anyTime back category changed confirm conflict day denylist_removed edit empty '
        'exclusion exclusions_added exclusions_removed failed favorites_added favorites_removed '
        'filtered hint import job latest legacy loading month newest notes_cleared notes_restored '
        'oldest open other period preview previewTitle range ready record review saving search state '
        'tags_added tags_removed title unavailable undone week'),
    'batchMarks': (
        'addresses apply applyCount changed clear cleared_notes confirmClear confirmReplace conflict '
        'created_notes done empty failed invalid newNote noop overwritten_notes policy protected_notes '
        'ready replace retry rows saving title unchanged'),
    'col': (
        'alsoIn any browse chooseList first last next noMatches overlap prev range reset search shared '
        'unique'),
    'countryRule': (
        'defaults endpoint exclude flag help match.both match.endpoint match.exit '
        'match.needs_measurement match.unverified title'),
    'diag': (
        'ambiguous broken checked exported inspect local noRows passed published readFailed sample '
        'skipped truncated'),
    'edit': (
        'add conflict discard draft failed keep missing noNote notFavorite open readonly remove '
        'restored review reviewSave save saved saving tags title unsaved use'),
    'fix': (
        'any corrected correction delta duplicates edit emptyReplace expired failed first group hint '
        'json lines none original prompt range recheck removal required reset size skipped undo'),
    'freshFile': 'archive changed failed format limit none save saved saving scope',
    'imports': (
        'back cancelled committed csvError download failed historyError incomplete merge open replace '
        'report reportError rolledBack search'),
    'limits': (
        'compare current evidence failed gained help less lost more omitted passed required reset save '
        'service short title unavailable unknown value why'),
    'marksFile': (
        'added apply change confirmReplace done empty export favorites_added fields importing invalid '
        'large merge notes notes_added notes_kept notes_replaced open preview replace saved saving '
        'select stale tags tags_added title total unchanged unchangedCount updated warning withNotes '
        'wrongPicker'),
    'measure': (
        'all allServices changed content empty failed failures filter hash inspectService invalid '
        'noStatus revision revisionMismatch service shown successes threshold unavailable unnumbered'),
    'movement': (
        'absent badThreshold byChange byDate byLatency failed faster group help limited only_current '
        'only_previous order period privacy reason recovered regressed search slower steady_fail '
        'steady_pass summary threshold title'),
    'pair': (
        'addedA addedB all choose different empty emptyGroup failed hint left leftList open openIn '
        'range right rightList same save shared summary swap title'),
    'personal': 'active all byTag clear favorite hint mark note noted private tag tagged title unmarked',
    'picked': (
        'all changed copyScope exportScope help here keep limit loading order other position remove '
        'revert review save saveCount summary title where'),
    'pickedList': (
        'add allKnown changed compare count done failed fresh help known new open ready review stale '
        'target title uncertain view'),
    'plan': (
        'attention bodyless_status bounds clean connect_capped contains_limit counts duplicate_target '
        'early edit end error example explain failed fill full head_body help incomplete invalid judge '
        'limits missing_judge needed next passed pending repeated_status reset rules stop title undo '
        'url_fragment'),
    'ranking': (
        'admission checks clear estimated factor families first formula gap help hint historyHelp '
        'method noFamilies noHistory noSources none pin pinned rarity rarityHelp score second source '
        'sourceHelp sources tie title total uptime'),
    'recovery': (
        'active emptyCollection emptyScope filters hosting latency noData openRejected other protocol '
        'quick reasons rejected remove reset search showAll skippedInvalid status threshold undo '
        'unreadable view whyRejected'),
    'regions': 'clear count details order other save scope share show unlocated',
    'restoreList': (
        'all already changed create defaultName done failed help missing nameConflict onlyMissing ready '
        'removed returned review saving scope selected title unavailable unavailableAll uncertain view'),
    'results': 'noCurrentMeasurements pageGo pageInvalid pageJump',
    'targetHealth': (
        'all assertion changed compare connect coverage dns empty failed failed_rows help http_3xx '
        'http_4xx http_5xx isolated limited method missing_rows mixed_rows mode noPeers noTransfer '
        'notEnough notTested other passed_rows private proxy_auth quiet rate_limit ratio reasons '
        'requests response_limit review service signal signals skipped_rows skips success threshold '
        'timeout tip.assertion tip.dns tip.http_5xx tip.proxy_auth tip.rate_limit tip.response_limit '
        'tip.status tip.tls tip.transport title tls totals unmeasured view'),
    'targetIssues': 'any empty help issues kind open reason title',
    'trend': (
        'before causes change content delta download empty failed failureRun filter limited longest '
        'measured method more open passCount passRate private recent scope short successRun title '
        'window'),
    'viewEdit': (
        'apply back basis changed copyName createHint current deleteHint duplicate either empty exit '
        'field gone hidden include_unverified invalid manage open reload rename replace '
        'require_measurement same saved savedChanges saving search taken unavailable unknown update '
        'updateHint'),
    'viewPair': (
        'addresses distinct download empty failed help identical left legacy median metric needTwo '
        'noCollection noSnapshot note open overlap p95 published right rows run samples settings title'),
}
SHORT_PACK_GAPS = LAZY_GAPS | {f'{area}.{key}' for area, names in OTHER_GAPS.items() for key in names.split()}
LAZY_FIELDS = set("""
    gwb.applied imp.applied imp.mappingColumn imp.partial imp.summary imp.summaryReplace
    keys.apiEndpoint keys.bootstrapDone keys.createdOk keys.deleteAsk keys.deleted keys.disableAsk
    keys.disabled keys.enabled keys.expiredAgo keys.revokeAsk keys.revoked keys.rotateAsk keys.rotated
    keys.usedAgo maint.cleanupAsk maint.cleanupDone maint.moveDone maint.retentionRows maint.total
    results.snapshotReason scenario.version svc.applied svc.ruleLabel svc.saved svc.selected
    svc.updateChanges svc.updateDone
""".split())
SHORT_PACK_FIELDS = LAZY_FIELDS | set("""
    col.added col.created col.dropped col.membersShown col.removed col.scopeSet
""".split())


def regressions(code, row):
    missing, fields = set(), set()
    if code == 'uk':
        missing, fields = LAZY_GAPS, LAZY_FIELDS
    elif code not in ('en', 'ru'):
        missing, fields = SHORT_PACK_GAPS, SHORT_PACK_FIELDS
    return (set(row['missing']) - missing) | (set(row['placeholder_mismatches']) - fields) | set(row['extra'])


class LocaleCoverageTests(unittest.TestCase):
    def test_all_shipped_languages_keep_existing_keys_and_placeholders(self):
        report = TOOL['audit']()
        self.assertEqual(set(report['locales']), LANGUAGES)
        self.assertGreaterEqual(report['total'], 2035)
        for code, row in report['locales'].items():
            with self.subTest(language=code):
                self.assertEqual(regressions(code, row), set(), f'Run python packaging/locale_coverage.py --language {code}')

    def test_removed_blank_and_mismatched_pack_entries_are_not_hidden_by_english_fallback(self):
        ui = TOOL['UI']
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder)
            shutil.copyfile(ui / 'app.js', copy / 'app.js')
            shutil.copytree(ui / 'i18n', copy / 'i18n')
            path = copy / 'i18n' / 'de.js'
            lines = path.read_text(encoding='utf-8').splitlines()
            changes = {'finder.title': '', 'finder.shortcut': "    'finder.shortcut': 'Open {wrong}',",
                       'cat.support.needs-auth': "    'cat.support.needs-auth': '  ',"}
            updated = [changes.get(line.strip().split("'")[1], line) if line.strip().startswith("'") else line
                       for line in lines]
            path.write_text('\n'.join(updated), encoding='utf-8')
            report = TOOL['audit'](copy)
        german = report['locales']['de']
        self.assertEqual(regressions('de', german), set(changes))
        self.assertIn('finder.title', german['missing'])
        self.assertIn('cat.support.needs-auth', german['missing'])
        self.assertIn('finder.shortcut', german['placeholder_mismatches'])
        self.assertEqual(german['present'] + len(german['missing']), report['total'])

    def test_last_declaration_wins_and_unknown_syntax_is_an_error(self):
        values, duplicates = TOOL['dictionary'](r"""
    'button.label': 'Can\'t run',
    'button.label': 'Updated',
    'error.help': "Quoted 'help'",
""", 'demo')
        self.assertEqual(values, {'button.label': 'Updated', 'error.help': "Quoted 'help'"})
        self.assertEqual(duplicates, ['button.label'])
        with self.assertRaisesRegex(ValueError, 'demo'):
            TOOL['dictionary']("'button.label': buildLabel(),", 'demo')

    def test_strict_cli_reports_all_gaps_even_when_ci_allows_existing_backlog(self):
        output = io.StringIO()
        with redirect_stdout(output):
            status = TOOL['main'](['--language', 'uk', '--strict', '--json'])
        report = json.loads(output.getvalue())
        self.assertEqual(list(report['locales']), ['uk'])
        row = report['locales']['uk']
        self.assertEqual(status, int(bool(row['missing'] or row['placeholder_mismatches'] or row['extra'])))
        self.assertEqual(row['percent'], round(100 * row['present'] / report['total'], 2))
        plain = '\n'.join(TOOL['report_text'](report))
        self.assertIn(f"{row['percent']:.2f}%", plain)
        for key in row['missing']:
            self.assertIn(key, plain)
