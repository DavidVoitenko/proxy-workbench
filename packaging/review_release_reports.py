"""Read existing VirusTotal v3 file reports by SHA-256. Never send a binary."""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import re
import ssl
import stat
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_download

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.delivery import update_preflight as files

_HOST = 'www.virustotal.com'
_MAX = 4 * 1024 * 1024
_MAX_AGE = 7 * 86400
_COUNTS = ('malicious', 'suspicious', 'harmless', 'undetected')
_TYPES = ('.exe', '.zip', '.dmg', '.whl', '.tar.gz', '.AppImage', '.pkg', '.msi', '.apk', '.deb', '.rpm')
_CHANNELS = {
    'Microsoft': 'https://www.microsoft.com/en-us/wdsi/filesubmission',
    'Avast': 'https://www.avast.com/report-false-positive',
    'AVG': 'https://www.avg.com/en-ww/report-false-positive',
    'ESET-NOD32': ('https://support.eset.com/en/'
                   'kb141-submit-a-virus-website-or-potential-false-positive-sample-to-the-eset-lab'),
}
# Even a printable identifier could be a credential. Never echo arbitrary report fields.
_ENGINES = _CHANNELS.keys() | {
    'Acronis', 'Ad-Aware', 'AhnLab-V3', 'Alibaba', 'ALYac', 'Antiy-AVL', 'Arcabit', 'Avast-Mobile', 'Avira',
    'Baidu', 'BitDefender', 'BitDefenderTheta', 'Bkav', 'CAT-QuickHeal', 'ClamAV', 'CMC', 'CrowdStrike',
    'Cylance', 'Cynet', 'DeepInstinct', 'DrWeb', 'Elastic', 'Emsisoft', 'eScan', 'F-Secure', 'FireEye', 'Fortinet',
    'GData', 'Google', 'Gridinsoft', 'Ikarus', 'Jiangmin', 'K7AntiVirus', 'K7GW', 'Kaspersky', 'Kingsoft',
    'Lionic', 'Malwarebytes', 'MAX', 'MaxSecure', 'McAfee', 'McAfeeD', 'MobileIron', 'NANO-Antivirus',
    'Panda', 'QuickHeal', 'Rising', 'Sangfor', 'SecureAge', 'SentinelOne', 'Sophos', 'SUPERAntiSpyware',
    'Symantec', 'SymantecMobileInsight', 'TACHYON', 'Tencent', 'Trapmine', 'TrendMicro',
    'TrendMicro-HouseCall', 'TrellixENS', 'Trustlook', 'VBA32', 'VIPRE', 'VirIT', 'ViRobot', 'Webroot',
    'WithSecure', 'Xcitium', 'Yandex', 'Zillya', 'ZoneAlarm', 'Zoner',
}


class Refused(Exception):
    """Fixed diagnostic codes only. Do not copy service responses into CI logs."""


def _lookup(digest, key):
    # No redirect, proxy from the environment, cookies, file name or upload endpoint.
    connection = http.client.HTTPSConnection(_HOST, context=ssl.create_default_context(), timeout=20)
    try:
        connection.request('GET', '/api/v3/files/' + digest,
                           headers={'x-apikey': key, 'Accept': 'application/json'})
        with connection.getresponse() as response:
            if response.status == 404:
                return None
            if response.status == 429:
                raise Refused('quota_exceeded')
            if response.status != 200:
                raise Refused('lookup_failed')
            return response.read(_MAX + 1)
    finally:
        connection.close()


def _load(directory, digest, *, watched=None):
    path = directory / (digest + '.json')
    try:
        before = files._stamp(path)
    except FileNotFoundError:
        return None
    if watched is not None:
        watched.setdefault(path, before)
    with files._checked_open(path, before) as stream:
        return stream.read(_MAX + 1)


def _alerts(results, counts, categories=None):
    """Reconcile the vendor rows with the summary before attributing any detection."""
    if not isinstance(results, dict):
        raise Refused('engine_results_required')
    totals = Counter()
    alerts = []
    for engine, row in sorted(results.items()):
        if (not engine or not isinstance(row, dict) or row.get('engine_name', engine) != engine
                or not isinstance(row.get('category'), str) or row['category'] not in counts):
            raise Refused('invalid_engine_results')
        category = row['category']
        totals[category] += 1
        if categories is not None:
            # Compare exact identities in memory only. Two unknown engines are distinct.
            categories[engine] = category if category in _COUNTS else 'inconclusive'
        elif category in ('malicious', 'suspicious'):
            alerts.append({'engine': engine if engine in _ENGINES else None,
                           'category': category, 'vendor_url': _CHANNELS.get(engine)})
    if totals != Counter(counts):
        raise Refused('inconsistent_engine_counts')
    return alerts


def _classify(raw, digest, size, now, *, packet=False, vendor=None, categories=None):
    if raw is None:
        return {'status': 'no_report'}
    if not 0 < len(raw) <= _MAX:
        raise Refused('invalid_report')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=files._unique)['data']
        attrs = data['attributes']
        if (data['type'] != 'file' or data['id'] != digest or attrs['sha256'] != digest
                or type(attrs['size']) is not int or attrs['size'] != size):
            raise Refused('wrong_artifact')
        when = attrs['last_analysis_date']
        counts = attrs['last_analysis_stats']
        if (type(when) is not int or not 0 < when <= now + 300 or not isinstance(counts, dict)
                or not set(_COUNTS).issubset(counts)
                or not all(type(v) is int and 0 <= v <= 10000 for v in counts.values())):
            raise Refused('invalid_report')
    except (KeyError, TypeError, RecursionError, ValueError, files.Refusal):
        raise Refused('invalid_report') from None
    if counts['malicious'] or counts['suspicious']:
        status = 'review_required'
    elif now - when > _MAX_AGE:
        status = 'stale_report'
    elif not counts['harmless'] + counts['undetected']:
        status = 'inconclusive'
    else:
        status = 'no_alert_reported'
    summary = {'status': status, 'last_analysis_date': when,
               'counts': {field: counts[field] for field in _COUNTS}}
    if packet or vendor is not None or categories is not None:
        rows = attrs.get('last_analysis_results')
        alerts = _alerts(rows, counts, categories)
        summary['stale'] = now - when > _MAX_AGE
        if categories is None:
            summary['alerts'] = alerts
        if vendor is not None:
            category = rows.get(vendor, {}).get('category')
            summary['vendor_category'] = category if category in _COUNTS else (
                'inconclusive' if vendor in rows else 'engine_missing')
    return summary


def _read_checksums(listing):
    stamp = files._stamp(listing)
    with files._checked_open(listing, stamp) as stream:
        raw = stream.read(check_download.MAX_LIST_BYTES + 1)
    error, entries = check_download._entries(raw)
    if error:
        raise Refused('invalid_checksums')
    return stamp, entries, hashlib.sha256(raw).hexdigest()


def _check_windows_release(identities, tag, commit, checksums):
    if not origin.TAG.fullmatch(tag or '') or not origin.COMMIT.fullmatch(commit or ''):
        raise Refused('release_tag_and_commit_required')
    allowed = {name for name in origin.asset_names(tag)
               if name.endswith(('.exe', '-windows-x64-portable.zip', '-windows-arm64-portable.zip'))}
    allowed.add(f'proxy-workbench-{tag[1:]}-windows-x64-embedded.zip')
    listings = {}
    for path, (_, digest) in identities.items():
        if path.name not in allowed:
            raise Refused('unexpected_windows_artifact')
        listing = checksums or path.with_name(path.name + '.sha256')
        if listing not in listings:
            listings[listing] = _read_checksums(listing)[:2]
        if listings[listing][1].get(path.name) != digest:
            raise Refused('checksum_mismatch')
    return listings


def _write_packet(target, tag, commit, identities, by_hash):
    flagged = []
    for path, (stamp, digest) in identities.items():
        report = by_hash[digest]
        if report['status'] == 'review_required':
            flagged.append(dict(name=path.name, size=stamp[2], sha256=digest, **report))
    if not flagged:
        return False
    packet = {
        'format': 'proxy-workbench-windows-review-v1', 'files': flagged,
        'status': 'review_required', 'safety_guaranteed': False, 'files_uploaded': False,
        'declared_origin': {
            'repository': origin.REPOSITORY, 'tag': tag, 'commit': commit,
            'release_url': f'{origin.PROJECT_URL}/releases/tag/{tag}',
            'commit_url': f'{origin.PROJECT_URL}/commit/{commit}',
            'checksums_matched': True, 'attestation_verified': False, 'publisher_verified': False,
        },
        'source': 'VirusTotal v3 local reports',
        'vendor_guidance': 'https://docs.virustotal.com/docs/false-positive',
        'next_step': 'Hold the release. Check origin and investigate each alert before any vendor contact.',
    }
    corporate_bundle.publish_private_file(target, (json.dumps(packet, indent=2, sort_keys=True) + '\n').encode())
    return True


def _check_directory(reports):
    if (str(reports).startswith(('//', '\\\\')) or reports.is_symlink() or not reports.is_dir()
            or getattr(reports.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise Refused('reports_directory_required')


def _identity(path):
    stamp = files._stamp(path)
    with files._checked_open(path, stamp) as stream:
        return stamp, files._digest(stream, stamp[2])


def review(paths, *, reports=None, lookup=False, packet=None, tag=None, commit=None, checksums=None):
    """Check all files before any network access. Recheck changes before returning."""
    if bool(lookup) == (reports is not None) or not 1 <= len(paths) <= 32:
        raise Refused('invalid_selection')
    if packet is not None:
        if lookup or packet.suffix != '.json' or ':' in packet.name:
            raise Refused('offline_json_packet_required')
        packet = corporate_bundle.local_path(packet)
        paths = [corporate_bundle.local_path(path) for path in paths]
        reports = corporate_bundle.local_path(reports)
        if checksums is not None:
            checksums = corporate_bundle.local_path(checksums)
    elif any(value is not None for value in (tag, commit, checksums)):
        raise Refused('review_packet_required')
    key = None
    if lookup:
        key = os.environ.get('PWB_VT_API_KEY', '')
        if not re.fullmatch(r'[!-~]{16,256}', key) or os.environ.get('SSLKEYLOGFILE'):
            raise Refused('private_key_input_required')
    else:
        _check_directory(reports)
    identities = {}
    seen = set()
    for path in paths:
        if not path.name.endswith(_TYPES) or path.name.casefold() in seen:
            raise Refused('invalid_selection')
        seen.add(path.name.casefold())
        identities[path] = _identity(path)
    listings = _check_windows_release(identities, tag, commit, checksums) if packet is not None else {}
    results = []
    by_hash = {}
    for index, (path, (stamp, digest)) in enumerate(identities.items(), start=1):
        files._require_unchanged(path, stamp)
        if digest not in by_hash:
            raw = _lookup(digest, key) if lookup else _load(reports, digest)
            by_hash[digest] = _classify(raw, digest, stamp[2], int(time.time()), packet=packet is not None)
        report = by_hash[digest]
        results.append(dict(item=index, sha256=digest,
                            **{k: report[k] for k in ('status', 'last_analysis_date', 'counts') if k in report}))
    for listing, (stamp, _) in listings.items():
        files._require_unchanged(listing, stamp)
    for path, (stamp, _) in identities.items():
        files._require_unchanged(path, stamp)
    outcome = {'accepted': all(x['status'] == 'no_alert_reported' for x in results),
               'mode': 'lookup' if lookup else 'offline', 'files': results,
               'files_uploaded': False, 'new_scan': False, 'safety_guaranteed': False}
    if packet is not None:
        outcome['packet_written'] = _write_packet(packet, tag, commit, identities, by_hash)
    return outcome


def _vendor_text(args, name, size, digest, original, report):
    # The release recipe describes expected contents. Never unpack a flagged file.
    contents = {
        'gui.exe': 'PyInstaller desktop executable',
        'cli.exe': 'PyInstaller command-line executable',
        'setup.exe': 'Inno Setup per-user installer with GUI, CLI, portable-README.txt and the unmodified '
                     'Mihomo release archive of its authors',
        'portable.zip': 'portable ZIP with GUI, CLI, portable-README.txt and the unmodified Mihomo release '
                        'archive of its authors',
        'embedded.zip': 'ZIP with CPython, Proxy Workbench, dependencies and launchers',
    }[name.rsplit('-', 1)[1]]
    when = time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(report['last_analysis_date']))
    return (
        'Private draft. Keep the release on hold. Review with a security specialist first.\n'
        'Only the owner can approve contact. No sample is attached. Nothing has been sent.\n'
        f'Vendor channel: {_CHANNELS[args.vendor]}\n'
        f'Local report SHA-256: {hashlib.sha256(original).hexdigest()}\n\n'
        '----- Request text -----\n'
        f'Please perform a manual review of a possible false positive for Proxy Workbench {args.tag[1:]} (Windows x64).\n'
        'The application checks user-selected HTTP and SOCKS proxies against configured services.\n'
        f'In the VirusTotal v3 analysis on {when}, the {args.vendor} engine classified this file '
        f'as {report["vendor_category"]}.\n'
        f'File: {name}\nSize: {size} bytes\nSHA-256: {digest}\n'
        f'Expected packaging from the build recipe: {contents}.\n'
        f'Declared release: {origin.PROJECT_URL}/releases/tag/{args.tag}\n'
        f'Declared source: {origin.PROJECT_URL}/commit/{args.commit}\n'
        'The file matches the supplied checksum. Origin and publisher require separate verification.\n'
        'Please confirm the reason for the detection and advise on next steps.\n'
    ).encode('ascii')


def _follow_up(directory, digest, size, now, vendor, before, watched):
    _check_directory(directory)
    raw = _load(directory, digest, watched=watched)
    if raw is None:
        return {'status': 'no_report'}
    after = _classify(raw, digest, size, now, vendor=vendor)
    if after['last_analysis_date'] <= before['last_analysis_date']:
        raise Refused('newer_analysis_required')
    category = after['vendor_category']
    if after['stale']:
        status = 'stale_report'
    elif category in ('malicious', 'suspicious'):
        status = 'alert_persists'
    elif category in ('harmless', 'undetected'):
        status = 'vendor_no_alert'
    else:
        status = category  # engine_missing or inconclusive
    return {'status': status, 'vendor_category': category,
            'last_analysis_date': after['last_analysis_date'], 'counts': after['counts']}


def _vendor_review(args):
    if (args.reports is None or args.release_group or args.review_packet or len(args.artifacts) != 1
            or args.vendor not in _CHANNELS or not (args.vendor_draft or args.check_draft)
            or (args.follow_up_reports and not args.check_draft)):
        raise Refused('offline_vendor_review_required')
    draft = corporate_bundle.local_path(args.vendor_draft or args.check_draft)
    if draft.suffix != '.txt' or ':' in draft.name:
        raise Refused('text_draft_required')
    directory = corporate_bundle.local_path(args.reports)
    _check_directory(directory)
    path = corporate_bundle.local_path(args.artifacts[0])
    listing = corporate_bundle.local_path(args.checksums) if args.checksums else None
    stamp, digest = _identity(path)
    listings = _check_windows_release({path: (stamp, digest)}, args.tag, args.commit, listing)
    watched = {path: stamp, **{p: s for p, (s, _) in listings.items()}}
    original = _load(directory, digest, watched=watched)
    now = int(time.time())
    report = _classify(original, digest, stamp[2], now, vendor=args.vendor)
    if report.get('vendor_category') not in ('malicious', 'suspicious'):
        raise Refused('matching_vendor_alert_required')
    if args.vendor_draft and report['stale']:
        raise Refused('recent_analysis_required')
    content = _vendor_text(args, path.name, stamp[2], digest, original, report)
    # Never turn a request or a changed vendor result into approval for release.
    evidence = {k: report[k] for k in ('status', 'last_analysis_date', 'vendor_category', 'stale')}
    outcome = {'accepted': False, 'mode': 'offline', 'files_uploaded': False, 'new_scan': False,
               'safety_guaranteed': False, 'manual_review_required': True,
               'files': [dict(sha256=digest, **evidence)]}
    if args.check_draft:
        watched[draft] = files._stamp(draft)
        with files._checked_open(draft, watched[draft]) as stream:
            if stream.read(len(content) + 1) != content:
                raise Refused('draft_mismatch')
        outcome['draft_matched'] = True
        if args.follow_up_reports:
            directory = corporate_bundle.local_path(args.follow_up_reports)
            outcome['follow_up'] = _follow_up(directory, digest, stamp[2], now, args.vendor, report, watched)
    for source, before in watched.items():
        files._require_unchanged(source, before)
    if args.vendor_draft:
        corporate_bundle.publish_private_file(draft, content)
        outcome['draft_written'] = True
    return outcome


def _release_inventory(root, tag, watched):
    """Verify the build attachments even before the common index is published."""
    expected = origin.asset_names(tag)
    actual = {path.name for path in root.iterdir()}
    embedded = f'proxy-workbench-{tag[1:]}-windows-x64-embedded.zip'
    if embedded in actual:
        expected.update((embedded, embedded + '.sha256'))
    if actual - {origin.INDEX} != expected:
        raise Refused('incomplete_release')
    digests = {}
    lists = {}
    for name in sorted(expected):
        path = root / name
        if name.endswith('.sha256') or name.startswith('SHA256SUMS-macos-'):
            watched[path], lists[name], digests[name] = _read_checksums(path)
        else:
            watched[path], digests[name] = _identity(path)
    for name, entries in lists.items():
        if name.endswith('.sha256'):
            targets = {name.removesuffix('.sha256')}
        else:
            arch = name.removeprefix('SHA256SUMS-macos-')
            targets = {n for n in expected if f'-macos-{arch}.' in n}
        if entries != {n: digests[n] for n in targets}:
            raise Refused('checksum_mismatch')
    if origin.INDEX in actual:
        index = root / origin.INDEX
        watched[index], entries, index_hash = _read_checksums(index)
        if entries != digests:
            raise Refused('checksum_mismatch')
        digests[origin.INDEX] = index_hash
    return digests


def _compare_reports(directories, digest, size, now, watched):
    reports = []
    old, new = {}, {}
    for directory, engines in zip(directories, (old, new), strict=True):
        raw = _load(directory, digest, watched=watched)
        report = _classify(raw, digest, size, now, categories=engines)
        if raw is not None:
            report['report_sha256'] = hashlib.sha256(raw).hexdigest()
        else:
            watched[directory / (digest + '.json')] = None
        reports.append(report)
    before, after = reports
    if ('last_analysis_date' in before and 'last_analysis_date' in after
            and after['last_analysis_date'] <= before['last_analysis_date']):
        raise Refused('newer_analysis_required')

    changes = []
    alert = ('malicious', 'suspicious')
    for engine in sorted(old.keys() | new.keys()):
        previous = old.get(engine, 'no_report' if before['status'] == 'no_report' else 'engine_missing')
        current = new.get(engine, 'no_report' if after['status'] == 'no_report' else 'engine_missing')
        if previous not in alert and current not in alert:
            continue
        if current in alert:
            status = 'alert_persists' if previous in alert else 'new_alert'
            if before['status'] == 'no_report':
                status = 'no_baseline'
        elif after['status'] == 'no_report':
            status = 'no_report'
        elif after['stale']:
            status = 'stale_report'
        elif current in ('harmless', 'undetected'):
            status = 'vendor_no_alert'
        else:
            status = current
        changes.append({'engine': engine if engine in _ENGINES else None, 'status': status,
                        'original': previous, 'follow_up': current})
    return {'original': before, 'follow_up': after, 'alerts': changes,
            'unresolved': sum(c['status'] != 'vendor_no_alert' for c in changes),
            'new_alerts': sum(c['status'] == 'new_alert' for c in changes)}


def _release_follow_up(args):
    if (args.reports is None or not args.follow_up_reports or len(args.artifacts) != 1
            or args.vendor is not None or args.vendor_draft or args.check_draft or args.review_packet
            or args.checksums or args.release_group):
        raise Refused('offline_release_follow_up_required')
    if not origin.TAG.fullmatch(args.tag or '') or not origin.COMMIT.fullmatch(args.commit or ''):
        raise Refused('release_tag_and_commit_required')
    root, original, later, target = map(corporate_bundle.local_path, (
        args.artifacts[0], args.reports, args.follow_up_reports, args.follow_up_packet))
    if target.suffix != '.json' or ':' in target.name:
        raise Refused('offline_json_packet_required')
    for folder in (root, original, later):
        _check_directory(folder)
        if target.parent.samefile(folder):
            raise Refused('separate_packet_directory_required')
    if original.samefile(later):
        raise Refused('separate_reports_required')
    watched = {}
    digests = _release_inventory(root, args.tag, watched)
    now = int(time.time())
    comparisons = {}
    packages = []
    results = []
    for name, digest in digests.items():
        if not name.endswith(_TYPES):
            continue
        size = watched[root / name][2]
        if digest not in comparisons:
            comparisons[digest] = _compare_reports((original, later), digest, size, now, watched)
        evidence = comparisons[digest]
        packages.append(dict(name=name, size=size, sha256=digest, **evidence))
        results.append({'item': len(packages), 'sha256': digest, 'original': evidence['original']['status'],
                        'follow_up': evidence['follow_up']['status'], 'stale': evidence['follow_up'].get('stale'),
                        'unresolved': evidence['unresolved'], 'new_alerts': evidence['new_alerts']})
    flags = {'accepted': False, 'mode': 'offline', 'files_uploaded': False, 'new_scan': False,
             'safety_guaranteed': False, 'manual_review_required': True}
    packet = {'format': 'proxy-workbench-release-follow-up-v1', 'files': packages, 'sha256': digests,
              'declared_origin': {'tag': args.tag, 'commit': args.commit, 'checksums_matched': True,
                                  'publisher_verified': False, 'attestation_verified': False}, **flags}
    content = (json.dumps(packet, sort_keys=True, indent=2) + '\n').encode()
    for path, stamp in watched.items():
        if stamp is None:
            try:
                path.lstat()
            except FileNotFoundError:
                continue
            raise Refused('report_set_changed')
        files._require_unchanged(path, stamp)
    if {path.name for path in root.iterdir()} != digests.keys():
        raise Refused('incomplete_release')
    corporate_bundle.publish_private_file(target, content)
    return dict(files=results, packet_written=True, **flags)


_BASE_GROUPS = ('source', 'python', 'windows', 'arm64', 'x86_64')
_GROUPS = (*_BASE_GROUPS, 'linux', 'android')


def _groups(tag):
    optional = {'linux': origin.includes_portable(tag), 'android': origin.includes_android(tag)}
    return tuple(group for group in _GROUPS if optional.get(group, True))


def _group(name):
    if name.endswith(('.tar.gz', '.tar.gz.sha256')):
        return 'source'
    if name.endswith(('.whl', '.whl.sha256')):
        return 'python'
    if name.endswith(('.apk', '.apk.sha256')):
        return 'android'
    if name.removesuffix('.sha256').endswith(('.AppImage', '.deb', '.rpm')):
        return 'linux'
    for arch in ('arm64', 'x86_64'):
        if f'-macos-{arch}' in name:
            return arch
    return 'windows'


def _fingerprint(digests):
    return hashlib.sha256(origin.checksum_bytes(digests)).hexdigest()


def _record_review(group, paths, outcome):
    # Bind the job output to bytes actually looked up, never to a later re-read.
    digests = {path.name: result['sha256']
               for path, result in zip(paths, outcome['files'], strict=True)}
    output = os.environ.get('GITHUB_OUTPUT')
    if not output:
        raise Refused('job_output_required')
    with open(output, 'a', encoding='utf-8') as stream:
        stream.write(f'{group}={_fingerprint(digests)}\n')


def _verify_staged(root, tag, commit):
    """Check all build outputs before creating even a manual release's tag."""
    if not origin.TAG.fullmatch(tag or '') or not origin.COMMIT.fullmatch(commit or ''):
        raise Refused('release_tag_and_commit_required')
    groups = _groups(tag)
    if (root.is_symlink() or {d.name for d in root.iterdir()} != {'reviewed-' + g for g in groups}):
        raise Refused('incomplete_staging')
    expected = origin.asset_names(tag)
    batches = {}
    for group in groups:
        directory = root / ('reviewed-' + group)
        names = {name for name in expected if _group(name) == group}
        extras = {'notes.md'} if group == 'source' else set()
        if directory.is_symlink() or {p.name for p in directory.iterdir()} != names | extras:
            raise Refused('incomplete_staging')
        for extra in extras:
            files._stamp(directory / extra)
        digests = {name: check_download.sha256_file(directory / name) for name in sorted(names)}
        packages = {name: digest for name, digest in digests.items() if name.endswith(_TYPES)}
        if not packages or _fingerprint(packages) != os.environ.get('REVIEWED_' + group.upper()):
            raise Refused('review_mismatch')
        batches[directory] = digests

    # release_info needs a published release. Attestations only need the
    # workflow, commit and bytes. Check every attachment, including metadata.
    for directory, digests in batches.items():
        origin.verify_files(directory, sorted(digests), digests, commit)
    return {'accepted': True, 'mode': 'staged', 'attachments': len(expected)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--reports', type=Path, help='Local directory containing SHA256.json reports')
    source.add_argument('--lookup-hashes', action='store_true',
                        help='Send SHA-256 only, with a permitted account and PWB_VT_API_KEY')
    source.add_argument('--verify-staged', action='store_true',
                        help='CI: compare staged files with all review outputs and verify attestations')
    parser.add_argument('--release-group', choices=_GROUPS,
                        help='CI: record the accepted named package digests in GITHUB_OUTPUT')
    parser.add_argument('--review-packet', type=Path, metavar='NEW.json',
                        help='With --reports, save Windows alerts privately for manual review')
    parser.add_argument('--vendor', help='Detecting engine for one Windows file: ' + ', '.join(_CHANNELS))
    drafts = parser.add_mutually_exclusive_group()
    drafts.add_argument('--vendor-draft', type=Path, metavar='NEW.txt',
                        help='With --reports and --vendor, write a private request for manual review')
    drafts.add_argument('--check-draft', type=Path, metavar='EXISTING.txt',
                        help='Match the saved draft against the original local evidence')
    parser.add_argument('--follow-up-reports', type=Path, metavar='DIR',
                        help='Later local reports for --check-draft or --follow-up-packet')
    parser.add_argument('--follow-up-packet', type=Path, metavar='NEW.json',
                        help='Compare both local report sets for a complete release directory, including sidecars')
    parser.add_argument('--tag', help='Declared release tag, e.g. v3.1.0')
    parser.add_argument('--commit', help='Declared source commit (40 lowercase hex digits)')
    parser.add_argument('--checksums', type=Path, help='Release checksum list (default: .sha256 sidecars)')
    parser.add_argument('artifacts', nargs='+', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.follow_up_packet:
            outcome = _release_follow_up(args)
        elif args.vendor is not None or args.vendor_draft or args.check_draft or args.follow_up_reports:
            outcome = _vendor_review(args)
        elif args.verify_staged:
            if len(args.artifacts) != 1 or args.release_group or args.review_packet or args.checksums:
                raise Refused('invalid_selection')
            outcome = _verify_staged(args.artifacts[0], args.tag, args.commit)
        else:
            if args.release_group and not args.lookup_hashes:
                raise Refused('lookup_required')
            outcome = review(args.artifacts, reports=args.reports, lookup=args.lookup_hashes,
                             packet=args.review_packet, tag=args.tag, commit=args.commit, checksums=args.checksums)
            if args.release_group and outcome['accepted']:
                _record_review(args.release_group, args.artifacts, outcome)
    except origin.VerificationError:
        outcome = {'accepted': False, 'code': 'staged_attestation_failed'}
    except Refused as exc:
        outcome = {'accepted': False, 'code': str(exc)}
    except (OSError, ValueError, NotImplementedError, files.Refusal, http.client.HTTPException):
        outcome = {'accepted': False, 'code': 'file_or_transport_error'}
    print(json.dumps(outcome, sort_keys=True))
    return 0 if outcome['accepted'] else (1 if 'files' in outcome else 2)


if __name__ == '__main__':
    raise SystemExit(main())
